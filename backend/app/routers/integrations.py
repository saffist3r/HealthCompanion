"""Read-only machine access for trusted automations (e.g. the agents-hub night planner).

Callers authenticate with an integration key (`Authorization: Bearer <key>`), configured on the server as
SHA-256 hashes in INTEGRATION_KEYS, as comma-separated ``name:sha256hex[:resource[+resource]]``. Keys are
read-only and only reach the resources they list (EVENING_BRIEF, MONTHLY_SUMMARY) in this router.
The brief is deliberately minimal: summaries and events, no raw glucose curve, meals, photos, insulin data
or care-visit notes. The monthly summary is narrower still: averages and counts only.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import household_device_ids, primary_user
from app.routers.reports import _load_daily
from app.schemas import MonthlySummaryOut
from app.services.monthly_summary import build_monthly_summary

router = APIRouter(prefix="/integrations", tags=["integrations"])

PARIS = ZoneInfo("Europe/Paris")

# App insights that leak data this brief deliberately leaves out (insulin delivery, care visits).
_EXCLUDED_INSIGHT_PREFIXES = ("Pump log", "Care:")


EVENING_BRIEF = "evening-brief"
MONTHLY_SUMMARY = "monthly-summary"
_RESOURCES = frozenset({EVENING_BRIEF, MONTHLY_SUMMARY})
# Entries without a resource list predate it: they keep what existed then, and never gain a newer resource.
_LEGACY_RESOURCES = frozenset({EVENING_BRIEF})


def _parse_keys(raw: str) -> list[tuple[str, str, frozenset[str]]]:
    """(name, hash, resources) per valid entry; malformed entries are skipped, unknown resources dropped."""
    out = []
    for entry in raw.split(","):
        name, *rest = (part.strip() for part in entry.split(":"))
        if not name or len(rest) not in (1, 2) or not re.fullmatch(r"[0-9a-f]{64}", rest[0].lower()):
            continue
        resources = _LEGACY_RESOURCES
        if len(rest) == 2:
            resources = _RESOURCES & {r.strip() for r in rest[1].split("+")}
        out.append((name, rest[0].lower(), resources))
    return out


def require_integration(resource: str) -> Callable[..., str]:
    """Dependency returning the integration name for a key that may read ``resource``.

    401 for a missing or unknown key, 403 for a valid key without this resource. Constant-time compare
    against every hash.
    """

    def check(authorization: str | None = Header(default=None)) -> str:
        auth = authorization or ""
        raw = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not raw:
            raise HTTPException(status_code=401, detail="Missing integration key")
        digest = hashlib.sha256(raw.encode()).hexdigest()
        found = None
        granted: frozenset[str] = frozenset()
        for name, stored, resources in _parse_keys(get_settings().integration_keys):
            if hmac.compare_digest(stored, digest):
                found = name
                granted |= resources
        if found is None:
            raise HTTPException(status_code=401, detail="Invalid integration key")
        if resource not in granted:
            raise HTTPException(status_code=403, detail="This integration key cannot read this resource")
        return found

    return check


def _pick(d: dict[str, Any] | None, keys: tuple[str, ...]) -> dict[str, Any]:
    d = d or {}
    return {k: d.get(k) for k in keys if k in d}


def _event(e: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    out = _pick(e, keys)
    if e.get("startedAt"):
        out["startTime"] = datetime.fromtimestamp(e["startedAt"] / 1000, tz=PARIS).strftime("%H:%M")
    return out


def _day_brief(daily: dict[str, Any]) -> dict[str, Any]:
    glucose = daily.get("glucose") or {}
    activity = daily.get("activity") or {}
    return {
        "date": daily.get("date"),
        "glucose": {
            **_pick(
                glucose,
                (
                    "readingCount",
                    "avgMgDl",
                    "minMgDl",
                    "maxMgDl",
                    "timeInRangePct",
                    "lowCount",
                    "highCount",
                    "hypoEventCount",
                    "hyperEventCount",
                ),
            ),
            "hypoEvents": [
                _event(e, ("startedAt", "endedAt", "minMgDl", "durationMin"))
                for e in glucose.get("hypoEvents") or []
            ],
            "hyperEvents": [
                _event(e, ("startedAt", "endedAt", "maxMgDl", "durationMin"))
                for e in glucose.get("hyperEvents") or []
            ],
            "overnight": _pick(
                daily.get("overnight"),
                ("ready", "blurb", "minMgDl", "maxMgDl", "endMgDl", "dawnRiseMgDl"),
            ),
        },
        "activity": {
            **_pick(activity, ("steps", "activeMinutes", "caloriesBurned", "energyScore")),
            "workouts": [
                _pick(w, ("name", "durationMin", "calories"))
                for w in activity.get("workouts") or []
                if isinstance(w, dict)
            ],
        },
        "sportMatches": [
            _pick(m, ("sport", "time", "result", "score", "durationMin", "intensity"))
            for m in daily.get("sportMatches") or []
        ],
        "workoutPlans": [_pick(p, ("title", "focus", "durationMin")) for p in daily.get("workoutPlans") or []],
        "checkIn": _pick(
            daily.get("dayCheckIn"),
            ("moodLabel", "wakeQualityLabel", "focusLabel", "overwhelmLabel", "sleepHours"),
        )
        or None,
        "caffeine": [_pick(c, ("drinkLabel", "caffeineMg", "time")) for c in daily.get("caffeineLogs") or []],
        "calorieBalance": daily.get("calorieBalance"),
        "insights": [
            s
            for s in (daily.get("insights") or [])
            if isinstance(s, str) and not s.startswith(_EXCLUDED_INSIGHT_PREFIXES)
        ][:12],
    }


def _injuries(daily: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for inj in daily.get("injuries") or []:
        if inj.get("status") not in ("active", "healing"):
            continue
        today_pain = inj.get("todayPain") or {}
        latest_pain = inj.get("latestPain") or {}
        out.append(
            {
                "title": inj.get("title") or inj.get("injuryTypeLabel"),
                "type": inj.get("injuryTypeLabel"),
                "bodyArea": inj.get("bodyAreaLabel") or inj.get("bodyArea"),
                "status": inj.get("status"),
                "since": inj.get("startedOn"),
                "painToday": today_pain.get("painScore"),
                "latestPain": latest_pain.get("painScore"),
                "latestPainDate": latest_pain.get("date"),
                # Activities the user linked to this injury (sport, gym, kiné…) and their exercise guidance.
                "relatedActivities": inj.get("relatedActivityLabels") or [],
                "exerciseNotes": (inj.get("exerciseNotes") or "").strip()[:300] or None,
            }
        )
    return out


@router.get(f"/{EVENING_BRIEF}")
def evening_brief(
    date: str | None = Query(None, description="Paris day to plan for (YYYY-MM-DD); default today"),
    integration: str = Depends(require_integration(EVENING_BRIEF)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Yesterday's completed day + today so far, for planning tonight's activity and sleep."""
    today = (date or "").strip() or datetime.now(PARIS).strftime("%Y-%m-%d")
    try:
        yesterday = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD") from exc
    # Integration keys belong to the server owner: they read the primary account only.
    owner = primary_user(db)
    ids = household_device_ids(db, owner)
    owner_id = owner.id if owner else None
    today_daily = _load_daily(db, ids, today, owner_id)
    yesterday_daily = _load_daily(db, ids, yesterday, owner_id)
    return {
        "today": today,
        "glucoseTargets": _pick(today_daily.get("glucoseTargets"), ("tirLowMgDl", "tirHighMgDl", "tirGoalPct")),
        "yesterday": _day_brief(yesterday_daily),
        "todaySoFar": _day_brief(today_daily),
        "injuries": _injuries(today_daily),
    }


def _now() -> datetime:
    return datetime.now(timezone.utc)


@router.get(f"/{MONTHLY_SUMMARY}", response_model=MonthlySummaryOut)
def monthly_summary(
    end: str | None = Query(None, description="Last month to return (YYYY-MM); default the current Paris month"),
    # A string, so that a bad value is a 400 like the other checks here and not FastAPI's 422.
    months: str = Query("2", description="Number of months, 1 to 3"),
    integration: str = Depends(require_integration(MONTHLY_SUMMARY)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Monthly averages of the primary account for the personal coach, oldest month first.

    The owner approved exactly these fields (MonthlySummaryOut drops anything else). Days and months are
    Europe/Paris. ``complete`` is false for the running month, whose ``through`` is today. An average with
    no data is null with a count of 0; days without data are left out, never counted as zero.

    - ``sleep.avgHours``: mean of the sleep hours typed in the morning check-ins, over the ``nights`` that
      have one, dated by the day of the check-in. An empty or 0 value is a missing night.
    - ``steps.avgPerDay``: mean of the daily totals over the ``days`` with steps. Today is left out because
      it is not finished. With several devices the highest total of a day is used, not the sum.
    - ``sport.workouts`` / ``workoutMinutes``: watch sessions and hand-logged ones, without padel (counted
      apart) and without walks (already in the steps). A session found in both places counts once, with the
      longer duration. AI workout plans are not sessions and are ignored.
    - ``sport.padelMatches``: per day, the matches logged by hand, or 1 when only the watch saw padel.
    - ``glucose.timeInRangePct``: readings inside the profile's target range / all readings of the month.
      Pooled over readings, not a mean of daily percentages, so a day with a few readings does not weigh as
      much as a full one. ``days`` is the number of days with at least one reading, today included.
    """
    today = _now().astimezone(PARIS).date()
    month = (end or "").strip() or today.strftime("%Y-%m")
    if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", month):
        raise HTTPException(status_code=400, detail="end must be YYYY-MM")
    if month > today.strftime("%Y-%m"):
        raise HTTPException(status_code=400, detail="end must not be a future month")
    if months not in ("1", "2", "3"):
        raise HTTPException(status_code=400, detail="months must be 1, 2 or 3")
    last_month = datetime.strptime(month, "%Y-%m").date()
    return {
        "timezone": "Europe/Paris",
        "months": build_monthly_summary(db, primary_user(db), last_month, int(months), today),
    }
