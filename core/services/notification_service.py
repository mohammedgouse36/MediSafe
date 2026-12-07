"""
Inventory Alerts & In-App Notification Engine for MediSafe.
Evaluates a user's medicines for expired, critical, expiring-soon, low-stock,
and out-of-stock conditions and maintains deduplicated in-app notifications.
"""

from datetime import date
from typing import Any, Dict, List, Optional, Set

from django.conf import settings

from core.decorators import assert_resource_owner
from core.exceptions import NotFoundError
from core.repositories.notification_repo import (
    cleanup_resolved_unread_notifications,
    count_unread_notifications,
    find_notification_by_id,
    list_notifications_by_user,
    mark_all_notifications_as_read,
    mark_notification_as_read,
    upsert_notification,
)
from core.services.expiry_engine import (
    STATUS_CRITICAL,
    STATUS_EXPIRED,
    STATUS_EXPIRING_SOON,
)
from core.services.medicine_service import get_user_medicines


def sync_user_notifications(
    user_id: str,
    reference_date: Optional[date] = None,
) -> int:
    """
    Evaluate all medicines belonging to `user_id` and synchronize active
    expiry and stock replenishment alerts in MongoDB.
    Returns the current unread notification count for `user_id`.
    """
    medicines = get_user_medicines(
        user_id=user_id,
        filters={"sort_by": "expiry_date", "order": "asc"},
        reference_date=reference_date,
    )
    low_stock_threshold = int(getattr(settings, "LOW_STOCK_THRESHOLD", 5))
    active_keys: Set[str] = set()

    for med in medicines:
        med_id = med["id"]
        name = med["name"]
        qty = med.get("quantity", 0)
        unit = med.get("unit", "Units")
        expiry_date = med.get("expiry_date", "")
        days_remaining = int(med.get("days_remaining", 0))
        expiry_status = med.get("expiry_status", "")

        # 1. Expiry & Approaching-Expiry Alerts
        if expiry_status == STATUS_EXPIRED:
            dedupe_key = f"{med_id}:expired"
            active_keys.add(dedupe_key)
            days_ago = abs(days_remaining)
            upsert_notification(
                user_id=user_id,
                medicine_id=med_id,
                medicine_name=name,
                notif_type="expired",
                severity="danger",
                title=f"Expired Medicine: {name}",
                message=(
                    f"{name} ({qty} {unit}) expired {days_ago} "
                    f"day{'s' if days_ago != 1 else ''} ago on {expiry_date}. "
                    f"Do not consume; remove and dispose safely."
                ),
                dedupe_key=dedupe_key,
            )
        elif expiry_status == STATUS_CRITICAL:
            dedupe_key = f"{med_id}:critical_expiry"
            active_keys.add(dedupe_key)
            when_str = (
                "today"
                if days_remaining == 0
                else f"in {days_remaining} day{'s' if days_remaining != 1 else ''}"
            )
            upsert_notification(
                user_id=user_id,
                medicine_id=med_id,
                medicine_name=name,
                notif_type="critical_expiry",
                severity="danger",
                title=f"Critical Expiry Alert: {name}",
                message=(
                    f"{name} ({qty} {unit}) expires {when_str} ({expiry_date}). "
                    f"Prioritize usage or arrange safe disposal."
                ),
                dedupe_key=dedupe_key,
            )
        elif expiry_status == STATUS_EXPIRING_SOON:
            dedupe_key = f"{med_id}:expiring_soon"
            active_keys.add(dedupe_key)
            upsert_notification(
                user_id=user_id,
                medicine_id=med_id,
                medicine_name=name,
                notif_type="expiring_soon",
                severity="warning",
                title=f"Approaching Expiry: {name}",
                message=(
                    f"{name} ({qty} {unit}) will expire in {days_remaining} days "
                    f"({expiry_date})."
                ),
                dedupe_key=dedupe_key,
            )

        # 2. Low-Stock & Replenishment Alerts (for non-expired medicines)
        if not med.get("is_expired"):
            if med.get("is_out_of_stock"):
                dedupe_key = f"{med_id}:out_of_stock"
                active_keys.add(dedupe_key)
                upsert_notification(
                    user_id=user_id,
                    medicine_id=med_id,
                    medicine_name=name,
                    notif_type="out_of_stock",
                    severity="danger",
                    title=f"Replenishment Needed (Out of Stock): {name}",
                    message=(
                        f"{name} has 0 {unit} left in inventory. "
                        f"Replenish stock if ongoing treatment is required."
                    ),
                    dedupe_key=dedupe_key,
                )
            elif med.get("is_low_stock"):
                dedupe_key = f"{med_id}:low_stock"
                active_keys.add(dedupe_key)
                upsert_notification(
                    user_id=user_id,
                    medicine_id=med_id,
                    medicine_name=name,
                    notif_type="low_stock",
                    severity="warning",
                    title=f"Low Stock Alert: {name}",
                    message=(
                        f"Only {qty} {unit} of {name} remaining "
                        f"(threshold: {low_stock_threshold} {unit}). Plan replenishment soon."
                    ),
                    dedupe_key=dedupe_key,
                )

    # Remove unread alerts for conditions that no longer exist
    cleanup_resolved_unread_notifications(
        user_id=user_id,
        active_dedupe_keys=active_keys,
    )

    return count_unread_notifications(user_id=user_id)


def get_user_notifications(
    user_id: str,
    unread_only: bool = False,
    sync: bool = True,
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Synchronize inventory alerts (when `sync=True`) and return the user's
    notifications list alongside the current unread indicator count.
    """
    if sync:
        unread_count = sync_user_notifications(
            user_id=user_id,
            reference_date=reference_date,
        )
    else:
        unread_count = count_unread_notifications(user_id=user_id)

    items: List[Dict[str, Any]] = list_notifications_by_user(
        user_id=user_id,
        unread_only=unread_only,
    )
    return {
        "notifications": items,
        "unread_count": unread_count,
    }


def acknowledge_notification(
    user_id: str,
    notification_id: str,
) -> Dict[str, Any]:
    """
    Verify ownership of a notification and mark it as read.
    """
    existing = find_notification_by_id(notification_id)
    if existing is None:
        raise NotFoundError("Notification not found.")

    assert_resource_owner(existing, user_id)

    updated = mark_notification_as_read(
        notification_id=notification_id,
        user_id=user_id,
    )
    if updated is None:
        raise NotFoundError("Notification could not be updated.")

    return updated


def acknowledge_all_notifications(user_id: str) -> int:
    """
    Mark all unread notifications belonging to `user_id` as read.
    """
    return mark_all_notifications_as_read(user_id=user_id)