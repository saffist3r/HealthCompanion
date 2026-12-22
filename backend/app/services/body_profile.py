"""Load / update body profile & weight history."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import BodyProfile, Device, WeightEntry
from app.services.body_calories import calorie_targets

DEFAULT_PROFILE = {
    "height_cm": 178.0,
    "sex": "male",
    "age_years": 30,
    "activity": "light",
    "deficit_kcal": 500.0,
    "locale": "en",
    "tir_low_mgdl": 70.0,
    "tir_high_mgdl": 180.0,
    "tir_goal_pct": 70.0,
    "daily_carb_target_g": 180.0,
}
DEFAULT_TIR_LOW = 70.0
DEFAULT_TIR_HIGH = 180.0
DEFAULT_TIR_GOAL_PCT = 70.0
DEFAULT_CARB_TARGET_G = 180.0


def glucose_targets_from_profile(profile: BodyProfile | None = None) -> dict[str, float]:
    low = float(getattr(profile, "tir_low_mgdl", None) or DEFAULT_TIR_LOW)
    high = float(getattr(profile, "tir_high_mgdl", None) or DEFAULT_TIR_HIGH)
    goal = float(getattr(profile, "tir_goal_pct", None) or DEFAULT_TIR_GOAL_PCT)
    carbs = float(getattr(profile, "daily_carb_target_g", None) or DEFAULT_CARB_TARGET_G)
    if high <= low:
        high = low + 40
    return {
        "tirLowMgDl": round(low, 1),
        "tirHighMgDl": round(high, 1),
        "tirGoalPct": round(goal, 1),
        "dailyCarbTargetG": round(carbs, 1),
    }


def get_profile(db: Session, user_id: str | None) -> BodyProfile | None:
    """``user_id``'s profile, or None (no account, or nothing saved yet)."""
    if not user_id:
        return None
    return db.query(BodyProfile).filter(BodyProfile.owner_user_id == user_id).first()


def profile_for_devices(db: Session, device_ids: list[str]) -> BodyProfile | None:
    """Profile of the account that owns ``device_ids`` (None when no single owner)."""
    if not device_ids:
        return None
    owners = {
        row[0]
        for row in db.query(Device.owner_user_id).filter(Device.id.in_(device_ids)).distinct().all()
        if row[0]
    }
    return get_profile(db, owners.pop()) if len(owners) == 1 else None


def user_glucose_targets(db: Session, user_id: str | None) -> dict[str, float]:
    return glucose_targets_from_profile(get_profile(db, user_id))


def ensure_body_defaults(db: Session, user_id: str) -> BodyProfile:
    """``user_id``'s profile, created with defaults on first use."""
    profile = get_profile(db, user_id)
    if not profile:
        profile = BodyProfile(id=str(uuid.uuid4()), owner_user_id=user_id, **DEFAULT_PROFILE)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def latest_weight(db: Session, user_id: str | None, on_or_before: str | None = None) -> WeightEntry | None:
    if not user_id:
        return None
    q = db.query(WeightEntry).filter(WeightEntry.owner_user_id == user_id)
    if on_or_before:
        q = q.filter(WeightEntry.date <= on_or_before)
    return q.order_by(WeightEntry.date.desc()).first()


def serialize_weight(row: WeightEntry) -> dict[str, Any]:
    return {
        "id": row.id,
        "date": row.date,
        "weightKg": row.weight_kg,
        "notes": row.notes,
        "createdAt": int(row.created_at.timestamp() * 1000) if row.created_at else None,
    }


def serialize_profile(profile: BodyProfile) -> dict[str, Any]:
    from app.services.diabetes_insights import device_care_payload

    locale = getattr(profile, "locale", None) or "en"
    if locale not in ("en", "fr"):
        locale = "en"
    targets = glucose_targets_from_profile(profile)
    care = device_care_payload(profile)
    return {
        "heightCm": profile.height_cm,
        "sex": profile.sex,
        "ageYears": profile.age_years,
        "activity": profile.activity,
        "deficitKcal": profile.deficit_kcal,
        "locale": locale,
        "tirLowMgDl": targets["tirLowMgDl"],
        "tirHighMgDl": targets["tirHighMgDl"],
        "tirGoalPct": targets["tirGoalPct"],
        "dailyCarbTargetG": targets["dailyCarbTargetG"],
        "updatedAt": int(profile.updated_at.timestamp() * 1000) if profile.updated_at else None,
        **care,
    }


def compute_targets_for_day(db: Session, date: str, user_id: str | None) -> dict[str, Any] | None:
    weight = latest_weight(db, user_id, on_or_before=date)
    if not weight:
        return None
    profile = get_profile(db, user_id) or BodyProfile(**DEFAULT_PROFILE)
    targets = calorie_targets(
        weight_kg=weight.weight_kg,
        height_cm=profile.height_cm,
        age_years=profile.age_years,
        sex=profile.sex,
        activity=profile.activity,
        deficit_kcal=profile.deficit_kcal,
    )
    targets["weightDate"] = weight.date
    targets["profile"] = serialize_profile(profile)
    return targets
