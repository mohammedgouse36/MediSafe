"""
JSON REST API endpoint for the MediSafe Dashboard:
- GET /api/dashboard/summary/
"""

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET

from core.decorators import api_login_required
from core.exceptions import MediSafeError
from core.services.dashboard_service import get_dashboard_summary


@require_GET
@api_login_required
def dashboard_summary_endpoint(request: HttpRequest) -> JsonResponse:
    """
    GET /api/dashboard/summary/
    Returns user-specific KPI statistics, Chart.js datasets, urgent expiry items,
    recent medicine additions, and recent consumption activity.
    """
    user = request.mongo_user  # type: ignore[attr-defined]
    user_id = user["id"]

    try:
        summary = get_dashboard_summary(user_id=user_id)
        return JsonResponse(
            {
                "success": True,
                "dashboard": summary,
            },
            status=200,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)