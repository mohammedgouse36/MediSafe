"""
MongoDB repository for the 'users' collection.
Handles user creation, lookup, and safe BSON-to-dictionary serialization.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.errors import DuplicateKeyError, PyMongoError

from core.db.mongo_client import get_users_collection
from core.exceptions import DatabaseConnectionError, DuplicateResourceError


def serialize_user(
    doc: Optional[Dict[str, Any]], include_password_hash: bool = False
) -> Optional[Dict[str, Any]]:
    """
    Convert a MongoDB user document into a JSON-safe Python dictionary.
    Excludes 'password_hash' by default so credentials never leak to views or APIs.
    """
    if doc is None:
        return None

    created_at = doc.get("created_at")
    created_at_iso = (
        created_at.isoformat() if isinstance(created_at, datetime) else str(created_at or "")
    )

    serialized: Dict[str, Any] = {
        "id": str(doc["_id"]),
        "username": doc.get("username", ""),
        "email": doc.get("email", ""),
        "full_name": doc.get("full_name", ""),
        "created_at": created_at_iso,
    }

    if include_password_hash:
        serialized["password_hash"] = doc.get("password_hash", "")

    return serialized


def create_user(
    username: str,
    email: str,
    password_hash: str,
    full_name: str = "",
) -> Dict[str, Any]:
    """
    Insert a new user document into MongoDB's 'users' collection.
    Translates MongoDB DuplicateKeyError into a structured DuplicateResourceError.
    """
    users = get_users_collection()
    now_utc = datetime.now(timezone.utc)

    user_doc: Dict[str, Any] = {
        "username": username,
        "email": email.lower(),
        "password_hash": password_hash,
        "full_name": full_name or username,
        "created_at": now_utc,
    }

    try:
        result = users.insert_one(user_doc)
    except DuplicateKeyError as exc:
        error_text = str(exc)
        if "email" in error_text:
            raise DuplicateResourceError(
                message="An account with this email already exists.",
                errors={"email": "This email address is already registered."},
            ) from exc
        if "username" in error_text:
            raise DuplicateResourceError(
                message="This username is already taken.",
                errors={"username": "Please choose a different username."},
            ) from exc
        raise DuplicateResourceError(
            message="A user with these details already exists."
        ) from exc
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to create user record in database."
        ) from exc

    user_doc["_id"] = result.inserted_id
    serialized = serialize_user(user_doc, include_password_hash=False)
    assert serialized is not None
    return serialized


def find_user_by_email(
    email: str, include_password_hash: bool = False
) -> Optional[Dict[str, Any]]:
    """Retrieve a user document by normalized email address."""
    users = get_users_collection()
    try:
        doc = users.find_one({"email": email.strip().lower()})
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to query user by email."
        ) from exc

    return serialize_user(doc, include_password_hash=include_password_hash)


def find_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    """Retrieve a user document by exact username."""
    users = get_users_collection()
    try:
        doc = users.find_one({"username": username.strip()})
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to query user by username."
        ) from exc

    return serialize_user(doc, include_password_hash=False)


def find_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    """
    Retrieve a user document by its MongoDB ObjectId string.
    Returns None if the ID format is invalid or the user does not exist.
    """
    try:
        object_id = ObjectId(user_id)
    except (InvalidId, TypeError):
        return None

    users = get_users_collection()
    try:
        doc = users.find_one({"_id": object_id})
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Failed to query user by ID."
        ) from exc

    return serialize_user(doc, include_password_hash=False)