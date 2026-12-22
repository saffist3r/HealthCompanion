from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

import pytest

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import (
    ActivityDay,
    BodyProfile,
    CareShare,
    DayDebrief,
    Device,
    GlucoseSample,
    Injury,
    InjuryPainLog,
    LiveShare,
    Meal,
    PumpLogEvent,
    StressLog,
    User,
    WeightEntry,
)
from app.services.auth_tokens import hash_password

PASSWORD = "member-password"


def _make_user(db, prefix: str) -> User:
    user = User(
        id=str(uuid.uuid4()),
        email=f"{prefix}-{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password(PASSWORD),
        role="member",
        active=True,
    )
    db.add(user)
    db.commit()
    return user


def _fill(db, user: User, photo: str | None = None) -> str:
    device_id = f"dev-{uuid.uuid4().hex}"
    now = datetime.now(UTC)
    db.add(Device(id=device_id, owner_user_id=user.id))
    db.flush()
    injury = Injury(id=str(uuid.uuid4()), device_id=device_id, title="knee", started_on="2026-12-01")
    db.add_all(
        [
            GlucoseSample(id=str(uuid.uuid4()), device_id=device_id, value=120, unit="mg/dL", timestamp=now),
            Meal(
                id=str(uuid.uuid4()),
                device_id=device_id,
                eaten_at=now,
                photo_path=photo,
                photos_json=json.dumps([{"path": photo, "role": "main"}] if photo else []),
            ),
            PumpLogEvent(id=str(uuid.uuid4()), device_id=device_id, kind="insulin_delivered", units=3, timestamp=now),
            ActivityDay(id=str(uuid.uuid4()), device_id=device_id, date="2026-12-20", steps=5000),
            StressLog(id=str(uuid.uuid4()), device_id=device_id, date="2026-12-20"),
            injury,
            CareShare(token=uuid.uuid4().hex, expires_at=now, created_by_user_id=user.id),
            WeightEntry(id=str(uuid.uuid4()), owner_user_id=user.id, date="2026-12-20", weight_kg=80),
            BodyProfile(id=str(uuid.uuid4()), owner_user_id=user.id),
            DayDebrief(id=str(uuid.uuid4()), owner_user_id=user.id, date="2026-12-20", headline="x"),
            LiveShare(token=uuid.uuid4().hex, created_by_user_id=user.id),
        ]
    )
    db.flush()
    db.add(InjuryPainLog(id=str(uuid.uuid4()), injury_id=injury.id, device_id=device_id, date="2026-12-20"))
    db.commit()
    return device_id


def _token(client, user: User) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['accessToken']}"}


def _device_rows(db, device_id: str) -> int:
    return sum(
        db.query(model).filter(model.device_id == device_id).count()
        for model in (GlucoseSample, Meal, PumpLogEvent, ActivityDay, StressLog, Injury, InjuryPainLog)
    )


def test_delete_me_removes_own_data_only(client, upload_dir) -> None:
    db = SessionLocal()
    try:
        alice = _make_user(db, "alice")
        bob = _make_user(db, "bob")
        photo = f"alice-{uuid.uuid4().hex}.jpg"
        (upload_dir / photo).write_bytes(b"jpg")
        a_dev = _fill(db, alice, photo=photo)
        b_dev = _fill(db, bob)
        headers = _token(client, alice)
        alice_id, bob_id = alice.id, bob.id
    finally:
        db.close()

    res = client.request("DELETE", "/api/auth/me", json={"password": PASSWORD}, headers=headers)
    assert res.status_code == 204, res.text
    assert res.content == b""

    db = SessionLocal()
    try:
        assert db.get(User, alice_id) is None
        assert db.get(Device, a_dev) is None
        assert _device_rows(db, a_dev) == 0
        assert db.query(CareShare).filter(CareShare.created_by_user_id == alice_id).count() == 0
        assert db.query(WeightEntry).filter(WeightEntry.owner_user_id == alice_id).count() == 0
        assert db.query(LiveShare).filter(LiveShare.created_by_user_id == alice_id).count() == 0
        assert not (upload_dir / photo).exists()

        # Bob and the shared household rows are untouched.
        assert db.get(User, bob_id) is not None
        assert db.get(Device, b_dev) is not None
        assert _device_rows(db, b_dev) == 7
        assert db.query(CareShare).filter(CareShare.created_by_user_id == bob_id).count() == 1
        for model in (WeightEntry, BodyProfile, DayDebrief):
            assert db.query(model).filter(model.owner_user_id == alice_id).count() == 0
            assert db.query(model).filter(model.owner_user_id == bob_id).count() == 1
    finally:
        db.close()

    # The old token no longer works.
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_delete_me_wrong_password(client) -> None:
    db = SessionLocal()
    try:
        carol = _make_user(db, "carol")
        dev = _fill(db, carol)
        headers = _token(client, carol)
        carol_id = carol.id
    finally:
        db.close()

    res = client.request("DELETE", "/api/auth/me", json={"password": "not-the-password"}, headers=headers)
    assert res.status_code == 403

    db = SessionLocal()
    try:
        assert db.get(User, carol_id) is not None
        assert _device_rows(db, dev) == 7
    finally:
        db.close()


def test_delete_me_requires_auth(client) -> None:
    res = client.request("DELETE", "/api/auth/me", json={"password": PASSWORD})
    assert res.status_code == 401


def test_delete_me_refuses_last_admin(client, auth_headers) -> None:
    res = client.request("DELETE", "/api/auth/me", json={"password": "admin-password"}, headers=auth_headers)
    assert res.status_code == 409


def test_seed_demo_refuses_real_accounts_and_is_idempotent(client, monkeypatch) -> None:
    from scripts import seed_demo

    with pytest.raises(SystemExit):
        seed_demo.seed("owner@example.com")

    db = SessionLocal()
    try:
        demo = User(
            id=str(uuid.uuid4()),
            email=f"demo-{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password(PASSWORD),
            role="member",
        )
        db.add(demo)
        db.commit()
        email, demo_id = demo.email, demo.id
    finally:
        db.close()

    monkeypatch.setattr(get_settings(), "data_scope", "household")
    with pytest.raises(SystemExit):
        seed_demo.seed(email)
    monkeypatch.setattr(get_settings(), "data_scope", "owner")

    first = seed_demo.seed(email)
    second = seed_demo.seed(email)
    assert first["device"] == second["device"]
    assert first["glucose"] >= 14 * 288

    db = SessionLocal()
    try:
        values = [v for (v,) in db.query(GlucoseSample.value).filter(GlucoseSample.device_id == first["device"])]
        assert len(values) == second["glucose"]
        in_range = sum(1 for v in values if 70 <= v <= 200) / len(values)
        assert in_range > 0.6
        assert min(values) >= 40 and max(values) <= 400
        assert db.query(Meal).filter(Meal.device_id == first["device"]).count() == second["meals"]
        assert db.query(WeightEntry).filter(WeightEntry.owner_user_id == demo_id).count() == second["weight"]
    finally:
        db.close()
