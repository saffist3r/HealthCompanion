"""Name past watch workouts: padel games by length (and heart rate when known), walks as walks

Data only. Samsung Health's "Other" and Health Connect's "Workout 0" (other workout) are the
owner's padel games when the day's unlabelled sessions add up to an hour or more (games last
1 h 30 or more and the watch often splits them); "Workout 79" is walking. Short one-offs stay
"Other"; anything else is left as it is.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-14 12:00:00
"""

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Kept here rather than imported, so the migration stays as it was written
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


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, workouts_json FROM activity_days")).fetchall()
    for row_id, raw in rows:
        try:
            items = json.loads(raw or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(items, list):
            continue
        renamed = label_day(items)
        if renamed != items:
            bind.execute(
                sa.text("UPDATE activity_days SET workouts_json = :w WHERE id = :id"),
                {"w": json.dumps(renamed), "id": row_id},
            )


def downgrade() -> None:
    # The original labels carried no information ("Other", "Workout 0"); nothing to restore.
    pass
