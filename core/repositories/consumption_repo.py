"""
MongoDB repository for the 'consumption_logs' collection and atomic stock updates.
Handles idempotency token checks, atomic inventory decrements via $inc,
compensating rollbacks on duplicate race conditions, and history queries.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Union

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError

from core.db.mongo_client import (
    get_consumption_logs_collection,
    get_medicines_collection,
)
from core.exceptions import DatabaseConnectionError, DuplicateResourceError
from core.repositories.medicine_repo import serialize_medicine


def serialize_consumption_log(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Convert a MongoDB consumption_logs document into a JSON-safe Python dictionary.
    """
    if doc is None:
        return None

    consumed_at = doc.get("consumed_at")
    return {
        "id": str(doc["_id"]),
        "user_id": str(doc.get("user_id", "")),
        "medicine_id": str(doc.get("medicine_id", "")),
        "medicine_name": doc.get("medicine_name", "Unknown Medicine"),
        "quantity_consumed": doc.get("quantity_consumed", 0),
        "unit": doc.get("unit", "Units"),
        "notes": doc.get("notes", ""),
        "request_token": doc.get("request_token", ""),
        "consumed_at": (
            consumed_at.isoformat()
            if isinstance(consumed_at, datetime)
            else str(consumed_at or "")
        ),
    }


def find_consumption_log_by_token(
    user_id: str,
    request_token: str,
) -> Optional[Dict[str, Any]]:
    """
    Look up an existing consumption log by (user_id, request_token) to detect
    duplicate or retried requests.
    """
    logs_col = get_consumption_logs_collection()
    try:
        doc = logs_col.find_one(
            {"user_id": str(user_id), "request_token": request_token}
        )
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to verify consumption request token."
        ) from exc

    return serialize_consumption_log(doc)


def decrement_medicine_stock_atomically(
    medicine_id: str,
    user_id: str,
    quantity_to_deduct: Union[int, float],
) -> Optional[Dict[str, Any]]:
    """
    Atomically deduct `quantity_to_deduct` from a medicine document ONLY IF:
      1. The document belongs to `user_id`, AND
      2. Its current `quantity` is >= `quantity_to_deduct`.

    Uses MongoDB's atomic `find_one_and_update` with `$inc` so concurrent requests
    can never result in negative inventory stock.
    Returns the updated medicine dictionary, or None if stock was insufficient.
    """
    try:
        object_id = ObjectId(medicine_id)
    except (InvalidId, TypeError):
        return None

    medicines = get_medicines_collection()
    now_utc = datetime.now(timezone.utc)

    try:
        updated_doc = medicines.find_one_and_update(
            {
                "_id": object_id,
                "user_id": str(user_id),
                "quantity": {"$gte": quantity_to_deduct},
            },
            {
                "$inc": {"quantity": -quantity_to_deduct},
                "$set": {"updated_at": now_utc},
            },
            return_document=ReturnDocument.AFTER,
        )
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to update medicine stock atomically."
        ) from exc

    if updated_doc is None:
        return None

    # Clean floating-point representation noise (e.g., 1.2000000000000002 -> 1.2)
    raw_qty = updated_doc.get("quantity", 0)
    if isinstance(raw_qty, float):
        clean_qty: Union[int, float] = (
            int(round(raw_qty))
            if round(raw_qty, 2).is_integer()
            else round(raw_qty, 2)
        )
        if clean_qty != raw_qty:
            medicines.update_one(
                {"_id": object_id},
                {"$set": {"quantity": clean_qty}},
            )
            updated_doc["quantity"] = clean_qty

    return serialize_medicine(updated_doc)


def restore_medicine_stock_atomically(
    medicine_id: str,
    user_id: str,
    quantity_to_restore: Union[int, float],
) -> None:
    """
    Compensating rollback helper: restores deducted stock if inserting the
    corresponding consumption log fails due to a duplicate request_token race condition.
    """
    try:
        object_id = ObjectId(medicine_id)
    except (InvalidId, TypeError):
        return

    medicines = get_medicines_collection()
    try:
        medicines.update_one(
            {"_id": object_id, "user_id": str(user_id)},
            {
                "$inc": {"quantity": quantity_to_restore},
                "$set": {"updated_at": datetime.now(timezone.utc)},
            },
        )
    except PyMongoError:
        pass


def create_consumption_log(
    user_id: str,
    medicine_id: str,
    medicine_name: str,
    quantity_consumed: Union[int, float],
    unit: str,
    request_token: str,
    notes: str = "",
) -> Dict[str, Any]:
    """
    Insert a new consumption log document into MongoDB's 'consumption_logs' collection.
    Raises DuplicateResourceError if (user_id, request_token) violates the unique index.
    """
    logs_col = get_consumption_logs_collection()
    now_utc = datetime.now(timezone.utc)

    log_doc: Dict[str, Any] = {
        "user_id": str(user_id),
        "medicine_id": str(medicine_id),
        "medicine_name": medicine_name,
        "quantity_consumed": quantity_consumed,
        "unit": unit,
        "notes": notes,
        "request_token": request_token,
        "consumed_at": now_utc,
    }

    try:
        result = logs_col.insert_one(log_doc)
    except DuplicateKeyError as exc:
        raise DuplicateResourceError(
            message="Duplicate consumption request detected. This consumption entry has already been recorded."
        ) from exc
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to persist consumption log to database."
        ) from exc

    log_doc["_id"] = result.inserted_id
    serialized = serialize_consumption_log(log_doc)
    assert serialized is not None
    return serialized


def list_consumption_logs_by_user(
    user_id: str,
    medicine_id: str = "",
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """
    Retrieve consumption history for `user_id` sorted newest-first,
    optionally filtered to a specific `medicine_id`.
    """
    query: Dict[str, Any] = {"user_id": str(user_id)}
    if medicine_id and medicine_id.strip():
        query["medicine_id"] = medicine_id.strip()

    logs_col = get_consumption_logs_collection()
    try:
        cursor = (
            logs_col.find(query)
            .sort([("consumed_at", DESCENDING)])
            .limit(max(1, min(limit, 500)))
        )
        results: List[Dict[str, Any]] = []
        for doc in cursor:
            serialized = serialize_consumption_log(doc)
            if serialized is not None:
                results.append(serialized)
        return results
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to load consumption history from database."
        ) from exc