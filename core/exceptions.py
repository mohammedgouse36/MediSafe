"""
Custom domain exceptions for MediSafe.
Provides structured error messages, HTTP status codes, and optional field-level
validation details so API views and page controllers handle errors consistently.
"""

from typing import Any, Dict, Optional


class MediSafeError(Exception):
    """Base exception for all MediSafe business logic and data access errors."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        errors: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors or {}

    def to_dict(self) -> Dict[str, Any]:
        """Serialize exception details for JSON API responses."""
        payload: Dict[str, Any] = {
            "success": False,
            "error": self.message,
        }
        if self.errors:
            payload["details"] = self.errors
        return payload


class ValidationError(MediSafeError):
    """Raised when user input fails schema, type, or date validation."""

    def __init__(
        self,
        message: str = "Invalid input data.",
        errors: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, status_code=400, errors=errors)


class AuthenticationError(MediSafeError):
    """Raised when login credentials are invalid or a session is missing."""

    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__(message=message, status_code=401)


class AuthorizationError(MediSafeError):
    """Raised when a user attempts to access or modify another user's resource."""

    def __init__(
        self, message: str = "You do not have permission to access this resource."
    ) -> None:
        super().__init__(message=message, status_code=403)


class NotFoundError(MediSafeError):
    """Raised when a requested medicine, log, or notification does not exist."""

    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(message=message, status_code=404)


class DuplicateResourceError(MediSafeError):
    """Raised when creating a duplicate email, username, or idempotency token."""

    def __init__(
        self,
        message: str = "A resource with these unique attributes already exists.",
        errors: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, status_code=409, errors=errors)


class InsufficientStockError(MediSafeError):
    """Raised when medicine consumption exceeds available inventory quantity."""

    def __init__(
        self, message: str = "Consumed quantity exceeds available stock."
    ) -> None:
        super().__init__(message=message, status_code=400)


class DatabaseConnectionError(MediSafeError):
    """Raised when MongoDB cannot be reached or times out."""

    def __init__(
        self, message: str = "Database service is currently unavailable."
    ) -> None:
        super().__init__(message=message, status_code=503)