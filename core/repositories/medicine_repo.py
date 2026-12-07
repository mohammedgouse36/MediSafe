"""
MongoDB repository for the 'medicines' collection.
Encapsulates all CRUD, search, category/stock filtering, and sorting queries,
strictly scoped to the authenticated user's 'user_id'.
"""

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional

from bson import ObjectId
from bson.errors import InvalidId
from django.conf import settings
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.errors import PyMongoError

from core.db.mongo_client import get_medicines_collection
from core.exceptions import DatabaseConnectionError


def serialize_medicine(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Convert a MongoDB medicine document into a JSON-safe Python dictionary.
    """
    if doc is None:
        return None

    created_at = doc.get("created_at")
    updated_at = doc.get("updated_at")

    return {
        "id": str(doc["_id"]),
        "user_id": str(doc.get("user_id", "")),
        "name": doc.get("name", ""),
        "category": doc.get("category", "Other"),
        "quantity": doc.get("quantity", 0),
        "unit": doc.get("unit", "Units"),
        "daily_dose": doc.get("daily_dose", 0),
        "purchase_date": doc.get("purchase_date", ""),
        "expiry_date": doc.get("expiry_date", ""),
        "batch_number": doc.get("batch_number", ""),
        "description": doc.get("description", ""),
        "created_at": (
            created_at.isoformat()
            if isinstance(created_at, datetime)
            else str(created_at or "")
        ),
        "updated_at": (
            updated_at.isoformat()
            if isinstance(updated_at, datetime)
            else str(updated_at or "")
        ),
    }


def create_medicine(user_id: str, cleaned_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Insert a new medicine record owned by `user_id` into MongoDB.
    """
    medicines = get_medicines_collection()
    now_utc = datetime.now(timezone.utc)

    doc: Dict[str, Any] = {
        "user_id": str(user_id),
        "name": cleaned_data["name"],
        "category": cleaned_data["category"],
        "quantity": cleaned_data["quantity"],
        "unit": cleaned_data["unit"],
        "daily_dose": cleaned_data.get("daily_dose", 0),
        "purchase_date": cleaned_data.get("purchase_date", ""),
        "expiry_date": cleaned_data["expiry_date"],
        "batch_number": cleaned_data.get("batch_number", ""),
        "description": cleaned_data.get("description", ""),
        "created_at": now_utc,
        "updated_at": now_utc,
    }

    try:
        result = medicines.insert_one(doc)
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to save medicine record to database."
        ) from exc

    doc["_id"] = result.inserted_id
    serialized = serialize_medicine(doc)
    assert serialized is not None
    return serialized


def find_medicine_by_id(medicine_id: str) -> Optional[Dict[str, Any]]:
    """
    Retrieve a medicine document by its MongoDB ObjectId string.
    Returns None if `medicine_id` is malformed or no matching document exists.
    """
    try:
        object_id = ObjectId(medicine_id)
    except (InvalidId, TypeError):
        return None

    medicines = get_medicines_collection()
    try:
        doc = medicines.find_one({"_id": object_id})
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to retrieve medicine record from database."
        ) from exc

    return serialize_medicine(doc)


def list_medicines_by_user(
    user_id: str,
    search: str = "",
    category: str = "",
    stock_filter: str = "",
    sort_by: str = "expiry_date",
    sort_order: str = "asc",
) -> List[Dict[str, Any]]:
    """
    Query medicines belonging exclusively to `user_id` with optional search,
    category filtering, stock availability filtering, and sorting.
    """
    query: Dict[str, Any] = {"user_id": str(user_id)}

    if search and search.strip():
        escaped = re.escape(search.strip())
        query["name"] = {"$regex": escaped, "$options": "i"}

    if category and category.strip() and category.strip().lower() != "all":
        query["category"] = category.strip()

    normalized_stock = stock_filter.strip().lower() if stock_filter else ""
    if normalized_stock == "out_of_stock":
        query["quantity"] = {"$lte": 0}
    elif normalized_stock == "low_stock":
        query["quantity"] = {"$gt": 0, "$lte": settings.LOW_STOCK_THRESHOLD}
    elif normalized_stock == "in_stock":
        query["quantity"] = {"$gt": 0}

    direction = DESCENDING if sort_order.strip().lower() == "desc" else ASCENDING
    allowed_sort_fields = {
        "expiry_date": [("expiry_date", direction), ("name", ASCENDING)],
        "name": [("name", direction)],
        "quantity": [("quantity", direction), ("name", ASCENDING)],
        "created_at": [("created_at", direction)],
    }
    sort_spec = allowed_sort_fields.get(
        sort_by.strip().lower(),
        [("expiry_date", ASCENDING), ("name", ASCENDING)],
    )

    medicines = get_medicines_collection()
    try:
        cursor = medicines.find(query).sort(sort_spec)
        results: List[Dict[str, Any]] = []
        for doc in cursor:
            serialized = serialize_medicine(doc)
            if serialized is not None:
                results.append(serialized)
        return results
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to query medicine inventory from database."
        ) from exc


def update_medicine(
    medicine_id: str,
    user_id: str,
    cleaned_updates: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """
    Atomically update a medicine document matching both `_id` and `user_id`.
    Returns the updated medicine dictionary, or None if not found.
    """
    try:
        object_id = ObjectId(medicine_id)
    except (InvalidId, TypeError):
        return None

    update_fields = {
        **cleaned_updates,
        "updated_at": datetime.now(timezone.utc),
    }

    medicines = get_medicines_collection()
    try:
        updated_doc = medicines.find_one_and_update(
            {"_id": object_id, "user_id": str(user_id)},
            {"$set": update_fields},
            return_document=ReturnDocument.AFTER,
        )
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to update medicine record in database."
        ) from exc

    return serialize_medicine(updated_doc)


def delete_medicine(medicine_id: str, user_id: str) -> bool:
    """
    Delete a medicine document matching both `_id` and `user_id`.
    Returns True if a document was deleted, False otherwise.
    """
    try:
        object_id = ObjectId(medicine_id)
    except (InvalidId, TypeError):
        return False

    medicines = get_medicines_collection()
    try:
        result = medicines.delete_one({"_id": object_id, "user_id": str(user_id)})
        return result.deleted_count == 1
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to delete medicine record from database."
        ) from exc