"""
Business logic service for MediSafe Medicine Consumption Tracking.
Enforces ownership, expiry usability rules, unit compatibility, stock limits,
idempotency token deduplication, and low-stock identification.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from core.exceptions import (
    DuplicateResourceError,
    InsufficientStockError,
    ValidationError,
)
from core.repositories.consumption_repo import (
    create_consumption_log,
    decrement_medicine_stock_atomically,
    find_consumption_log_by_token,
    list_consumption_logs_by_user,
    restore_medicine_stock_atomically,
)
from core.services.expiry_engine import enrich_medicine_with_expiry
from core.services.medicine_service import get_medicine_detail, get_user_medicines
from core.validators import validate_consumption_input


def record_consumption(
    user_id: str,
    payload: Dict[str, Any],
    reference_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    Validate and record a medicine consumption event for `user_id`:
      1. Validate input payload and request_token.
      2. Verify medicine exists and belongs to `user_id` (404 / 403).
      3. Reject duplicate request_token submissions (409).
      4. Block consumption of expired medicines (400).
      5. Verify unit matches medicine unit and stock is sufficient (400).
      6. Atomically decrement inventory stock and insert consumption log.
    """
    cleaned = validate_consumption_input(payload)
    medicine_id = cleaned["medicine_id"]
    qty_consumed = cleaned["quantity_consumed"]
    request_token = cleaned["request_token"]
    notes = cleaned["notes"]

    # 1. Verify medicine existence, ownership, and live expiry status
    medicine = get_medicine_detail(
        user_id=user_id,
        medicine_id=medicine_id,
        reference_date=reference_date,
    )

    # 2. Check idempotency token before touching inventory
    existing_log = find_consumption_log_by_token(
        user_id=user_id,
        request_token=request_token,
    )
    if existing_log is not None:
        raise DuplicateResourceError(
            message="Duplicate consumption request detected. This consumption entry has already been recorded."
        )

    # 3. Prevent consuming expired medicine
    if medicine.get("is_expired"):
        raise ValidationError(
            message=f"Cannot record consumption: '{medicine['name']}' is expired and must not be used.",
            errors={"medicine_id": "Expired medicines cannot be consumed."},
        )

    # 4. Validate unit compatibility (defaults to medicine's configured unit if omitted)
    medicine_unit = medicine.get("unit", "Units")
    submitted_unit = cleaned["unit"] or medicine_unit
    if submitted_unit.lower() != medicine_unit.lower():
        raise ValidationError(
            message=f"Unit mismatch: '{medicine['name']}' is tracked in '{medicine_unit}', not '{submitted_unit}'.",
            errors={"unit": f"Select '{medicine_unit}' for this medicine."},
        )

    # 5. Pre-check available stock
    available_qty = float(medicine.get("quantity", 0) or 0)
    if available_qty <= 0 or qty_consumed > available_qty:
        raise InsufficientStockError(
            message=(
                f"Insufficient stock for '{medicine['name']}': "
                f"requested {qty_consumed} {medicine_unit}, available {medicine['quantity']} {medicine_unit}."
            )
        )

    # 6. Atomically deduct stock in MongoDB
    updated_medicine = decrement_medicine_stock_atomically(
        medicine_id=medicine_id,
        user_id=user_id,
        quantity_to_deduct=qty_consumed,
    )
    if updated_medicine is None:
        raise InsufficientStockError(
            message=f"Insufficient stock available to consume {qty_consumed} {medicine_unit}."
        )

    # 7. Persist consumption log (with compensating stock rollback if a concurrent duplicate wins)
    try:
        log_entry = create_consumption_log(
            user_id=user_id,
            medicine_id=medicine_id,
            medicine_name=medicine["name"],
            quantity_consumed=qty_consumed,
            unit=medicine_unit,
            request_token=request_token,
            notes=notes,
        )
    except DuplicateResourceError:
        restore_medicine_stock_atomically(
            medicine_id=medicine_id,
            user_id=user_id,
            quantity_to_restore=qty_consumed,
        )
        raise

    enriched_medicine = enrich_medicine_with_expiry(
        updated_medicine,
        reference_date=reference_date,
    )

    return {
        "consumption_log": log_entry,
        "medicine": enriched_medicine,
    }


def get_consumption_history(
    user_id: str,
    medicine_id: str = "",
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """
    Return chronological consumption history belonging exclusively to `user_id`.
    """
    return list_consumption_logs_by_user(
        user_id=user_id,
        medicine_id=medicine_id,
        limit=limit,
    )


def get_low_stock_medicines(
    user_id: str,
    reference_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """
    Return all non-expired medicines belonging to `user_id` that are
    either low in stock or completely depleted and require replenishment.
    """
    all_medicines = get_user_medicines(
        user_id=user_id,
        filters={"sort_by": "quantity", "order": "asc"},
        reference_date=reference_date,
    )
    return [
        med
        for med in all_medicines
        if not med.get("is_expired")
        and (med.get("is_low_stock") or med.get("is_out_of_stock"))
    ]