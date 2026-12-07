"""
Singleton MongoDB connection manager using PyMongo.
Provides thread-safe access to the MediSafe database and its four core collections:
users, medicines, consumption_logs, and notifications.
"""

import threading
from typing import Any, Dict, Optional

from django.conf import settings
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import PyMongoError

from core.exceptions import DatabaseConnectionError

_client_lock = threading.Lock()
_mongo_client: Optional[MongoClient] = None


def get_client() -> MongoClient:
    """
    Return the process-wide singleton MongoClient instance.
    Creates the client lazily on first call using settings.MONGODB_URI.
    """
    global _mongo_client
    if _mongo_client is None:
        with _client_lock:
            if _mongo_client is None:
                try:
                    _mongo_client = MongoClient(
                        settings.MONGODB_URI,
                        serverSelectionTimeoutMS=5000,
                        connectTimeoutMS=5000,
                        tz_aware=True,
                    )
                except PyMongoError as exc:
                    raise DatabaseConnectionError(
                        f"Failed to initialize MongoDB client: {exc}"
                    ) from exc
    return _mongo_client


def get_db() -> Database:
    """Return the configured MediSafe MongoDB database handle."""
    client = get_client()
    return client[settings.MONGODB_DB_NAME]


def get_users_collection() -> Collection:
    """Return the 'users' collection."""
    return get_db()["users"]


def get_medicines_collection() -> Collection:
    """Return the 'medicines' collection."""
    return get_db()["medicines"]


def get_consumption_logs_collection() -> Collection:
    """Return the 'consumption_logs' collection."""
    return get_db()["consumption_logs"]


def get_notifications_collection() -> Collection:
    """Return the 'notifications' collection."""
    return get_db()["notifications"]


def ping_database() -> Dict[str, Any]:
    """
    Verify live connectivity to MongoDB using the admin 'ping' command.
    Raises DatabaseConnectionError if the server is unreachable.
    """
    try:
        client = get_client()
        return client.admin.command("ping")
    except PyMongoError as exc:
        raise DatabaseConnectionError(
            "Unable to connect to MongoDB. Verify that MongoDB is running and MONGODB_URI is valid."
        ) from exc


def close_client() -> None:
    """Close and reset the singleton MongoClient (primarily used during test teardown)."""
    global _mongo_client
    with _client_lock:
        if _mongo_client is not None:
            _mongo_client.close()
            _mongo_client = None