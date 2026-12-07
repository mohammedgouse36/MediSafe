"""
Dynamic Expiry Tracking Engine for MediSafe.
Computes remaining shelf life, classifies expiry urgency against configurable
thresholds, determines inventory usability, and generates human-readable warnings.
Decoupled from Django views and MongoDB persistence for deterministic testing.
"""

from datetime import date, datetime, timezone as dt_timezone
from typing import Any, Dict, Optional, Union
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.utils import timezone

from core.exceptions import ValidationError

STATUS_EXPIRED = "Expired"
STATUS_CRITICAL = "Critical"
STATUS_EXPIRING_SOON = "Expiring Soon"
STATUS_SAFE = "Safe"

STATUS_TO_SLUG = {
    STATUS_EXPIRED: "expired",
    STATUS_CRITICAL: "critical",
    STATUS_EXPIRING_SOON: "expiring_soon",
    STATUS_SAFE: "safe",
}


def get_reference_today(tz_name: Optional[str] = None) -> date:
    """
    Return the current calendar date in the requested IANA timezone,
    or Django's configured active timezone when `tz_name` is omitted.
    """
    if tz_name:
        try:
            target_tz = ZoneInfo(tz_name)
        except ZoneInfoNotFoundError as exc:
            raise ValidationError(f"Unknown timezone identifier: {tz_name}") from exc
        return datetime.now(target_tz).date()

    return timezone.localdate()


def parse_expiry_date(expiry_value: Union[str, date, datetime]) -> date:
    """
    Normalize a date string ('YYYY-MM-DD'), datetime, or date object into a Python `date`.
    """
    if isinstance(expiry_value, datetime):
        if timezone.is_aware(expiry_value):
            return expiry_value.astimezone(dt_timezone.utc).date()
        return expiry_value.date()

    if isinstance(expiry_value, date):
        return expiry_value

    if isinstance(expiry_value, str) and expiry_value.strip():
        try:
            return datetime.strptime(expiry_value.strip()[:10], "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValidationError(
                f"Invalid expiry date format '{expiry_value}'. Expected YYYY-MM-DD."
            ) from exc

    raise ValidationError("Expiry date is required for shelf-life calculation.")


def _format_status_label(days_remaining: int) -> str:
    """Build a concise human-readable countdown label for UI badges and tables."""
    if days_remaining < -1:
        return f"Expired {abs(days_remaining)} days ago"
    if days_remaining == -1:
        return "Expired 1 day ago"
    if days_remaining == 0:
        return "Expires today"
    if days_remaining == 1:
        return "1 day remaining"
    return f"{days_remaining} days remaining"


def evaluate_expiry(
    expiry_date_value: Union[str, date, datetime],
    quantity: Union[int, float] = 1,
    reference_date: Optional[date] = None,
    critical_days: Optional[int] = None,
    soon_days: Optional[int] = None,
    tz_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Dynamically evaluate the expiry status and usability of a medicine item.

    Classifications (using configurable thresholds):
      - Expired:       days_remaining < 0
      - Critical:      0 <= days_remaining <= critical_days (default 7)
      - Expiring Soon: critical_days < days_remaining <= soon_days (default 30)
      - Safe:          days_remaining > soon_days
    """
    crit_threshold = (
        int(critical_days)
        if critical_days is not None
        else int(getattr(settings, "EXPIRY_CRITICAL_DAYS", 7))
    )
    soon_threshold = (
        int(soon_days)
        if soon_days is not None
        else int(getattr(settings, "EXPIRY_SOON_DAYS", 30))
    )
    low_stock_threshold = int(getattr(settings, "LOW_STOCK_THRESHOLD", 5))

    if crit_threshold < 0 or soon_threshold < crit_threshold:
        raise ValidationError(
            "Invalid expiry thresholds: ensure 0 <= EXPIRY_CRITICAL_DAYS <= EXPIRY_SOON_DAYS."
        )

    exp_date = parse_expiry_date(expiry_date_value)
    today = reference_date if reference_date is not None else get_reference_today(tz_name)
    days_remaining = (exp_date - today).days

    numeric_qty = float(quantity) if quantity is not None else 0.0
    is_low_stock = 0 < numeric_qty <= low_stock_threshold
    is_out_of_stock = numeric_qty <= 0

    if days_remaining < 0:
        status = STATUS_EXPIRED
        is_expired = True
        is_approaching_expiry = False
        warning_message: Optional[str] = (
            f"EXPIRED: Do not consume or dispense. Expired {abs(days_remaining)} "
            f"day{'s' if abs(days_remaining) != 1 else ''} ago."
        )
    elif days_remaining <= crit_threshold:
        status = STATUS_CRITICAL
        is_expired = False
        is_approaching_expiry = True
        when_text = "today" if days_remaining == 0 else f"in {days_remaining} day{'s' if days_remaining != 1 else ''}"
        warning_message = (
            f"CRITICAL EXPIRY: Expires {when_text}. Prioritize usage or safe disposal."
        )
    elif days_remaining <= soon_threshold:
        status = STATUS_EXPIRING_SOON
        is_expired = False
        is_approaching_expiry = True
        warning_message = (
            f"EXPIRING SOON: {days_remaining} days remaining before expiry."
        )
    else:
        status = STATUS_SAFE
        is_expired = False
        is_approaching_expiry = False
        warning_message = None

    # Expired or zero-stock medicines must never be treated as usable inventory
    is_usable = (not is_expired) and (numeric_qty > 0)

    return {
        "days_remaining": days_remaining,
        "expiry_status": status,
        "status_slug": STATUS_TO_SLUG[status],
        "is_expired": is_expired,
        "is_approaching_expiry": is_approaching_expiry,
        "is_usable": is_usable,
        "is_low_stock": is_low_stock,
        "is_out_of_stock": is_out_of_stock,
        "status_label": _format_status_label(days_remaining),
        "warning_message": warning_message,
        "thresholds": {
            "critical_days": crit_threshold,
            "soon_days": soon_threshold,
        },
    }


def enrich_medicine_with_expiry(
    medicine: Dict[str, Any],
    reference_date: Optional[date] = None,
    critical_days: Optional[int] = None,
    soon_days: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Return a copy of a serialized medicine dictionary enriched with live
    expiry calculations and stock usability flags.
    """
    expiry_info = evaluate_expiry(
        expiry_date_value=medicine.get("expiry_date", ""),
        quantity=medicine.get("quantity", 0),
        reference_date=reference_date,
        critical_days=critical_days,
        soon_days=soon_days,
    )
    return {
        **medicine,
        **expiry_info,
    }