"""
JSON REST API endpoints for MediSafe Medicine Inventory Management:
- GET  /api/medicines/               (List, search, filter, sort user's medicines)
- POST /api/medicines/               (Add a new medicine)
- GET  /api/medicines/<medicine_id>/ (Retrieve medicine details)
- PUT/PATCH /api/medicines/<medicine_id>/ (Update medicine)
- DELETE /api/medicines/<medicine_id>/    (Delete medicine)
"""

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_http_methods

from core.decorators import api_login_required
from core.exceptions import MediSafeError
from core.services.medicine_service import (
    add_medicine,
    edit_medicine,
    get_medicine_detail,
    get_user_medicines,
    remove_medicine,
)
from core.validators import parse_json_body


@require_http_methods(["GET", "POST"])
@api_login_required
def medicines_collection_endpoint(request: HttpRequest) -> JsonResponse:
    """
    Handle collection-level medicine operations for the authenticated user.
    """
    user = request.mongo_user  # type: ignore[attr-defined]
    user_id = user["id"]

    try:
        if request.method == "GET":
            filters = {
                "q": request.GET.get("q", ""),
                "search": request.GET.get("search", ""),
                "category": request.GET.get("category", ""),
                "stock": request.GET.get("stock", ""),
                "status": request.GET.get("status", ""),
                "expiry_status": request.GET.get("expiry_status", ""),
                "sort_by": request.GET.get("sort_by", "expiry_date"),
                "order": request.GET.get("order", "asc"),
            }
            medicines = get_user_medicines(user_id=user_id, filters=filters)
            return JsonResponse(
                {
                    "success": True,
                    "count": len(medicines),
                    "medicines": medicines,
                },
                status=200,
            )

        # POST: Add a new medicine
        payload = parse_json_body(request)
        medicine = add_medicine(user_id=user_id, payload=payload)
        return JsonResponse(
            {
                "success": True,
                "message": "Medicine added successfully.",
                "medicine": medicine,
            },
            status=201,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)


@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
@api_login_required
def medicine_detail_endpoint(request: HttpRequest, medicine_id: str) -> JsonResponse:
    """
    Handle item-level medicine operations (view, edit, delete) with ownership checks.
    """
    user = request.mongo_user  # type: ignore[attr-defined]
    user_id = user["id"]

    try:
        if request.method == "GET":
            medicine = get_medicine_detail(user_id=user_id, medicine_id=medicine_id)
            return JsonResponse(
                {
                    "success": True,
                    "medicine": medicine,
                },
                status=200,
            )

        if request.method in ("PUT", "PATCH"):
            payload = parse_json_body(request)
            medicine = edit_medicine(
                user_id=user_id,
                medicine_id=medicine_id,
                payload=payload,
            )
            return JsonResponse(
                {
                    "success": True,
                    "message": "Medicine updated successfully.",
                    "medicine": medicine,
                },
                status=200,
            )

        # DELETE
        remove_medicine(user_id=user_id, medicine_id=medicine_id)
        return JsonResponse(
            {
                "success": True,
                "message": "Medicine deleted successfully.",
            },
            status=200,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)