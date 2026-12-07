"""
Business logic service for MediSafe Medicine Inventory Management.
Coordinates input validation, ownership checks, CRUD operations,
and dynamic expiry enrichment.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from core.decorators import assert_resource_owner
from core.exceptions import NotFoundError
from core.repositories.medicine_repo import (
    create_medicine,
    delete_medicine,
    find_medicine_by_id,
    list_medicines_by_user,
    update_medicine,
)
from core.services.expiry_engine import enrich_medicine_with_expiry
from core.validators import validate_medicine_input


def add_medicine(
    user_id: str,
    payload: Dict[str, Any],
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Validate medicine attributes, create a new inventory item for `user_id`,
    and return the record enriched with dynamic expiry metadata.
    """
    cleaned = validate_medicine_input(payload)
    created = create_medicine(user_id=user_id, cleaned_data=cleaned)
    return enrich_medicine_with_expiry(created, reference_date=reference_date)


def _matches_expiry_filter(medicine: Dict[str, Any], status_filter: str) -> bool:
    """Check whether an expiry-enriched medicine matches the requested status filter."""
    normalized = status_filter.strip().lower().replace("-", "_").replace(" ", "_")
    if not normalized or normalized == "all":
        return True
    if normalized == "approaching":
        return bool(medicine.get("is_approaching_expiry"))
    if normalized == "usable":
        return bool(medicine.get("is_usable"))
    return medicine.get("status_slug") == normalized


def get_user_medicines(
    user_id: str,
    filters: Optional[Dict[str, str]] = None,
    reference_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """
    Retrieve all medicines belonging to `user_id`, enrich each record with
    dynamic expiry calculations, and apply optional search, category, stock,
    expiry status, and sorting parameters.
    """
    params = filters or {}
    search = params.get("search") or params.get("q") or ""
    category = params.get("category", "")
    stock_filter = params.get("stock", "")
    status_filter = params.get("status") or params.get("expiry_status") or ""
    sort_by = params.get("sort_by", "expiry_date")
    sort_order = params.get("order", "asc")

    raw_medicines = list_medicines_by_user(
        user_id=user_id,
        search=search,
        category=category,
        stock_filter=stock_filter,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    enriched = [
        enrich_medicine_with_expiry(med, reference_date=reference_date)
        for med in raw_medicines
    ]

    if status_filter and status_filter.strip().lower() != "all":
        enriched = [
            med for med in enriched if _matches_expiry_filter(med, status_filter)
        ]

    return enriched


def get_medicine_detail(
    user_id: str,
    medicine_id: str,
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Retrieve a single medicine record, verify ownership, and attach live expiry data.
    Raises NotFoundError (404) if missing or AuthorizationError (403) if owned by another user.
    """
    medicine = find_medicine_by_id(medicine_id)
    if medicine is None:
        raise NotFoundError("Medicine record not found.")

    assert_resource_owner(medicine, user_id)
    return enrich_medicine_with_expiry(medicine, reference_date=reference_date)


def edit_medicine(
    user_id: str,
    medicine_id: str,
    payload: Dict[str, Any],
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Verify ownership of an existing medicine, validate updated attributes
    (supporting both full PUT and partial PATCH payloads), persist changes,
    and return the expiry-enriched updated record.
    """
    existing = get_medicine_detail(
        user_id=user_id,
        medicine_id=medicine_id,
        reference_date=reference_date,
    )

    merged_input: Dict[str, Any] = {
        "name": payload.get("name", existing["name"]),
        "category": payload.get("category", existing["category"]),
        "quantity": payload.get("quantity", existing["quantity"]),
        "unit": payload.get("unit", existing["unit"]),
        "daily_dose": payload.get("daily_dose", existing["daily_dose"]),
        "purchase_date": payload.get("purchase_date", existing["purchase_date"]),
        "expiry_date": payload.get("expiry_date", existing["expiry_date"]),
        "batch_number": payload.get("batch_number", existing["batch_number"]),
        "description": payload.get("description", existing["description"]),
    }

    cleaned = validate_medicine_input(merged_input)
    updated = update_medicine(
        medicine_id=medicine_id,
        user_id=user_id,
        cleaned_updates=cleaned,
    )
    if updated is None:
        raise NotFoundError("Medicine record could not be updated.")

    return enrich_medicine_with_expiry(updated, reference_date=reference_date)


def remove_medicine(user_id: str, medicine_id: str) -> None:
    """
    Verify ownership of a medicine record and delete it from MongoDB.
    """
    get_medicine_detail(user_id=user_id, medicine_id=medicine_id)
    deleted = delete_medicine(medicine_id=medicine_id, user_id=user_id)
    if not deleted:
        raise NotFoundError("Medicine record could not be deleted.")