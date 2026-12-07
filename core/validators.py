"""
Input validation and JSON request parsing utilities for MediSafe.
Centralizes payload validation across authentication, medicine inventory,
and consumption tracking modules.
"""

from datetime import date, datetime
import json
import re
from typing import Any, Dict, Optional, Union
import uuid

from django.http import HttpRequest

from core.exceptions import ValidationError

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
USERNAME_REGEX = re.compile(r"^[A-Za-z0-9_]{3,30}$")
REQUEST_TOKEN_REGEX = re.compile(r"^[A-Za-z0-9_-]{8,128}$")

ALLOWED_MEDICINE_CATEGORIES = (
    "Tablet",
    "Syrup",
    "Capsule",
    "Injection",
    "Other",
)

CANONICAL_UNITS = {
    "tablets": "Tablets",
    "tablet": "Tablets",
    "capsules": "Capsules",
    "capsule": "Capsules",
    "ml": "ml",
    "mg": "mg",
    "drops": "Drops",
    "units": "Units",
    "unit": "Units",
    "bottles": "Bottles",
    "bottle": "Bottles",
    "strips": "Strips",
    "strip": "Strips",
    "tubes": "Tubes",
    "tube": "Tubes",
    "other": "Other",
}


def parse_json_body(request: HttpRequest) -> Dict[str, Any]:
    """
    Safely decode and parse a JSON HTTP request body into a dictionary.
    Raises ValidationError if the body is empty, malformed, or not a JSON object.
    """
    if not request.body:
        raise ValidationError("Request body cannot be empty.")

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError("Invalid JSON payload format.") from exc

    if not isinstance(payload, dict):
        raise ValidationError("JSON payload must be an object.")

    return payload


def validate_registration_input(data: Dict[str, Any]) -> Dict[str, str]:
    """
    Validate and normalize user registration fields.
    Returns cleaned dictionary with 'username', 'email', 'password', and 'full_name'.
    """
    errors: Dict[str, str] = {}

    raw_username = data.get("username")
    username = raw_username.strip() if isinstance(raw_username, str) else ""
    if not username:
        errors["username"] = "Username is required."
    elif not USERNAME_REGEX.match(username):
        errors["username"] = (
            "Username must be 3 to 30 characters and contain only letters, numbers, or underscores."
        )

    raw_email = data.get("email")
    email = raw_email.strip().lower() if isinstance(raw_email, str) else ""
    if not email:
        errors["email"] = "Email address is required."
    elif not EMAIL_REGEX.match(email):
        errors["email"] = "Enter a valid email address."

    raw_password = data.get("password")
    password = raw_password if isinstance(raw_password, str) else ""
    if not password:
        errors["password"] = "Password is required."
    elif len(password) < 8:
        errors["password"] = "Password must be at least 8 characters long."
    elif not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        errors["password"] = (
            "Password must include at least one letter and one number."
        )

    raw_full_name = data.get("full_name", "")
    full_name = raw_full_name.strip() if isinstance(raw_full_name, str) else ""
    if len(full_name) > 100:
        errors["full_name"] = "Full name cannot exceed 100 characters."

    if errors:
        raise ValidationError(
            message="Please correct the highlighted registration fields.",
            errors=errors,
        )

    return {
        "username": username,
        "email": email,
        "password": password,
        "full_name": full_name or username,
    }


def validate_login_input(data: Dict[str, Any]) -> Dict[str, str]:
    """
    Validate and normalize user login credentials.
    Returns cleaned dictionary with 'email' and 'password'.
    """
    errors: Dict[str, str] = {}

    raw_email = data.get("email")
    email = raw_email.strip().lower() if isinstance(raw_email, str) else ""
    if not email:
        errors["email"] = "Email address is required."

    raw_password = data.get("password")
    password = raw_password if isinstance(raw_password, str) else ""
    if not password:
        errors["password"] = "Password is required."

    if errors:
        raise ValidationError(
            message="Email and password are required to sign in.",
            errors=errors,
        )

    return {
        "email": email,
        "password": password,
    }


def _parse_non_negative_number(
    raw_value: Any,
    field_name: str,
    label: str,
    errors: Dict[str, str],
    allow_zero: bool = True,
) -> Optional[Union[int, float]]:
    """Parse an integer or float value and verify non-negative bounds."""
    if isinstance(raw_value, bool) or raw_value is None or raw_value == "":
        errors[field_name] = f"{label} is required."
        return None

    try:
        numeric = float(raw_value)
    except (TypeError, ValueError):
        errors[field_name] = f"{label} must be a valid number."
        return None

    if numeric != numeric or numeric in (float("inf"), float("-inf")):
        errors[field_name] = f"{label} must be a finite number."
        return None

    if allow_zero and numeric < 0:
        errors[field_name] = f"{label} cannot be negative."
        return None
    if not allow_zero and numeric <= 0:
        errors[field_name] = f"{label} must be greater than zero."
        return None

    if numeric.is_integer():
        return int(numeric)
    return round(numeric, 2)


def _parse_iso_date(
    raw_value: Any,
    field_name: str,
    label: str,
    errors: Dict[str, str],
    required: bool = True,
) -> Optional[date]:
    """Parse an ISO YYYY-MM-DD date string into a Python date object."""
    if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
        if required:
            errors[field_name] = f"{label} is required."
        return None

    if not isinstance(raw_value, str):
        errors[field_name] = f"{label} must be formatted as YYYY-MM-DD."
        return None

    try:
        return datetime.strptime(raw_value.strip(), "%Y-%m-%d").date()
    except ValueError:
        errors[field_name] = f"{label} must be a valid date in YYYY-MM-DD format."
        return None


def validate_medicine_input(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate and normalize medicine inventory fields for creation or update.
    """
    errors: Dict[str, str] = {}

    raw_name = data.get("name")
    name = raw_name.strip() if isinstance(raw_name, str) else ""
    if not name:
        errors["name"] = "Medicine name is required."
    elif len(name) > 120:
        errors["name"] = "Medicine name cannot exceed 120 characters."

    raw_category = data.get("category")
    category_input = raw_category.strip().lower() if isinstance(raw_category, str) else ""
    category_map = {cat.lower(): cat for cat in ALLOWED_MEDICINE_CATEGORIES}
    category = category_map.get(category_input, "")
    if not category:
        errors["category"] = (
            f"Category must be one of: {', '.join(ALLOWED_MEDICINE_CATEGORIES)}."
        )

    quantity = _parse_non_negative_number(
        data.get("quantity"),
        field_name="quantity",
        label="Quantity",
        errors=errors,
        allow_zero=True,
    )

    raw_unit = data.get("unit")
    unit_str = raw_unit.strip() if isinstance(raw_unit, str) else ""
    if not unit_str:
        errors["unit"] = "Measurement unit is required (e.g., Tablets, Capsules, ml)."
        unit = ""
    elif len(unit_str) > 25:
        errors["unit"] = "Unit cannot exceed 25 characters."
        unit = ""
    else:
        unit = CANONICAL_UNITS.get(unit_str.lower(), unit_str)

    raw_daily_dose = data.get("daily_dose")
    if raw_daily_dose is None or raw_daily_dose == "":
        daily_dose: Union[int, float] = 0
    else:
        parsed_dose = _parse_non_negative_number(
            raw_daily_dose,
            field_name="daily_dose",
            label="Daily dose",
            errors=errors,
            allow_zero=True,
        )
        daily_dose = parsed_dose if parsed_dose is not None else 0

    purchase_date_obj = _parse_iso_date(
        data.get("purchase_date"),
        field_name="purchase_date",
        label="Purchase date",
        errors=errors,
        required=False,
    )
    expiry_date_obj = _parse_iso_date(
        data.get("expiry_date"),
        field_name="expiry_date",
        label="Expiry date",
        errors=errors,
        required=True,
    )

    if (
        purchase_date_obj is not None
        and expiry_date_obj is not None
        and expiry_date_obj < purchase_date_obj
    ):
        errors["expiry_date"] = "Expiry date cannot be earlier than the purchase date."

    raw_batch = data.get("batch_number", "")
    if raw_batch is None:
        batch_number = ""
    elif isinstance(raw_batch, str):
        batch_number = raw_batch.strip()
        if len(batch_number) > 60:
            errors["batch_number"] = "Batch number cannot exceed 60 characters."
    else:
        errors["batch_number"] = "Batch number must be text."
        batch_number = ""

    raw_desc = data.get("description", "")
    if raw_desc is None:
        description = ""
    elif isinstance(raw_desc, str):
        description = raw_desc.strip()
        if len(description) > 500:
            errors["description"] = "Description cannot exceed 500 characters."
    else:
        errors["description"] = "Description must be text."
        description = ""

    if errors:
        raise ValidationError(
            message="Please correct the highlighted medicine fields.",
            errors=errors,
        )

    return {
        "name": name,
        "category": category,
        "quantity": quantity,
        "unit": unit,
        "daily_dose": daily_dose,
        "purchase_date": purchase_date_obj.isoformat() if purchase_date_obj else "",
        "expiry_date": expiry_date_obj.isoformat() if expiry_date_obj else "",
        "batch_number": batch_number,
        "description": description,
    }


def validate_consumption_input(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate and normalize a medicine consumption submission.
    Requires a valid medicine_id and strictly positive quantity_consumed (> 0).
    Generates a fallback UUID request_token when omitted by non-browser API clients.
    """
    errors: Dict[str, str] = {}

    raw_med_id = data.get("medicine_id")
    medicine_id = raw_med_id.strip() if isinstance(raw_med_id, str) else ""
    if not medicine_id:
        errors["medicine_id"] = "Medicine selection is required."

    quantity_consumed = _parse_non_negative_number(
        data.get("quantity_consumed"),
        field_name="quantity_consumed",
        label="Quantity consumed",
        errors=errors,
        allow_zero=False,
    )

    raw_unit = data.get("unit", "")
    if raw_unit is None:
        unit = ""
    elif isinstance(raw_unit, str):
        unit_str = raw_unit.strip()
        unit = CANONICAL_UNITS.get(unit_str.lower(), unit_str) if unit_str else ""
    else:
        errors["unit"] = "Unit must be a valid text label."
        unit = ""

    raw_token = data.get("request_token")
    if raw_token is None or (isinstance(raw_token, str) and not raw_token.strip()):
        request_token = str(uuid.uuid4())
    elif isinstance(raw_token, str) and REQUEST_TOKEN_REGEX.match(raw_token.strip()):
        request_token = raw_token.strip()
    else:
        errors["request_token"] = (
            "Request token must be 8–128 alphanumeric, hyphen, or underscore characters."
        )
        request_token = ""

    raw_notes = data.get("notes", "")
    if raw_notes is None:
        notes = ""
    elif isinstance(raw_notes, str):
        notes = raw_notes.strip()
        if len(notes) > 300:
            errors["notes"] = "Notes cannot exceed 300 characters."
    else:
        errors["notes"] = "Notes must be text."
        notes = ""

    if errors:
        raise ValidationError(
            message="Please correct the highlighted consumption fields.",
            errors=errors,
        )

    return {
        "medicine_id": medicine_id,
        "quantity_consumed": quantity_consumed,
        "unit": unit,
        "request_token": request_token,
        "notes": notes,
    }