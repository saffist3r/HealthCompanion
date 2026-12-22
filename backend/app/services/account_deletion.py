"""Self-service account deletion (Google Play requirement).

Removes a user and everything that belongs to them, in one transaction:

- every row in a table that references ``devices.id`` for the devices the user owns
  (``devices.owner_user_id``), then those devices;
- every row in a table that references ``users.id`` for the user: body profile, weight,
  day debriefs, report / care-team / live share links;
- the user row.

Tables are found from the SQLAlchemy metadata, so a new device- or user-linked table is
covered without touching this module.

A device has a single owner: data recorded through a device the user owns goes with them.
Devices and rows owned by other users are never touched.

Meal photo files are removed after the commit, and only when no remaining meal uses them.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy import Table, delete, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import Base
from app.models import Device, Injury, InjuryPainLog, Meal, User

logger = logging.getLogger(__name__)


class LastAdminError(Exception):
    """The user is the only admin while other accounts remain."""


def _fk_column(table: Table, target: str) -> list:
    return [fk.parent for fk in table.foreign_keys if fk.target_fullname == target]


def _photo_paths(meal: Meal) -> set[str]:
    paths: set[str] = set()
    if meal.photo_path:
        paths.add(meal.photo_path.strip())
    try:
        raw = json.loads(meal.photos_json or "[]")
    except json.JSONDecodeError:
        raw = []
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, dict) and entry.get("path"):
                paths.add(str(entry["path"]).strip())
    return {p for p in paths if p}


def delete_user_account(db: Session, user: User) -> dict[str, int]:
    """Delete ``user`` and all their data. Commits. Returns rows deleted per table."""
    others = db.query(User).filter(User.id != user.id)
    if user.role == "admin" and others.count() > 0 and others.filter(User.role == "admin").count() == 0:
        raise LastAdminError

    device_ids = [row[0] for row in db.query(Device.id).filter(Device.owner_user_id == user.id).all()]

    photo_paths: set[str] = set()
    if device_ids:
        for meal in db.query(Meal).filter(Meal.device_id.in_(device_ids)).all():
            photo_paths |= _photo_paths(meal)

    counts: dict[str, int] = {}

    def _run(table_name: str, stmt) -> None:
        n = db.execute(stmt).rowcount or 0
        counts[table_name] = counts.get(table_name, 0) + n

    if device_ids:
        # Pain logs hang off injuries too; clear those of the user's injuries first.
        owned_injuries = select(Injury.id).where(Injury.device_id.in_(device_ids))
        _run(
            InjuryPainLog.__tablename__,
            delete(InjuryPainLog).where(
                or_(InjuryPainLog.injury_id.in_(owned_injuries), InjuryPainLog.device_id.in_(device_ids))
            ),
        )

    # Children before parents.
    for table in reversed(Base.metadata.sorted_tables):
        if table.name in (Device.__tablename__, User.__tablename__):
            continue
        conds = []
        if device_ids:
            conds += [col.in_(device_ids) for col in _fk_column(table, "devices.id")]
        conds += [col == user.id for col in _fk_column(table, "users.id")]
        if conds:
            _run(table.name, delete(table).where(or_(*conds)))

    if device_ids:
        _run(Device.__tablename__, delete(Device).where(Device.id.in_(device_ids)))
    _run(User.__tablename__, delete(User).where(User.id == user.id))
    db.commit()

    _remove_photo_files(db, photo_paths)
    return {k: v for k, v in counts.items() if v}


def _remove_photo_files(db: Session, paths: set[str]) -> None:
    if not paths:
        return
    root = Path(get_settings().upload_dir).resolve()
    for name in paths:
        still_used = (
            db.query(Meal.id).filter(or_(Meal.photo_path == name, Meal.photos_json.contains(json.dumps(name)))).first()
        )
        if still_used:
            continue
        try:
            full = (root / name).resolve()
            if not full.is_relative_to(root) or full == root:
                continue
            full.unlink(missing_ok=True)
        except OSError:
            logger.warning("Account deletion: could not remove photo %s", name, exc_info=True)
