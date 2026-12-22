"""Padel: the owner's only sport.

The Galaxy Watch has no padel type, so games are recorded as "Other" (Samsung Health) or come
through Health Connect as "Workout 0" (other workout); sometimes the watch even takes a game for a
walk. Games last about 1 h 30 or more at a high heart rate, which is how they are told apart:

- with the session's mean heart rate: an unlabelled session at 120 bpm or more is padel, and so
  is a "walk" of 45 min or more at that rate;
- without it (older data): a day's unlabelled sessions are padel when they add up to an hour or
  more (the watch often splits one evening into several sessions). Short one-offs stay "Other".

Walks stay walks. This module labels synced workouts that way and builds the padel dashboard.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date as date_cls
from typing import Any

from sqlalchemy.orm import Session

from app.models import ActivityDay, SportMatch

PADEL = "Padel"
PADEL_HR = 120  # mean bpm during a game; walks sit well below
PADEL_DAY_MIN = 60  # unlabelled minutes in a day that make it a game when there is no heart rate
WALK_AS_PADEL_MIN = 45

# Unlabelled watch workouts: Samsung Health's "Other", Health Connect's OTHER_WORKOUT (0)
UNLABELLED = {"other", "other workout", "workout", "workout 0", "custom"}
WALKS = {"walking", "walk", "workout 79"}

# Health Connect exercise types the phone stores as "Workout <n>"
HEALTH_CONNECT_NAMES = {"workout 79": "Walking", "workout 56": "Running", "workout 8": "Biking"}


def _mean_hr(workout: dict[str, Any]) -> float | None:
    try:
        hr = float(workout.get("meanHr") or 0)
    except (TypeError, ValueError):
        return None
    return hr if hr > 0 else None


def label_day(items: list[Any]) -> list[Any]:
    """Name one day's synced workouts: padel, walking, or left as they are."""
    workouts = [w for w in items if isinstance(w, dict)]
    no_hr_unlabelled = sum(
        _minutes(w.get("durationMin"))
        for w in workouts
        if str(w.get("name") or "").strip().lower() in UNLABELLED and _mean_hr(w) is None
    )
    out: list[Any] = []
    for w in items:
        if not isinstance(w, dict):
            out.append(w)
            continue
        key = str(w.get("name") or "").strip().lower()
        hr = _mean_hr(w)
        mins = _minutes(w.get("durationMin"))
        label: str | None = None
        if key == "padel":
            label = PADEL
        elif key in UNLABELLED:
            padel = hr >= PADEL_HR if hr is not None else no_hr_unlabelled >= PADEL_DAY_MIN
            label = PADEL if padel else "Other"
        elif key in WALKS:
            padel = hr is not None and hr >= PADEL_HR and mins >= WALK_AS_PADEL_MIN
            label = PADEL if padel else "Walking"
        elif key in HEALTH_CONNECT_NAMES:
            label = HEALTH_CONNECT_NAMES[key]
        if label is None:
            out.append(w)
        else:
            out.append({**w, "name": label, "sportType": label.lower()})
    return out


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
    watch: dict[str, dict[str, float]] = defaultdict(
        lambda: {"minutes": 0.0, "kcal": 0.0, "hrMin": 0.0, "hrSum": 0.0, "maxHr": 0.0}
    )
    q = db.query(ActivityDay)
    if device_ids is not None:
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
        for w in label_day(items) if isinstance(items, list) else []:
            if isinstance(w, dict) and w.get("sportType") == "padel":
                mins = _minutes(w.get("durationMin"))
                watch[day]["minutes"] += mins
                watch[day]["kcal"] += float(w.get("calories") or 0)
                hr = _mean_hr(w)
                if hr is not None and mins:
                    watch[day]["hrMin"] += mins
                    watch[day]["hrSum"] += hr * mins
                try:
                    watch[day]["maxHr"] = max(watch[day]["maxHr"], float(w.get("maxHr") or 0))
                except (TypeError, ValueError):
                    pass

    manual: dict[str, float] = defaultdict(float)
    mq = db.query(SportMatch).filter(SportMatch.sport.ilike("padel"))
    if device_ids is not None:
        mq = mq.filter(SportMatch.device_id.in_(device_ids))
    for m in mq.all():
        manual[m.date] += _minutes(m.duration_min)

    days: dict[str, dict[str, float]] = {}
    for day in set(watch) | set(manual):
        minutes = max(watch[day]["minutes"] if day in watch else 0, manual.get(day, 0))
        # A hand-logged game without a duration still counts as a day played
        w = watch[day] if day in watch else None
        days[day] = {
            "minutes": minutes,
            "kcal": w["kcal"] if w else 0.0,
            # Heart rate averaged over the game's minutes, when the watch sent it
            "meanHr": round(w["hrSum"] / w["hrMin"]) if w and w["hrMin"] else None,
            "maxHr": round(w["maxHr"]) if w and w["maxHr"] else None,
        }
    return days


def padel_stats(db: Session, device_ids: list[str], today: date_cls | None = None) -> dict[str, Any]:
    today = today or date_cls.today()
    days = padel_days(db, device_ids)
    if not days:
        return {"months": [], "days": [], "summary": None, "weekdays": [0] * 7}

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
        # Every day played, for the padel page's day, week and month views
        "days": [
            {
                "date": d,
                "minutes": round(v["minutes"]),
                "kcal": round(v["kcal"]),
                "meanHr": v["meanHr"],
                "maxHr": v["maxHr"],
            }
            for d, v in sorted(days.items())
        ],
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
