"""Padel: the owner's only sport.

The Galaxy Watch has no padel type, so games are recorded as "Other" (Samsung Health) or come
through Health Connect as "Workout 0" (other workout). Those are padel; walks stay walks.
This module names synced workouts that way and builds the monthly padel dashboard.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date as date_cls
from typing import Any

from sqlalchemy.orm import Session

from app.models import ActivityDay, SportMatch

PADEL = "Padel"

# Unlabelled watch workouts: Samsung Health's "Other", Health Connect's OTHER_WORKOUT (0)
UNLABELLED = {"other", "other workout", "workout", "workout 0", "custom"}

# Health Connect exercise types the phone stores as "Workout <n>"
HEALTH_CONNECT_NAMES = {"workout 79": "Walking", "workout 56": "Running", "workout 8": "Biking"}


def normalize_workout(workout: dict[str, Any]) -> dict[str, Any]:
    """Return the workout with its real name (padel, walking...) and a sportType."""
    if not isinstance(workout, dict):
        return workout
    name = str(workout.get("name") or "").strip()
    key = name.lower()
    out = dict(workout)
    if key in UNLABELLED:
        out["name"] = PADEL
        out["sportType"] = "padel"
    elif key in HEALTH_CONNECT_NAMES:
        out["name"] = HEALTH_CONNECT_NAMES[key]
        out["sportType"] = out["name"].lower()
    elif key == "padel":
        out["sportType"] = "padel"
    elif key in ("walking", "walk"):
        out["sportType"] = "walking"
    return out


def normalize_workouts(items: list[Any]) -> list[Any]:
    return [normalize_workout(w) if isinstance(w, dict) else w for w in items]


def _minutes(value: Any) -> int:
    try:
        return max(0, int(round(float(value or 0))))
    except (TypeError, ValueError):
        return 0


def padel_days(db: Session, device_ids: list[str]) -> dict[str, dict[str, float]]:
    """Minutes and calories of padel per day, watch and manual logs merged.

    The watch often splits one evening into several sessions, so a day counts once, and when a
    game was both recorded on the watch and logged by hand the larger of the two is kept.
    """
    watch: dict[str, dict[str, float]] = defaultdict(lambda: {"minutes": 0.0, "kcal": 0.0})
    q = db.query(ActivityDay)
    if device_ids:
        q = q.filter(ActivityDay.device_id.in_(device_ids))
    best_rows: dict[str, ActivityDay] = {}
    for row in q.all():
        cur = best_rows.get(row.date)
        if not cur or (row.steps or 0) >= (cur.steps or 0):
            best_rows[row.date] = row
    for day, row in best_rows.items():
        try:
            items = json.loads(row.workouts_json or "[]")
        except json.JSONDecodeError:
            continue
        for w in items if isinstance(items, list) else []:
            w = normalize_workout(w)
            if isinstance(w, dict) and w.get("sportType") == "padel":
                watch[day]["minutes"] += _minutes(w.get("durationMin"))
                watch[day]["kcal"] += float(w.get("calories") or 0)

    manual: dict[str, float] = defaultdict(float)
    mq = db.query(SportMatch).filter(SportMatch.sport.ilike("padel"))
    if device_ids:
        mq = mq.filter(SportMatch.device_id.in_(device_ids))
    for m in mq.all():
        manual[m.date] += _minutes(m.duration_min)

    days: dict[str, dict[str, float]] = {}
    for day in set(watch) | set(manual):
        minutes = max(watch[day]["minutes"] if day in watch else 0, manual.get(day, 0))
        # A hand-logged game without a duration still counts as a day played
        days[day] = {"minutes": minutes, "kcal": watch[day]["kcal"] if day in watch else 0.0}
    return days


def padel_stats(db: Session, device_ids: list[str], today: date_cls | None = None) -> dict[str, Any]:
    today = today or date_cls.today()
    days = padel_days(db, device_ids)
    if not days:
        return {"months": [], "summary": None, "weekdays": [0] * 7}

    first = min(date_cls.fromisoformat(d) for d in days)
    months: list[dict[str, Any]] = []
    y, m = first.year, first.month
    while (y, m) <= (today.year, today.month):
        key = f"{y:04d}-{m:02d}"
        in_month = [v for d, v in days.items() if d.startswith(key)]
        minutes = sum(v["minutes"] for v in in_month)
        months.append(
            {
                "month": key,
                "days": len(in_month),
                "hours": round(minutes / 60, 1),
                "avgSessionMin": round(minutes / len(in_month)) if in_month else 0,
                "kcal": round(sum(v["kcal"] for v in in_month)),
            }
        )
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    weekdays = [0] * 7
    for d in days:
        weekdays[date_cls.fromisoformat(d).weekday()] += 1

    # Averages skip the running month and a first month that started partway through
    full = months[(1 if first.day > 1 else 0):-1] or months
    total_min = sum(v["minutes"] for v in days.values())
    played = sorted(days)
    longest_day = max(days.items(), key=lambda kv: kv[1]["minutes"])
    weeks = max(1.0, ((today - first).days + 1) / 7)
    return {
        "months": months,
        "weekdays": weekdays,
        "summary": {
            "since": played[0],
            "lastPlayed": played[-1],
            "daysPlayed": len(days),
            "totalHours": round(total_min / 60, 1),
            "avgHoursPerMonth": round(sum(mo["hours"] for mo in full) / len(full), 1),
            "avgDaysPerMonth": round(sum(mo["days"] for mo in full) / len(full), 1),
            "avgSessionMin": round(total_min / len(days)),
            "perWeek": round(len(days) / weeks, 1),
            "longestMin": round(longest_day[1]["minutes"]),
            "longestDate": longest_day[0],
            "thisMonthHours": months[-1]["hours"],
            "thisMonthDays": months[-1]["days"],
        },
    }
