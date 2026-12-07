"""
Authentication and user account service for MediSafe.
Handles secure password hashing, credential verification, and profile retrieval.
"""

from typing import Any, Dict

from django.contrib.auth.hashers import check_password, make_password

from core.exceptions import AuthenticationError, DuplicateResourceError
from core.repositories.user_repo import (
    create_user,
    find_user_by_email,
    find_user_by_id,
    find_user_by_username,
)
from core.validators import validate_login_input, validate_registration_input

# Pre-computed dummy hash used when an email is not found during login,
# preventing timing-based user enumeration attacks.
_DUMMY_PASSWORD_HASH = make_password("DummyTimingProtectionPassword123!")


def register_user(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate registration data, hash the password using PBKDF2-SHA256,
    and persist the new user in MongoDB.
    """
    cleaned = validate_registration_input(data)

    # Proactive uniqueness checks for clearer field-level feedback
    if find_user_by_email(cleaned["email"]) is not None:
        raise DuplicateResourceError(
            message="An account with this email already exists.",
            errors={"email": "This email address is already registered."},
        )

    if find_user_by_username(cleaned["username"]) is not None:
        raise DuplicateResourceError(
            message="This username is already taken.",
            errors={"username": "Please choose a different username."},
        )

    hashed_password = make_password(cleaned["password"])

    return create_user(
        username=cleaned["username"],
        email=cleaned["email"],
        password_hash=hashed_password,
        full_name=cleaned["full_name"],
    )


def authenticate_user(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Verify user credentials against MongoDB.
    Returns sanitized user dictionary on success; raises AuthenticationError on failure.
    """
    cleaned = validate_login_input(data)
    user = find_user_by_email(cleaned["email"], include_password_hash=True)

    if user is None:
        # Execute check_password against a dummy hash so response time matches real lookups
        check_password(cleaned["password"], _DUMMY_PASSWORD_HASH)
        raise AuthenticationError("Invalid email or password.")

    stored_hash = user.pop("password_hash", "")
    if not stored_hash or not check_password(cleaned["password"], stored_hash):
        raise AuthenticationError("Invalid email or password.")

    return user


def get_current_user(user_id: str) -> Dict[str, Any]:
    """
    Fetch the active user profile corresponding to a session's user_id.
    Raises AuthenticationError if the user record no longer exists.
    """
    if not user_id:
        raise AuthenticationError("Authentication required.")

    user = find_user_by_id(user_id)
    if user is None:
        raise AuthenticationError("User session is invalid or expired.")

    return user