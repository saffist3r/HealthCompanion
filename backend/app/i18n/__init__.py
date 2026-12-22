"""Locale helpers for the household (English default / archive language)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.i18n.report_strings import Locale, normalize_locale


def household_locale(db: Session, user_id: str | None) -> Locale:
    """The user's report language (English when they have no profile yet)."""
    from app.services.body_profile import get_profile

    profile = get_profile(db, user_id)
    return normalize_locale(getattr(profile, "locale", None) or "en")
