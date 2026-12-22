"""Fill a demo account with 14 days of fake data (store screenshots, reviewers).

    python -m scripts.seed_demo demo@example.com

Only accounts whose email starts with ``demo`` are accepted, so a real account can never be
touched. The data lives on one device, ``dev_demo_<hash>``, owned by that account; re-running
wipes that device's rows (and the account's weight log) and writes them again.

Refuses to run with DATA_SCOPE=household, where every account would see the fake data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select

from app.core.config import get_settings
from app.core.database import Base, SessionLocal
from app.models import (
    ActivityDay,
    Device,
    GlucoseSample,
    Injury,
    InjuryPainLog,
    Meal,
    PumpLogEvent,
    User,
    WeightEntry,
)
from app.services.body_profile import ensure_body_defaults

DAYS = 14
STEP = timedelta(minutes=5)

MEALS = {
    "breakfast": [
        ("Oat porridge with banana", 55, 9, 7),
        ("Two eggs, wholegrain toast", 30, 18, 14),
        ("Greek yogurt, granola, berries", 42, 16, 9),
    ],
    "lunch": [
        ("Chicken couscous with vegetables", 70, 35, 14),
        ("Tuna salad and baguette", 50, 28, 12),
        ("Pasta bolognese", 80, 30, 18),
        ("Lentil soup and bread", 60, 20, 8),
    ],
    "dinner": [
        ("Grilled salmon, rice, green beans", 55, 34, 16),
        ("Homemade pizza, two slices", 65, 24, 20),
        ("Chicken tajine with bread", 60, 32, 15),
        ("Omelette and salad", 15, 22, 18),
    ],
}


def demo_device_id(email: str) -> str:
    return "dev_demo_" + hashlib.sha256(email.encode()).hexdigest()[:12]


def wipe_device(db, device_id: str) -> None:
    """Delete every row linked to ``device_id`` (all device tables), keep the device."""
    injuries = select(Injury.id).where(Injury.device_id == device_id)
    db.execute(
        delete(InjuryPainLog).where(or_(InjuryPainLog.device_id == device_id, InjuryPainLog.injury_id.in_(injuries)))
    )
    for table in reversed(Base.metadata.sorted_tables):
        if table.name == Device.__tablename__:
            continue
        cols = [fk.parent for fk in table.foreign_keys if fk.target_fullname == "devices.id"]
        if cols:
            db.execute(delete(table).where(or_(*[c == device_id for c in cols])))


def _meal_bump(minutes_since: float, carbs: float) -> float:
    """Glucose rise after a bolused meal: peak around 60 min, back near baseline by 3 h."""
    if minutes_since < 0 or minutes_since > 240:
        return 0.0
    t = minutes_since / 60.0
    return carbs * 1.7 * t * math.exp(1 - t) * (1.0 if t < 1 else math.exp(-(t - 1) * 0.35))


def build(db, user: User, device_id: str, rng: random.Random) -> dict[str, int]:
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    now -= timedelta(minutes=now.minute % 5)
    start = (now - timedelta(days=DAYS)).replace(hour=0, minute=0)

    meals: list[tuple[datetime, float]] = []
    padel: list[tuple[datetime, int]] = []
    lows: list[datetime] = []
    counts = {"meals": 0, "pump": 0, "activity": 0, "glucose": 0}

    for d in range(DAYS + 1):
        day = start + timedelta(days=d)
        if day > now:
            break
        date_key = day.strftime("%Y-%m-%d")
        plan = [("breakfast", 7, 30), ("lunch", 12, 45), ("dinner", 19, 45)]
        if rng.random() < 0.3:  # skipped breakfast some days
            plan = plan[1:]
        for meal_type, hour, jitter in plan:
            eaten = day + timedelta(hours=hour, minutes=rng.randint(0, jitter))
            if eaten > now:
                continue
            name, carbs, protein, fat = rng.choice(MEALS[meal_type])
            carbs = round(carbs * rng.uniform(0.85, 1.15))
            kcal = round(carbs * 4 + protein * 4 + fat * 9)
            macros = {"carbsG": carbs, "proteinG": protein, "fatG": fat, "fiberG": 5, "caloriesKcal": kcal, "sugarG": 8}
            db.add(
                Meal(
                    id=str(uuid.uuid4()),
                    device_id=device_id,
                    eaten_at=eaten,
                    meal_type=meal_type,
                    photos_json="[]",
                    items_json=json.dumps([{"name": name, "portion": "1 plate", "macros": macros}]),
                    macros_json=json.dumps(macros),
                    notes=None,
                    ai_summary=f"{name}: about {carbs} g of carbs.",
                    source="manual",
                )
            )
            counts["meals"] += 1
            # Sometimes the bolus comes late: a bigger spike follows.
            late = rng.random() < 0.2
            meals.append((eaten, carbs * (1.5 if late else 1.0)))
            bolus_at = eaten + timedelta(minutes=rng.randint(20, 40) if late else -rng.randint(0, 10))
            if bolus_at <= now:
                units = round(carbs / 10 * rng.uniform(0.9, 1.1) * 2) / 2
                db.add(_pump(device_id, "insulin_delivered", bolus_at, units=units))
                counts["pump"] += 1

        padel_today = d in (3, 10) or (d % 7 == 5 and rng.random() < 0.5)
        workouts = []
        if padel_today:
            game = day + timedelta(hours=18, minutes=rng.randint(0, 30))
            minutes = rng.randint(85, 110)
            if game + timedelta(minutes=minutes) <= now:
                padel.append((game, minutes))
                workouts.append(
                    {
                        "name": "Padel",
                        "sportType": "padel",
                        "durationMin": minutes,
                        "meanHr": rng.randint(128, 145),
                        "calories": minutes * 9,
                        "startTime": int(game.timestamp() * 1000),
                    }
                )
        elif rng.random() < 0.4:
            walk = day + timedelta(hours=13, minutes=rng.randint(0, 40))
            if walk <= now:
                workouts.append({"name": "Walking", "sportType": "walking", "durationMin": rng.randint(25, 45)})
        partial = 1.0 if d < DAYS else max(0.05, (now - day).total_seconds() / 86400)
        steps = int(rng.randint(5500, 11000) * partial) + (4500 if workouts and padel_today else 0)
        db.add(
            ActivityDay(
                id=str(uuid.uuid4()),
                device_id=device_id,
                date=date_key,
                steps=steps,
                active_minutes=int(steps / 110) + sum(w["durationMin"] for w in workouts),
                calories_burned=round(1900 + steps * 0.04 + sum(w.get("calories", 0) for w in workouts)),
                energy_score=rng.randint(55, 92),
                workouts_json=json.dumps(workouts),
                source="demo",
            )
        )
        counts["activity"] += 1

    # CGM curve: slow baseline drift + dawn rise + meal bumps - padel drop, with sensor noise.
    drift = 0.0
    t = start
    value = 110.0
    in_low = in_high = False
    samples = []
    while t <= now:
        drift += rng.gauss(0, 1.6)
        drift *= 0.985
        hour = t.hour + t.minute / 60
        target = 124 + drift * 2.5
        target += 25 * math.exp(-((hour - 6.5) ** 2) / 2)  # dawn phenomenon
        target += sum(_meal_bump((t - at).total_seconds() / 60, c) for at, c in meals)
        for game, minutes in padel:
            since = (t - game).total_seconds() / 60
            if 0 <= since <= minutes + 60:
                target -= 60 * math.sin(math.pi * since / (minutes + 60))
        value += (target - value) * 0.35 + rng.gauss(0, 2.0)
        value = max(45.0, min(330.0, value))
        samples.append(
            GlucoseSample(id=str(uuid.uuid4()), device_id=device_id, value=round(value), unit="mg/dL", timestamp=t)
        )
        if value < 70 and not in_low:
            lows.append(t)
            db.add(_pump(device_id, "low", t))
            counts["pump"] += 1
        if value > 250 and not in_high:
            db.add(_pump(device_id, "high", t))
            counts["pump"] += 1
        in_low, in_high = value < 70, value > 250
        t += STEP
    db.add_all(samples)
    counts["glucose"] = len(samples)
    return counts


def _pump(device_id: str, kind: str, ts: datetime, units: float | None = None) -> PumpLogEvent:
    messages = {
        "insulin_delivered": f"Delivered {units} U of insulin",
        "low": "Low glucose",
        "high": "High glucose",
    }
    return PumpLogEvent(
        id=str(uuid.uuid4()),
        device_id=device_id,
        kind=kind,
        title=messages.get(kind, kind),
        message=messages.get(kind, kind),
        units=units,
        package_id="demo.pump",
        raw_text=messages.get(kind, kind),
        timestamp=ts,
    )


def seed_weight(db, user: User, rng: random.Random) -> int:
    """A gently falling weight log, one entry every 3 days."""
    db.execute(delete(WeightEntry).where(WeightEntry.owner_user_id == user.id))
    today = datetime.now(UTC).date()
    kg = 78.0
    n = 0
    for back in range(DAYS, -1, -3):
        day = today - timedelta(days=back)
        db.add(WeightEntry(id=str(uuid.uuid4()), owner_user_id=user.id, date=day.isoformat(), weight_kg=round(kg, 1)))
        kg -= rng.uniform(0.0, 0.4)
        n += 1
    return n


def seed(email: str, *, seed_value: int | None = None) -> dict[str, int]:
    email = email.strip().lower()
    if not email.startswith("demo"):
        raise SystemExit(f"Refusing: {email!r} does not start with 'demo'. Only demo accounts can be seeded.")
    if get_settings().data_scope == "household":
        raise SystemExit("Refusing: DATA_SCOPE is 'household', so every account would see this fake data.")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            raise SystemExit(f"No user with email {email!r}. Create it first (admin > users).")
        ensure_body_defaults(db, user.id)  # commits on first run; demo keeps the default targets
        device_id = demo_device_id(email)
        device = db.get(Device, device_id)
        if device and device.owner_user_id not in (None, user.id):
            raise SystemExit(f"Device {device_id} belongs to another user; refusing.")
        if not device:
            device = Device(id=device_id, owner_user_id=user.id, label="Demo phone")
            db.add(device)
            db.flush()
        device.owner_user_id = user.id
        wipe_device(db, device_id)
        rng = random.Random(
            seed_value if seed_value is not None else int(hashlib.sha256(email.encode()).hexdigest()[:8], 16)
        )
        counts = build(db, user, device_id, rng)
        counts["weight"] = seed_weight(db, user, rng)
        db.commit()
        return {"device": device_id, **counts}  # type: ignore[dict-item]
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("email")
    args = parser.parse_args(argv)
    result = seed(args.email)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
