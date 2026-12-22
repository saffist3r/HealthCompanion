"""Per-account data: body profile, weight, debriefs and report shares get an owner

Before this, body_profile / weight_entries / day_debriefs were shared by every account and
report_shares was unique per date. Each row now belongs to a user. Existing rows, devices
without an owner and share links without a creator are given to the first admin (or the first
user when there is no admin), which on a single-owner install is the owner.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OWNED = ("body_profile", "weight_entries", "day_debriefs")


def _first_owner(bind) -> str | None:
    row = bind.execute(
        sa.text(
            "SELECT id FROM users ORDER BY CASE WHEN role = 'admin' THEN 0 ELSE 1 END, created_at, id LIMIT 1"
        )
    ).first()
    return row[0] if row else None


def upgrade() -> None:
    for table in OWNED:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column('owner_user_id', sa.String(length=36), nullable=True))
            batch.create_foreign_key(f'fk_{table}_owner_user_id', 'users', ['owner_user_id'], ['id'])

    bind = op.get_bind()
    owner = _first_owner(bind)
    if owner:
        for table in OWNED:
            bind.execute(sa.text(f"UPDATE {table} SET owner_user_id = :o WHERE owner_user_id IS NULL"), {"o": owner})
        bind.execute(sa.text("UPDATE devices SET owner_user_id = :o WHERE owner_user_id IS NULL"), {"o": owner})
        for table in ("report_shares", "care_shares", "live_shares"):
            bind.execute(
                sa.text(f"UPDATE {table} SET created_by_user_id = :o WHERE created_by_user_id IS NULL"), {"o": owner}
            )

    with op.batch_alter_table('body_profile') as batch:
        batch.create_index('ix_body_profile_owner_user_id', ['owner_user_id'], unique=True)
    with op.batch_alter_table('weight_entries') as batch:
        batch.drop_constraint('uq_weight_date', type_='unique')
        batch.create_unique_constraint('uq_weight_owner_date', ['owner_user_id', 'date'])
        batch.create_index('ix_weight_entries_owner_user_id', ['owner_user_id'], unique=False)
    with op.batch_alter_table('day_debriefs') as batch:
        batch.drop_constraint('uq_day_debrief_date', type_='unique')
        batch.create_unique_constraint('uq_day_debrief_owner_date', ['owner_user_id', 'date'])
        batch.create_index('ix_day_debriefs_owner_user_id', ['owner_user_id'], unique=False)
    with op.batch_alter_table('report_shares') as batch:
        batch.drop_constraint('uq_report_share_date', type_='unique')
        batch.create_unique_constraint('uq_report_share_owner_date', ['created_by_user_id', 'date'])


def downgrade() -> None:
    # Only safe with a single account: the per-date uniques come back.
    with op.batch_alter_table('report_shares') as batch:
        batch.drop_constraint('uq_report_share_owner_date', type_='unique')
        batch.create_unique_constraint('uq_report_share_date', ['date'])
    with op.batch_alter_table('day_debriefs') as batch:
        batch.drop_index('ix_day_debriefs_owner_user_id')
        batch.drop_constraint('uq_day_debrief_owner_date', type_='unique')
        batch.create_unique_constraint('uq_day_debrief_date', ['date'])
    with op.batch_alter_table('weight_entries') as batch:
        batch.drop_index('ix_weight_entries_owner_user_id')
        batch.drop_constraint('uq_weight_owner_date', type_='unique')
        batch.create_unique_constraint('uq_weight_date', ['date'])
    with op.batch_alter_table('body_profile') as batch:
        batch.drop_index('ix_body_profile_owner_user_id')
    for table in OWNED:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f'fk_{table}_owner_user_id', type_='foreignkey')
            batch.drop_column('owner_user_id')
