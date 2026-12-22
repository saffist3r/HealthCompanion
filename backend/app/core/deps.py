from __future__ import annotations

import jwt
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models import Device, User
from app.services.auth_tokens import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def require_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if not creds or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Missing Authorization Bearer token")
    try:
        payload = decode_access_token(creds.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc

    user_id = str(payload.get("sub") or "")
    user = db.get(User, user_id) if user_id else None
    if not user or not user.active:
        raise HTTPException(status_code=401, detail="User not found or disabled")
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")
    return user


def optional_device_id(
    x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
) -> str | None:
    device_id = (x_device_id or "").strip()
    if not device_id:
        return None
    if len(device_id) < 8:
        raise HTTPException(status_code=400, detail="Invalid X-Device-Id header")
    return device_id


def require_device_id(
    x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
) -> str:
    """Required for phone write paths (glucose sync, meal capture, activity)."""
    device_id = (x_device_id or "").strip()
    if len(device_id) < 8:
        raise HTTPException(status_code=400, detail="Invalid or missing X-Device-Id header")
    return device_id


def ensure_device(
    db: Session, device_id: str, owner_user_id: str | None = None, *, for_write: bool = True
) -> Device:
    """Get or register ``device_id``; an unowned device is claimed by ``owner_user_id``.

    With DATA_SCOPE=owner, writing through a device that belongs to another account is
    refused (403) so one account can never add rows to another account's data. Sign-in
    (``for_write=False``) on such a device is allowed and leaves its owner unchanged.
    """
    device = db.get(Device, device_id)
    if device:
        if (
            for_write
            and owner_user_id
            and device.owner_user_id
            and device.owner_user_id != owner_user_id
            and get_settings().data_scope != "household"
        ):
            raise HTTPException(status_code=403, detail="This device is registered to another account")
        if owner_user_id and not device.owner_user_id:
            device.owner_user_id = owner_user_id
            db.commit()
            db.refresh(device)
        return device
    device = Device(id=device_id, owner_user_id=owner_user_id)
    db.add(device)
    db.commit()
    db.refresh(device)
    return device


def household_device_ids(db: Session, user: User | None) -> list[str]:
    """Device ids whose data ``user`` may read.

    DATA_SCOPE=owner (default): only the devices registered to ``user``; no user, no devices.
    DATA_SCOPE=household: every device, for any caller.

    Always filter with ``column.in_(ids)``: an empty list must match nothing.
    """
    if get_settings().data_scope == "household":
        return [row[0] for row in db.query(Device.id).all()]
    if user is None:
        return []
    return [row[0] for row in db.query(Device.id).filter(Device.owner_user_id == user.id).all()]


def primary_user(db: Session) -> User | None:
    """The account that server-side jobs and integration keys act for.

    ADMIN_EMAIL when it exists, else the first admin, else the first user.
    """
    email = (get_settings().admin_email or "").strip().lower()
    if email:
        user = db.query(User).filter(User.email == email, User.active.is_(True)).first()
        if user:
            return user
    return (
        db.query(User)
        .filter(User.active.is_(True))
        .order_by((User.role != "admin"), User.created_at.asc(), User.id.asc())
        .first()
    )
