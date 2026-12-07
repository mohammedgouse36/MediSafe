"""
JSON REST API endpoints for MediSafe Medicine Consumption Tracking:
- GET  /api/consumption/           (List user's consumption history)
- POST /api/consumption/           (Record medicine consumption & update stock)
- GET  /api/consumption/low-stock/ (List non-expired medicines needing replenishment)
"""

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET, require_http_methods

from core.decorators import api_login_required
from core.exceptions import MediSafeError
from core.services.consumption_service import (
    get_consumption_history,
    get_low_stock_medicines,
    record_consumption,
)
from core.validators import parse_json_body


@require_http_methods(["GET", "POST"])
@api_login_required
def consumption_collection_endpoint(request: HttpRequest) -> JsonResponse:
    """
    GET  /api/consumption/?medicine_id=<optional> -> Retrieve consumption logs.
    POST /api/consumption/                        -> Record consumption & update stock.
    """
    user = request.mongo_user  # type: ignore[attr-defined]
    user_id = user["id"]

    try:
        if request.method == "GET":
            medicine_id = request.GET.get("medicine_id", "")
            logs = get_consumption_history(user_id=user_id, medicine_id=medicine_id)
            return JsonResponse(
                {
                    "success": True,
                    "count": len(logs),
                    "logs": logs,
                },
                status=200,
            )

        payload = parse_json_body(request)
        result = record_consumption(user_id=user_id, payload=payload)
        return JsonResponse(
            {
                "success": True,
                "message": "Consumption recorded and inventory updated.",
                "consumption_log": result["consumption_log"],
                "medicine": result["medicine"],
            },
            status=201,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)


@require_GET
@api_login_required
def low_stock_endpoint(request: HttpRequest) -> JsonResponse:
    """
    GET /api/consumption/low-stock/
    Returns non-expired medicines with low or depleted stock requiring replenishment.
    """
    user = request.mongo_user  # type: ignore[attr-defined]
    user_id = user["id"]

    try:
        items = get_low_stock_medicines(user_id=user_id)
        return JsonResponse(
            {
                "success": True,
                "count": len(items),
                "medicines": items,
            },
            status=200,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)