"""
Database package exposing MongoDB connection utilities and index initializers.
"""

from core.db.mongo_client import (
    close_client,
    get_client,
    get_consumption_logs_collection,
    get_db,
    get_medicines_collection,
    get_notifications_collection,
    get_users_collection,
    ping_database,
)

__all__ = [
    "close_client",
    "get_client",
    "get_consumption_logs_collection",
    "get_db",
    "get_medicines_collection",
    "get_notifications_collection",
    "get_users_collection",
    "ping_database",
]