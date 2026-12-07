"""
Authentication and authorization decorators for MediSafe HTML pages and JSON APIs.
Enforces session verification and user-level resource isolation.
"""

from functools import wraps
from typing import Any, Callable, Dict
from urllib.parse import urlencode

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect

from core.exceptions import AuthenticationError, AuthorizationError
from core.services.auth_service import get_current_user


def _resolve_session_user(request: HttpRequest) -> Dict[str, Any]:
    """
    Extract 'user_id' from Django's server-side session and load the user
    from MongoDB. Flushes stale sessions if the user record was deleted.
    """
    user_id = request.session.get("user_id")
    if not user_id or not isinstance(user_id, str):
        raise AuthenticationError("Authentication required.")

    try:
        return get_current_user(user_id)
    except AuthenticationError:
        request.session.flush()
        raise


def login_required_mongo(view_func: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
    """
    Decorator for private HTML page views.
    Attaches `request.mongo_user` when authenticated; otherwise redirects to /login/.
    """

    @wraps(view_func)
    def _wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        try:
            request.mongo_user = _resolve_session_user(request)  # type: ignore[attr-defined]
        except AuthenticationError:
            query_string = urlencode({"next": request.get_full_path()})
            return redirect(f"/login/?{query_string}")
        return view_func(request, *args, **kwargs)

    return _wrapped


def api_login_required(view_func: Callable[..., JsonResponse]) -> Callable[..., JsonResponse]:
    """
    Decorator for protected JSON REST API endpoints.
    Attaches `request.mongo_user` when authenticated; otherwise returns HTTP 401 JSON.
    """

    @wraps(view_func)
    def _wrapped(request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        try:
            request.mongo_user = _resolve_session_user(request)  # type: ignore[attr-defined]
        except AuthenticationError as exc:
            return JsonResponse(exc.to_dict(), status=401)
        return view_func(request, *args, **kwargs)

    return _wrapped


def assert_resource_owner(resource_doc: Dict[str, Any], current_user_id: str) -> None:
    """
    Verify that a domain document belongs to the authenticated user.
    Raises AuthorizationError (HTTP 403) if ownership does not match.
    """
    owner_id = str(resource_doc.get("user_id", ""))
    if not owner_id or owner_id != str(current_user_id):
        raise AuthorizationError(
            "You do not have permission to access or modify this record."
        )
    