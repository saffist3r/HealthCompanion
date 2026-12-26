"""/integrations/monthly-summary: figures, bounds, and nothing beyond the approved fields."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.deps import primary_user
from app.models import (
    ActivityDay,
    DayCheckIn,
    Device,
    GlucoseSample,
    Injury,
    Meal,
    PumpLogEvent,
    SportMatch,
    User,
    WorkoutPlan,
)
from app.routers import integrations
from app.services.monthly_summary import merge_day

URL = "/integrations/monthly-summary"
AUTH = {"Authorization": f"Bearer {os.environ['TEST_INTEGRATION_KEY']}"}
EMPTY = {
    "sleep": {"avgHours": None, "nights": 0},
    "steps": {"avgPerDay": None, "days": 0},
    "sport": {"workouts": 0, "workoutMinutes": 0, "padelMatches": 0},
    "glucose": {"timeInRangePct": None, "days": 0},
}


def _id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def now(monkeypatch):
    def freeze(value: str) -> None:
        monkeypatch.setattr(integrations, "_now", lambda: datetime.fromisoformat(value).astimezone(timezone.utc))

    freeze("2024-12-26T12:00:00+01:00")
    return freeze


@pytest.fixture
def add(client):
    """Insert rows for a throwaway device of the primary account (or of another one)."""
    db = SessionLocal()
    devices: list[str] = []
    users: list[str] = []

    def device(owner: str | None = None) -> str:
        devices.append(f"monthly-{_id()}")
        db.add(Device(id=devices[-1], owner_user_id=owner or primary_user(db).id))
        db.commit()
        return devices[-1]

    def other_user() -> str:
        users.append(_id())
        db.add(User(id=users[-1], email=f"{users[-1]}@example.com", password_hash="x", role="member"))
        db.commit()
        return users[-1]

    def insert(model, dev: str | None = None, **values) -> None:
        if dev is None:
            dev = devices[0] if devices else device()
        db.add(model(id=_id(), device_id=dev, **values))
        db.commit()

    insert.device, insert.other_user = device, other_user
    yield insert
    for dev in devices:
        db.delete(db.get(Device, dev))
    db.commit()
    for user in users:
        db.delete(db.get(User, user))
    db.commit()
    db.close()


def _glucose(add, when: str, value: float, unit: str = "mg/dL", dev: str | None = None) -> None:
    add(GlucoseSample, dev, value=value, unit=unit, timestamp=datetime.fromisoformat(when).astimezone(timezone.utc))


def _workouts(*items: tuple[str, int]) -> str:
    return json.dumps([{"name": name, "durationMin": minutes} for name, minutes in items])


def _get(client, **params) -> list[dict]:
    res = client.get(URL, params=params, headers=AUTH)
    assert res.status_code == 200, res.text
    assert res.json()["timezone"] == "Europe/Paris"
    return res.json()["months"]


def test_auth(client, auth_headers) -> None:
    assert client.get(URL).status_code == 401
    for header in ("Bearer hc_wrong", "Bearer ", AUTH["Authorization"][7:], auth_headers["Authorization"]):
        assert client.get(URL, headers={"Authorization": header}).status_code == 401, header


def test_defaults_to_the_running_month_and_the_one_before(client, now) -> None:
    months = _get(client)
    assert [(m["month"], m["complete"], m["through"]) for m in months] == [
        ("2024-11", True, "2024-11-30"),
        ("2024-12", False, "2024-12-26"),
    ]


def test_bounds(client, now) -> None:
    assert [m["month"] for m in _get(client, end="2024-01", months=3)] == ["2023-11", "2023-12", "2024-01"]
    assert [m["through"] for m in _get(client, end="2024-02", months=1)] == ["2024-02-29"]
    bad = [{"months": v} for v in ("0", "4", "-1", "two", "1.5", "")]
    bad += [{"end": v} for v in ("2025-01", "2024-13", "2024-1", "2024-12-01", "nope", "0001-01")]
    for params in bad:
        assert client.get(URL, params=params, headers=AUTH).status_code == 400, params


def test_missing_data_is_null_not_zero(client, now, add) -> None:
    assert all({k: m[k] for k in EMPTY} == EMPTY for m in _get(client))
    # Rows that carry no value are missing data too
    add(DayCheckIn, date="2024-12-02")
    add(DayCheckIn, date="2024-12-03", sleep_hours=0)
    add(ActivityDay, date="2024-12-02", steps=0, energy_score=70)
    december = _get(client, months=1)[0]
    assert {k: december[k] for k in EMPTY} == EMPTY


def test_averages_only_use_days_with_data(client, now, add) -> None:
    add(DayCheckIn, date="2024-12-02", sleep_hours=6)
    add(DayCheckIn, date="2024-12-20", sleep_hours=7.5)
    add(DayCheckIn, date="2024-11-30", sleep_hours=9)
    add(ActivityDay, date="2024-12-02", steps=4000)
    add(ActivityDay, date="2024-12-20", steps=9000)
    second = add.device()
    add(ActivityDay, second, date="2024-12-20", steps=8000)  # same day, second device
    november, december = _get(client)
    assert december["sleep"] == {"avgHours": 6.75, "nights": 2}
    assert december["steps"] == {"avgPerDay": 6500, "days": 2}
    assert november["sleep"] == {"avgHours": 9.0, "nights": 1}


def test_partial_today_is_left_out_of_steps(client, now, add) -> None:
    add(ActivityDay, date="2024-12-25", steps=8000)
    add(ActivityDay, date="2024-12-26", steps=500, workouts_json=_workouts(("Weight machine", 45)))
    december = _get(client, months=1)[0]
    assert december["steps"] == {"avgPerDay": 8000, "days": 1}
    assert december["sport"]["workouts"] == 1  # a session done today is done
    now("2024-12-01T09:00:00+01:00")
    assert _get(client, months=1)[0]["steps"] == {"avgPerDay": None, "days": 0}
    now("2024-12-31T23:59:00+01:00")
    assert _get(client, months=1)[0]["complete"] is False


def test_time_in_range_is_pooled_over_readings(client, now, add) -> None:
    # Day one: 4 of 4 in range (bounds included). Day two: 0 of 1. A mean of days would say 50 %.
    for hour, value in ((8, 70), (9, 180), (10, 120)):
        _glucose(add, f"2024-12-03T{hour:02d}:00:00+01:00", value)
    _glucose(add, "2024-12-03T11:00:00+01:00", 6.5, "mmol/L")
    _glucose(add, "2024-12-04T08:00:00+01:00", 181)
    assert _get(client, months=1)[0]["glucose"] == {"timeInRangePct": 80.0, "days": 2}


def test_paris_month_boundaries_and_dst(client, now, add) -> None:
    # Paris is UTC+2 at the end of September and UTC+1 at the end of October
    _glucose(add, "2024-09-30T21:59:00+00:00", 250)
    _glucose(add, "2024-09-30T22:00:00+00:00", 100)
    _glucose(add, "2024-10-31T22:59:00+00:00", 100)
    _glucose(add, "2024-10-31T23:00:00+00:00", 250)
    # The 25-hour day: 00:30 and 23:30 Paris on 27 October are one day
    _glucose(add, "2024-10-26T22:30:00+00:00", 100)
    _glucose(add, "2024-10-27T22:30:00+00:00", 100)
    september, october, november = _get(client, end="2024-11", months=3)
    assert september["glucose"] == {"timeInRangePct": 0.0, "days": 1}
    assert october["glucose"] == {"timeInRangePct": 100.0, "days": 3}
    assert november["glucose"] == {"timeInRangePct": 0.0, "days": 1}


def test_current_month_is_the_paris_one(client, now) -> None:
    now("2024-12-31T23:30:00+00:00")
    assert [(m["month"], m["through"]) for m in _get(client)] == [
        ("2024-12", "2024-12-31"),
        ("2025-01", "2025-01-01"),
    ]


def test_sport_counts_each_session_once(client, now, add) -> None:
    # The same gym session from the watch and the manual log, plus a walk
    add(ActivityDay, date="2024-12-02", steps=1, workouts_json=_workouts(("Weight machine", 50), ("Walking", 30)))
    add(SportMatch, date="2024-12-02", sport="gym", duration_min=60)
    # The same padel game, split in two by the watch
    add(ActivityDay, date="2024-12-04", steps=1, workouts_json=_workouts(("Other", 50), ("Other", 40)))
    add(SportMatch, date="2024-12-04", sport="padel", duration_min=90)
    # Hand-logged only, and an AI plan that was never a session
    add(SportMatch, date="2024-12-06", sport="running", duration_min=30)
    add(WorkoutPlan, title="Plan", duration_min=40, created_at=datetime(2024, 12, 7, 12, tzinfo=timezone.utc))
    assert _get(client, months=1)[0]["sport"] == {"workouts": 2, "workoutMinutes": 90, "padelMatches": 1}


def test_merge_day() -> None:
    assert merge_day([("gym", 40)], [("running", 30)]) == (2, 70, 0)
    assert merge_day([("gym", 40), ("gym", 20)], [("gym", 45)]) == (2, 65, 0)
    assert merge_day([("unknown", 40)], [("gym", 45)]) == (1, 45, 0)
    assert merge_day([("unknown", 40)], [("padel", 0)]) == (0, 0, 1)
    assert merge_day([("padel", 90)], [("padel", 40), ("padel", 40)]) == (0, 0, 2)
    # An exact match is preferred over an unnamed session, whatever the order
    assert merge_day([("unknown", 10), ("gym", 50)], [("gym", 60)]) == (2, 70, 0)


@pytest.mark.parametrize("scope", ["owner", "household"])
def test_other_accounts_are_never_read(client, now, add, monkeypatch, scope) -> None:
    monkeypatch.setattr(get_settings(), "data_scope", scope)
    other = add.device(add.other_user())
    add(DayCheckIn, other, date="2024-12-02", sleep_hours=3)
    add(ActivityDay, other, date="2024-12-02", steps=99999, workouts_json=_workouts(("Running", 30)))
    add(SportMatch, other, date="2024-12-02", sport="padel", duration_min=90)
    _glucose(add, "2024-12-02T08:00:00+01:00", 100, dev=other)
    december = _get(client, months=1)[0]
    assert {k: december[k] for k in EMPTY} == EMPTY


def _paths(obj, prefix: str = "") -> set[str]:
    if isinstance(obj, dict):
        return {p for k, v in obj.items() for p in _paths(v, f"{prefix}.{k}")}
    if isinstance(obj, list):
        return {p for v in obj for p in _paths(v, f"{prefix}[]")}
    return {prefix}


def test_only_the_approved_fields(client, now, add) -> None:
    day = "2024-12-02"
    when = datetime(2024, 12, 2, 12, tzinfo=timezone.utc)
    add(DayCheckIn, date=day, sleep_hours=6.5, mood="low", notes="SECRET")
    add(
        ActivityDay,
        date=day,
        steps=7000,
        calories_burned=2345,
        energy_score=71,
        workouts_json=json.dumps([{"name": "SECRET", "durationMin": 40, "calories": 321, "meanHr": 133}]),
    )
    add(SportMatch, date=day, sport="padel", score="SECRET", opponent="SECRET", notes="SECRET", duration_min=90)
    add(Meal, eaten_at=when, notes="SECRET", macros_json='{"caloriesKcal": 600}')
    add(PumpLogEvent, kind="insulin_delivered", units=4.5, timestamp=when)
    add(Injury, title="SECRET", injury_type="tendinitis", body_area="knee_left", started_on=day, status="active")
    for i, value in enumerate((55, 56, 57, 300, 120)):
        _glucose(add, (when + timedelta(minutes=5 * i)).isoformat(), value)
    res = client.get(URL, headers=AUTH)
    assert "SECRET" not in res.text
    assert _paths(res.json()) == {
        ".timezone",
        ".months[].month",
        ".months[].complete",
        ".months[].through",
        ".months[].sleep.avgHours",
        ".months[].sleep.nights",
        ".months[].steps.avgPerDay",
        ".months[].steps.days",
        ".months[].sport.workouts",
        ".months[].sport.workoutMinutes",
        ".months[].sport.padelMatches",
        ".months[].glucose.timeInRangePct",
        ".months[].glucose.days",
    }
