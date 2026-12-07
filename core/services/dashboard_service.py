"""
Dashboard Analytics & Aggregation Service for MediSafe.
Computes user-specific inventory KPIs, expiry status distributions,
category breakdowns for Chart.js, recent medicine additions, recent
consumption activity, and live unread notification indicators.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Union

from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from core.db.mongo_client import get_consumption_logs_collection
from core.exceptions import DatabaseConnectionError
from core.services.expiry_engine import (
    STATUS_CRITICAL,
    STATUS_EXPIRED,
    STATUS_EXPIRING_SOON,
    STATUS_SAFE,
)
from core.services.medicine_service import get_user_medicines
from core.services.notification_service import get_user_notifications
from core.validators import ALLOWED_MEDICINE_CATEGORIES


def _format_numeric_total(value: float) -> Union[int, float]:
    """Return an integer when total has no fractional part, otherwise round to 2 decimals."""
    if float(value).is_integer():
        return int(value)
    return round(value, 2)


def _fetch_recent_consumption_logs(
    user_id: str,
    medicine_name_lookup: Dict[str, str],
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """
    Retrieve the most recent consumption log entries belonging to `user_id`
    from MongoDB's 'consumption_logs' collection.
    """
    logs_col = get_consumption_logs_collection()
    try:
        cursor = (
            logs_col.find({"user_id": str(user_id)})
            .sort([("consumed_at", DESCENDING)])
            .limit(limit)
        )
        recent_logs: List[Dict[str, Any]] = []
        for doc in cursor:
            consumed_at = doc.get("consumed_at")
            med_id = str(doc.get("medicine_id", ""))
            med_name = doc.get("medicine_name") or medicine_name_lookup.get(
                med_id, "Unknown Medicine"
            )
            recent_logs.append(
                {
                    "id": str(doc["_id"]),
                    "medicine_id": med_id,
                    "medicine_name": med_name,
                    "quantity_consumed": doc.get("quantity_consumed", 0),
                    "unit": doc.get("unit", "Units"),
                    "consumed_at": (
                        consumed_at.isoformat()
                        if isinstance(consumed_at, datetime)
                        else str(consumed_at or "")
                    ),
                }
            )
        return recent_logs
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to load recent consumption activity from database."
        ) from exc


def get_dashboard_summary(
    user_id: str,
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Aggregate all dashboard statistics, Chart.js datasets, urgent alerts,
    notification indicators, and recent activity feeds for the authenticated user.
    """
    medicines = get_user_medicines(
        user_id=user_id,
        filters={"sort_by": "expiry_date", "order": "asc"},
        reference_date=reference_date,
    )

    # Sync and fetch active notification indicator data
    notif_state = get_user_notifications(
        user_id=user_id,
        unread_only=True,
        sync=True,
        reference_date=reference_date,
    )

    total_medicines = len(medicines)
    active_medicines = 0
    expired_medicines = 0
    critical_medicines = 0
    expiring_soon_medicines = 0
    safe_medicines = 0
    low_stock_medicines = 0

    usable_inventory_total = 0.0
    expired_inventory_total = 0.0

    category_counts: Dict[str, int] = {cat: 0 for cat in ALLOWED_MEDICINE_CATEGORIES}
    category_quantities: Dict[str, float] = {
        cat: 0.0 for cat in ALLOWED_MEDICINE_CATEGORIES
    }

    medicine_name_lookup: Dict[str, str] = {}
    urgent_items: List[Dict[str, Any]] = []

    for med in medicines:
        medicine_name_lookup[med["id"]] = med["name"]

        qty = float(med.get("quantity", 0) or 0)
        status = med.get("expiry_status", STATUS_SAFE)
        category = med.get("category", "Other")
        if category not in category_counts:
            category = "Other"

        category_counts[category] += 1

        if status == STATUS_EXPIRED:
            expired_medicines += 1
            expired_inventory_total += qty
            urgent_items.append(med)
        elif status == STATUS_CRITICAL:
            critical_medicines += 1
            usable_inventory_total += qty
            category_quantities[category] += qty
            urgent_items.append(med)
        elif status == STATUS_EXPIRING_SOON:
            expiring_soon_medicines += 1
            usable_inventory_total += qty
            category_quantities[category] += qty
        else:
            safe_medicines += 1
            usable_inventory_total += qty
            category_quantities[category] += qty

        if med.get("is_usable"):
            active_medicines += 1

        if med.get("is_low_stock") and not med.get("is_expired"):
            low_stock_medicines += 1

    recent_additions = sorted(
        medicines,
        key=lambda item: item.get("created_at", ""),
        reverse=True,
    )[:5]

    recent_consumption = _fetch_recent_consumption_logs(
        user_id=user_id,
        medicine_name_lookup=medicine_name_lookup,
        limit=5,
    )

    expiry_chart = {
        "labels": [
            STATUS_SAFE,
            STATUS_EXPIRING_SOON,
            STATUS_CRITICAL,
            STATUS_EXPIRED,
        ],
        "counts": [
            safe_medicines,
            expiring_soon_medicines,
            critical_medicines,
            expired_medicines,
        ],
    }

    category_labels = list(ALLOWED_MEDICINE_CATEGORIES)
    category_chart = {
        "labels": category_labels,
        "counts": [category_counts[cat] for cat in category_labels],
        "quantities": [
            _format_numeric_total(category_quantities[cat]) for cat in category_labels
        ],
    }

    return {
        "kpis": {
            "total_medicines": total_medicines,
            "active_medicines": active_medicines,
            "expired_medicines": expired_medicines,
            "expiring_soon_medicines": expiring_soon_medicines,
            "critical_medicines": critical_medicines,
            "safe_medicines": safe_medicines,
            "low_stock_medicines": low_stock_medicines,
            "total_available_inventory": _format_numeric_total(usable_inventory_total),
            "expired_inventory_units": _format_numeric_total(expired_inventory_total),
            "unread_notifications_count": notif_state["unread_count"],
        },
        "charts": {
            "expiry_distribution": expiry_chart,
            "category_distribution": category_chart,
        },
        "unread_notifications": notif_state["notifications"][:5],
        "urgent_medicines": urgent_items[:6],
        "recent_additions": recent_additions,
        "recent_consumption": recent_consumption,
    }