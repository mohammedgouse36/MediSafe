"""
MongoDB index definitions for MediSafe.
Creates unique and compound indexes across all four collections to enforce
data integrity, prevent duplicate records, and accelerate user-scoped queries.
"""

from pymongo import ASCENDING, DESCENDING

from core.db.mongo_client import (
    get_consumption_logs_collection,
    get_medicines_collection,
    get_notifications_collection,
    get_users_collection,
)


def ensure_indexes() -> None:
    """
    Idempotently create all required MongoDB indexes.
    Safe to call repeatedly on application startup; MongoDB skips indexes
    that already exist with identical specifications.
    """
    # 1. Users collection: enforce unique email and username
    users = get_users_collection()
    users.create_index([("email", ASCENDING)], unique=True, name="idx_users_email_unique")
    users.create_index(
        [("username", ASCENDING)], unique=True, name="idx_users_username_unique"
    )

    # 2. Medicines collection: fast user-scoped filtering and expiry sorting
    medicines = get_medicines_collection()
    medicines.create_index(
        [("user_id", ASCENDING), ("expiry_date", ASCENDING)],
        name="idx_medicines_user_expiry",
    )
    medicines.create_index(
        [("user_id", ASCENDING), ("category", ASCENDING)],
        name="idx_medicines_user_category",
    )
    medicines.create_index(
        [("user_id", ASCENDING), ("name", ASCENDING)],
        name="idx_medicines_user_name",
    )

    # 3. ConsumptionLogs collection: idempotency token uniqueness + history lookup
    consumption_logs = get_consumption_logs_collection()
    consumption_logs.create_index(
        [("user_id", ASCENDING), ("request_token", ASCENDING)],
        unique=True,
        sparse=True,
        name="idx_consumption_user_token_unique",
    )
    consumption_logs.create_index(
        [("user_id", ASCENDING), ("consumed_at", DESCENDING)],
        name="idx_consumption_user_date",
    )
    consumption_logs.create_index(
        [("user_id", ASCENDING), ("medicine_id", ASCENDING)],
        name="idx_consumption_user_medicine",
    )

    # 4. Notifications collection: prevent duplicate alert spam + fast unread queries
    notifications = get_notifications_collection()
    notifications.create_index(
        [("user_id", ASCENDING), ("dedupe_key", ASCENDING)],
        unique=True,
        name="idx_notifications_user_dedupe_unique",
    )
    notifications.create_index(
        [("user_id", ASCENDING), ("is_read", ASCENDING), ("created_at", DESCENDING)],
        name="idx_notifications_user_read_created",
    )