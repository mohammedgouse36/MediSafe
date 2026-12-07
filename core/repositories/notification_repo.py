"""
MongoDB repository for the 'notifications' collection.
Handles deduplicated alert upserts, unread badge counts, notification history
retrieval, and read/unread status updates scoped strictly to 'user_id'.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.errors import PyMongoError

from core.db.mongo_client import get_notifications_collection
from core.exceptions import DatabaseConnectionError


def serialize_notification(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Convert a MongoDB notification document into a JSON-safe Python dictionary.
    """
    if doc is None:
        return None

    created_at = doc.get("created_at")
    read_at = doc.get("read_at")

    return {
        "id": str(doc["_id"]),
        "user_id": str(doc.get("user_id", "")),
        "medicine_id": str(doc.get("medicine_id", "")),
        "medicine_name": doc.get("medicine_name", ""),
        "type": doc.get("type", "info"),
        "severity": doc.get("severity", "info"),
        "title": doc.get("title", ""),
        "message": doc.get("message", ""),
        "is_read": bool(doc.get("is_read", False)),
        "created_at": (
            created_at.isoformat()
            if isinstance(created_at, datetime)
            else str(created_at or "")
        ),
        "read_at": (
            read_at.isoformat()
            if isinstance(read_at, datetime)
            else (str(read_at) if read_at else None)
        ),
    }


def upsert_notification(
    user_id: str,
    medicine_id: str,
    medicine_name: str,
    notif_type: str,
    severity: str,
    title: str,
    message: str,
    dedupe_key: str,
) -> None:
    """
    Idempotently create or refresh an alert matching (user_id, dedupe_key).
    - `$setOnInsert` preserves `is_read=False` and original `created_at` so
      already-acknowledged alerts are not reset to unread on subsequent refreshes.
    - `$set` keeps countdown wording (e.g., remaining days) up to date.
    """
    notifications = get_notifications_collection()
    now_utc = datetime.now(timezone.utc)

    try:
        notifications.update_one(
            {
                "user_id": str(user_id),
                "dedupe_key": dedupe_key,
            },
            {
                "$setOnInsert": {
                    "user_id": str(user_id),
                    "medicine_id": str(medicine_id),
                    "type": notif_type,
                    "dedupe_key": dedupe_key,
                    "is_read": False,
                    "created_at": now_utc,
                    "read_at": None,
                },
                "$set": {
                    "medicine_name": medicine_name,
                    "severity": severity,
                    "title": title,
                    "message": message,
                    "updated_at": now_utc,
                },
            },
            upsert=True,
        )
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to persist inventory notification in database."
        ) from exc


def cleanup_resolved_unread_notifications(
    user_id: str,
    active_dedupe_keys: Iterable[str],
) -> int:
    """
    Remove unread alerts whose underlying condition has been resolved
    (e.g., low-stock medicine was replenished or expired medicine was removed),
    while preserving acknowledged (`is_read=True`) notifications as audit history.
    """
    notifications = get_notifications_collection()
    keys_list = list(active_dedupe_keys)

    query: Dict[str, Any] = {
        "user_id": str(user_id),
        "is_read": False,
    }
    if keys_list:
        query["dedupe_key"] = {"$nin": keys_list}

    try:
        result = notifications.delete_many(query)
        return int(result.deleted_count)
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to clean up resolved notifications."
        ) from exc


def list_notifications_by_user(
    user_id: str,
    unread_only: bool = False,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """
    Retrieve notifications belonging to `user_id`, ordered with unread alerts first
    and newest timestamps at the top.
    """
    query: Dict[str, Any] = {"user_id": str(user_id)}
    if unread_only:
        query["is_read"] = False

    notifications = get_notifications_collection()
    try:
        cursor = (
            notifications.find(query)
            .sort([("is_read", ASCENDING), ("created_at", DESCENDING)])
            .limit(max(1, min(limit, 500)))
        )
        results: List[Dict[str, Any]] = []
        for doc in cursor:
            serialized = serialize_notification(doc)
            if serialized is not None:
                results.append(serialized)
        return results
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to load user notifications from database."
        ) from exc


def count_unread_notifications(user_id: str) -> int:
    """Return the count of unread notifications for `user_id`."""
    notifications = get_notifications_collection()
    try:
        return int(
            notifications.count_documents(
                {"user_id": str(user_id), "is_read": False}
            )
        )
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to count unread notifications."
        ) from exc


def find_notification_by_id(notification_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a single notification document by its MongoDB ObjectId string."""
    try:
        object_id = ObjectId(notification_id)
    except (InvalidId, TypeError):
        return None

    notifications = get_notifications_collection()
    try:
        doc = notifications.find_one({"_id": object_id})
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to look up notification record."
        ) from exc

    return serialize_notification(doc)


def mark_notification_as_read(
    notification_id: str,
    user_id: str,
) -> Optional[Dict[str, Any]]:
    """
    Mark a single notification belonging to `user_id` as read.
    """
    try:
        object_id = ObjectId(notification_id)
    except (InvalidId, TypeError):
        return None

    notifications = get_notifications_collection()
    now_utc = datetime.now(timezone.utc)

    try:
        updated = notifications.find_one_and_update(
            {"_id": object_id, "user_id": str(user_id)},
            {"$set": {"is_read": True, "read_at": now_utc}},
            return_document=ReturnDocument.AFTER,
        )
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to update notification read status."
        ) from exc

    return serialize_notification(updated)


def mark_all_notifications_as_read(user_id: str) -> int:
    """
    Mark all unread notifications belonging to `user_id` as read.
    Returns the number of documents updated.
    """
    notifications = get_notifications_collection()
    now_utc = datetime.now(timezone.utc)

    try:
        result = notifications.update_many(
            {"user_id": str(user_id), "is_read": False},
            {"$set": {"is_read": True, "read_at": now_utc}},
        )
        return int(result.modified_count)
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to mark all notifications as read."
        ) from exc