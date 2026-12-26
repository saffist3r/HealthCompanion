"""Monthly averages for the personal coach (GET /integrations/monthly-summary).

Direct, read-only queries on the few columns needed. The daily report loader is not used here: it runs
a dozen queries per day and loads meals, pump events, injuries and notes that must not leave the app.
"""

from __future__ import annotations

import json
import re
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session

from app.models import ActivityDay, DayCheckIn, Device, GlucoseSample, SportMatch, User
from app.services.body_profile import user_glucose_targets
from app.services.padel import UNLABELLED, _minutes, label_day
from app.services.reports import paris_day_bounds

# The same session has different names on the watch ("Weight machine") and in the manual log ("gym").
_KINDS = (
    ("gym", re.compile(r"\b(gym|weight|strength|circuit|bench press)")),
    ("running", re.compile(r"\b(run|jog|treadmill)")),
    ("cycling", re.compile(r"\b(cycl|bik)")),
    ("swimming", re.compile(r"\bswim")),
    ("walking", re.compile(r"\bwalk")),
)
_UNKNOWN = "unknown"

Workout = tuple[str, int]  # (kind, minutes)


def _kind(name: Any) -> str:
    key = str(name or "").strip().lower()
    if not key or key in UNLABELLED or key == "other exercise" or re.fullmatch(r"workout \d*", key):
        return _UNKNOWN
    return next((kind for kind, pattern in _KINDS if pattern.search(key)), key)


def _watch_sessions(workouts_json: str | None) -> list[Workout]:
    try:
        items = json.loads(workouts_json or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(items, list):
        return []
    sessions = [
        (_kind(w.get("name")), _minutes(w.get("durationMin"))) for w in label_day(items) if isinstance(w, dict)
    ]
    return [s for s in sessions if s[1] > 0]


def merge_day(watch: list[Workout], manual: list[Workout]) -> tuple[int, int, int]:
    """One day's (workouts, workout minutes, padel matches), each session counted once.

    A hand-logged session is paired with a watch session of the same kind, else with one whose kind is
    unknown; a pair counts once, with the longer duration. Walks are dropped.
    """
    logged_games = sum(1 for kind, _ in manual if kind == "padel")
    watch_game = any(kind == "padel" for kind, _ in watch)
    # The watch often splits one game into several sessions: it proves one match, never several.
    matches = max(logged_games, int(watch_game))
    if logged_games and not watch_game:
        watch = [s for s in watch if s[0] != _UNKNOWN]  # the watch's unnamed record of that game

    left = [s for s in watch if s[0] not in ("padel", "walking")]
    todo = [s for s in manual if s[0] not in ("padel", "walking")]
    done: list[int] = []
    for exact in (True, False):
        unpaired = []
        for kind, minutes in todo:
            pair = next((s for s in left if (s[0] == kind if exact else _UNKNOWN in (s[0], kind))), None)
            if pair is None:
                unpaired.append((kind, minutes))
            else:
                left.remove(pair)
                done.append(max(minutes, pair[1]))
        todo = unpaired
    done += [minutes for _, minutes in left + todo]
    return len(done), sum(done), matches


def _sleep(db: Session, ids: list[str], first: str, last: str) -> dict[str, Any]:
    rows = (
        db.query(DayCheckIn.date, DayCheckIn.sleep_hours)
        .filter(
            DayCheckIn.device_id.in_(ids),
            DayCheckIn.date >= first,
            DayCheckIn.date <= last,
            DayCheckIn.sleep_hours > 0,
        )
        .order_by(DayCheckIn.updated_at.asc())
        .all()
    )
    nights = {day: hours for day, hours in rows}  # latest check-in wins when two devices logged a day
    return {
        "avgHours": round(sum(nights.values()) / len(nights), 2) if nights else None,
        "nights": len(nights),
    }


def _steps_and_sport(
    db: Session, ids: list[str], first: str, last: str, today: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    steps: dict[str, int] = {}
    watch: dict[str, list[Workout]] = {}
    manual: dict[str, list[Workout]] = defaultdict(list)
    for day, count, workouts_json in db.query(ActivityDay.date, ActivityDay.steps, ActivityDay.workouts_json).filter(
        ActivityDay.device_id.in_(ids), ActivityDay.date >= first, ActivityDay.date <= last
    ):
        # Devices report the same body: keep the fullest record of a day, never add them up.
        if count and day < today:
            steps[day] = max(count, steps.get(day, 0))
        sessions = _watch_sessions(workouts_json)
        if sum(m for _, m in sessions) > sum(m for _, m in watch.get(day, [])):
            watch[day] = sessions
    for day, sport, minutes in db.query(SportMatch.date, SportMatch.sport, SportMatch.duration_min).filter(
        SportMatch.device_id.in_(ids), SportMatch.date >= first, SportMatch.date <= last
    ):
        manual[day].append((_kind(sport), _minutes(minutes)))

    days = [merge_day(watch.get(day, []), manual.get(day, [])) for day in watch.keys() | manual.keys()]
    return (
        {"avgPerDay": round(sum(steps.values()) / len(steps)) if steps else None, "days": len(steps)},
        {
            "workouts": sum(d[0] for d in days),
            "workoutMinutes": sum(d[1] for d in days),
            "padelMatches": sum(d[2] for d in days),
        },
    )


def _glucose(db: Session, ids: list[str], first: date, last: date, low: float, high: float) -> dict[str, Any]:
    is_mg = func.lower(GlucoseSample.unit) == "mg/dl"
    mmol_as_mg = GlucoseSample.value * 18.0182  # same factor as glucose_stats.to_mg_dl
    in_range = or_(
        and_(is_mg, GlucoseSample.value.between(low, high)),
        and_(~is_mg, mmol_as_mg.between(low, high)),
    )
    total = good = days = 0
    day = first
    # One indexed COUNT per Paris day (31 at most): exact on DST days, and no reading leaves the database.
    while day <= last:
        start, end = paris_day_bounds(day.isoformat())
        count, inside = (
            db.query(func.count(GlucoseSample.id), func.sum(case((in_range, 1), else_=0)))
            .filter(GlucoseSample.device_id.in_(ids), GlucoseSample.timestamp >= start, GlucoseSample.timestamp < end)
            .one()
        )
        total += count
        good += inside or 0
        days += bool(count)
        day += timedelta(days=1)
    return {"timeInRangePct": round(good * 100 / total, 1) if total else None, "days": days}


def build_monthly_summary(db: Session, user: User | None, end: date, count: int, today: date) -> list[dict[str, Any]]:
    """``count`` months up to the one containing ``end``, oldest first. ``today`` is the Paris day."""
    # Always the account's own devices, even with DATA_SCOPE=household.
    ids = [row[0] for row in db.query(Device.id).filter(Device.owner_user_id == user.id)] if user else []
    targets = user_glucose_targets(db, user.id if user else None)
    months: list[dict[str, Any]] = []
    first = end.replace(day=1)
    for _ in range(count):
        last = first.replace(day=monthrange(first.year, first.month)[1])
        complete = last < today
        through = last if complete else today
        span = (first.isoformat(), through.isoformat())
        steps, sport = _steps_and_sport(db, ids, *span, today.isoformat())
        months.append(
            {
                "month": first.strftime("%Y-%m"),
                "complete": complete,
                "through": through.isoformat(),
                "sleep": _sleep(db, ids, *span),
                "steps": steps,
                "sport": sport,
                "glucose": _glucose(db, ids, first, through, targets["tirLowMgDl"], targets["tirHighMgDl"]),
            }
        )
        first = (first - timedelta(days=1)).replace(day=1)
    return months[::-1]
