"""
Health check endpoint for verifying Django server status and MongoDB connectivity.
"""

from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET

from core.db.mongo_client import get_db, ping_database
from core.exceptions import MediSafeError


@require_GET
def health_check(request: HttpRequest) -> JsonResponse:
    """
    GET /api/health/
    Verifies that Django is running, pings MongoDB, and lists initialized collections.
    """
    try:
        ping_result = ping_database()
        db = get_db()
        collections = sorted(db.list_collection_names())
        return JsonResponse(
            {
                "success": True,
                "service": "MediSafe Backend",
                "database": settings.MONGODB_DB_NAME,
                "mongodb_ping": ping_result,
                "collections": collections,
            },
            status=200,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)