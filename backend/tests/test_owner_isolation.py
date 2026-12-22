"""Owner mode: a second account sees nothing of the first account's data."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.models import DayDebrief, User
from app.services.auth_tokens import hash_password

PASSWORD = "isolation-password"


def _account(client, prefix: str) -> tuple[str, dict[str, str]]:
    db = SessionLocal()
    try:
        user = User(
            id=str(uuid.uuid4()),
            email=f"{prefix}-{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password(PASSWORD),
            role="member",
        )
        db.add(user)
        db.commit()
        user_id, email = user.id, user.email
    finally:
        db.close()
    device = {"X-Device-Id": f"{prefix}-device-{uuid.uuid4().hex[:8]}"}
    res = client.post("/api/auth/login", json={"email": email, "password": PASSWORD}, headers=device)
    assert res.status_code == 200, res.text
    return user_id, {"Authorization": f"Bearer {res.json()['accessToken']}", **device}


def test_second_account_sees_nothing_of_the_first(client) -> None:
    alice_id, alice = _account(client, "alice")
    _, bob = _account(client, "bob")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = int(time.time() * 1000)

    readings = [{"value": 100 + i, "unit": "mg/dL", "timestamp": now - i * 300_000} for i in range(12)]
    assert client.post("/api/glucose/sync", json={"readings": readings}, headers=alice).status_code == 200
    macros = {"carbsG": 60, "proteinG": 25, "fatG": 15, "caloriesKcal": 520}
    meal = {"eatenAt": now - 3_600_000, "mealType": "lunch", "items": [], "macros": macros, "source": "manual"}
    assert client.post("/api/meals", json=meal, headers=alice).status_code == 201
    assert (
        client.post("/api/health-data/weight", json={"date": today, "weightKg": 91.5}, headers=alice).status_code == 200
    )
    profile = {
        "heightCm": 191,
        "sex": "male",
        "ageYears": 44,
        "activity": "active",
        "deficitKcal": 300,
        "tirLowMgDl": 75,
    }
    assert client.put("/api/health-data/body-profile", json=profile, headers=alice).status_code == 200
    db = SessionLocal()
    try:
        db.add(DayDebrief(id=str(uuid.uuid4()), owner_user_id=alice_id, date=today, headline="Alice's day"))
        db.commit()
    finally:
        db.close()

    # Alice sees her own data.
    assert client.get("/api/meals", headers=alice).json()["meals"]
    assert client.get("/api/reports/daily", params={"date": today}, headers=alice).json()["glucose"]["readings"]
    assert client.get("/api/reports/debriefs", headers=alice).json()["debriefs"]

    # Bob sees none of it.
    assert client.get("/api/meals", headers=bob).json()["meals"] == []
    glucose = client.get("/api/glucose/history", params={"hours": 72}, headers=bob)
    assert glucose.status_code == 200
    assert glucose.json()["readings"] == []
    assert client.get("/api/glucose/events", params={"hours": 72}, headers=bob).json()["events"] == []
    daily = client.get("/api/reports/daily", params={"date": today}, headers=bob).json()
    assert daily["glucose"]["readings"] == []
    assert daily["nutrition"]["mealCount"] == 0
    assert daily["weight"] is None
    dashboard = client.get("/api/reports/dashboard", headers=bob).json()
    assert dashboard["recentMeals"] == [] and dashboard["deviceIds"] == [bob["X-Device-Id"]]
    weights = client.get("/api/health-data/weight", headers=bob).json()["weights"]
    assert weights == []
    body = client.get("/api/health-data/body-profile", headers=bob).json()
    assert body["profile"]["heightCm"] != 191 and body["latestWeight"] is None
    assert client.get("/api/reports/debriefs", headers=bob).json()["debriefs"] == []
    assert client.get(f"/api/reports/debriefs/{today}", headers=bob).status_code == 404
    assert client.get("/api/pump/events", headers=bob).json()["events"] == []
    assert client.get("/api/reports/rag-archive", headers=bob).json() == {"debriefs": [], "workoutPlans": []}

    # Bob cannot write into Alice's device either.
    hijack = {**bob, "X-Device-Id": alice["X-Device-Id"]}
    assert client.post("/api/glucose/sync", json={"readings": readings}, headers=hijack).status_code == 403
