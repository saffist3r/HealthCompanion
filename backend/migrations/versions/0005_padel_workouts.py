"""Name past watch workouts: unlabelled ones are padel, Health Connect numbers get their names

Data only. Samsung Health's "Other" and Health Connect's "Workout 0" (other workout) are the
owner's padel games; "Workout 79" is walking. Walks and anything else are left as they are.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-14 12:00:00
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Kept here rather than imported, so the migration stays as it was written
UNLABELLED = {"other", "other workout", "workout", "workout 0", "custom"}
HEALTH_CONNECT_NAMES = {"workout 79": "Walking", "workout 56": "Running", "workout 8": "Biking"}


def _rename(workout):
    if not isinstance(workout, dict):
        return workout
    key = str(workout.get("name") or "").strip().lower()
    if key in UNLABELLED:
        return {**workout, "name": "Padel", "sportType": "padel"}
    if key in HEALTH_CONNECT_NAMES:
        name = HEALTH_CONNECT_NAMES[key]
        return {**workout, "name": name, "sportType": name.lower()}
    return workout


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
        renamed = [_rename(w) for w in items]
        if renamed != items:
            bind.execute(
                sa.text("UPDATE activity_days SET workouts_json = :w WHERE id = :id"),
                {"w": json.dumps(renamed), "id": row_id},
            )


def downgrade() -> None:
    # The original labels carried no information ("Other", "Workout 0"); nothing to restore.
    pass
