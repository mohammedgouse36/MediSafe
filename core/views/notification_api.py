"""
JSON REST API endpoints for MediSafe Inventory Alerts & Notifications:
- GET  /api/notifications/                     (Sync & list user notifications)
- POST /api/notifications/read-all/            (Mark all notifications as read)
- POST /api/notifications/<notification_id>/read/ (Mark single notification as read)
"""

from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from core.decorators import api_login_required
from core.exceptions import MediSafeError
from core.repositories.notification_repo import count_unread_notifications
from core.services.notification_service import (
    acknowledge_all_notifications,
    acknowledge_notification,
    get_user_notifications,
)


@require_GET
@api_login_required
def notifications_list_endpoint(request: HttpRequest) -> JsonResponse:
    """
    GET /api/notifications/?unread_only=true|false
    Synchronizes active inventory alerts and returns user's notification list + unread count.
    """
    user = request.mongo_user  # type: ignore[attr-defined]
    user_id = user["id"]

    unread_param = request.GET.get("unread_only", "").strip().lower()
    unread_only = unread_param in ("1", "true", "yes")

    try:
        data = get_user_notifications(
            user_id=user_id,
            unread_only=unread_only,
            sync=True,
        )
        return JsonResponse(
            {
                "success": True,
                "unread_count": data["unread_count"],
                "count": len(data["notifications"]),
                "notifications": data["notifications"],
            },
            status=200,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)


@require_POST
@api_login_required
def notification_mark_read_endpoint(
    request: HttpRequest,
    notification_id: str,
) -> JsonResponse:
    """
    POST /api/notifications/<notification_id>/read/
    Marks a single notification owned by the authenticated user as read.
    """
    user = request.mongo_user  # type: ignore[attr-defined]
    user_id = user["id"]

    try:
        updated = acknowledge_notification(
            user_id=user_id,
            notification_id=notification_id,
        )
        unread_count = count_unread_notifications(user_id=user_id)
        return JsonResponse(
            {
                "success": True,
                "message": "Notification marked as read.",
                "notification": updated,
                "unread_count": unread_count,
            },
            status=200,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)


@require_POST
@api_login_required
def notifications_mark_all_read_endpoint(request: HttpRequest) -> JsonResponse:
    """
    POST /api/notifications/read-all/
    Marks all unread notifications for the authenticated user as read.
    """
    user = request.mongo_user  # type: ignore[attr-defined]
    user_id = user["id"]

    try:
        modified_count = acknowledge_all_notifications(user_id=user_id)
        return JsonResponse(
            {
                "success": True,
                "message": "All notifications marked as read.",
                "updated_count": modified_count,
                "unread_count": 0,
            },
            status=200,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)