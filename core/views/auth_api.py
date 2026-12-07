"""
JSON REST API endpoints for user authentication and session management:
- GET  /api/auth/csrf/
- POST /api/auth/register/
- POST /api/auth/login/
- POST /api/auth/logout/
- GET  /api/auth/me/
"""

from django.http import HttpRequest, JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.http import require_GET, require_POST

from core.decorators import api_login_required
from core.exceptions import MediSafeError
from core.services.auth_service import authenticate_user, register_user
from core.validators import parse_json_body


@require_GET
def get_csrf_token(request: HttpRequest) -> JsonResponse:
    """
    GET /api/auth/csrf/
    Issues and returns a CSRF token for API clients and frontend fetch requests.
    """
    token = get_token(request)
    return JsonResponse({"success": True, "csrfToken": token}, status=200)


@require_POST
def register_endpoint(request: HttpRequest) -> JsonResponse:
    """
    POST /api/auth/register/
    Creates a new user account in MongoDB and opens an authenticated session.
    """
    try:
        payload = parse_json_body(request)
        user = register_user(payload)

        # Rotate session key to prevent session fixation attacks
        request.session.cycle_key()
        request.session["user_id"] = user["id"]
        request.session["username"] = user["username"]

        return JsonResponse(
            {
                "success": True,
                "message": "Account created successfully.",
                "user": user,
            },
            status=201,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)


@require_POST
def login_endpoint(request: HttpRequest) -> JsonResponse:
    """
    POST /api/auth/login/
    Authenticates user credentials against MongoDB and initializes session state.
    """
    try:
        payload = parse_json_body(request)
        user = authenticate_user(payload)

        # Rotate session key on privilege escalation
        request.session.cycle_key()
        request.session["user_id"] = user["id"]
        request.session["username"] = user["username"]

        return JsonResponse(
            {
                "success": True,
                "message": "Signed in successfully.",
                "user": user,
            },
            status=200,
        )
    except MediSafeError as exc:
        return JsonResponse(exc.to_dict(), status=exc.status_code)


@require_POST
def logout_endpoint(request: HttpRequest) -> JsonResponse:
    """
    POST /api/auth/logout/
    Destroys the server-side Django session and clears authentication cookies.
    """
    request.session.flush()
    return JsonResponse(
        {
            "success": True,
            "message": "Signed out successfully.",
        },
        status=200,
    )


@require_GET
@api_login_required
def current_user_endpoint(request: HttpRequest) -> JsonResponse:
    """
    GET /api/auth/me/
    Returns the authenticated user's profile from MongoDB.
    """
    user = request.mongo_user  # type: ignore[attr-defined]
    return JsonResponse(
        {
            "success": True,
            "user": user,
        },
        status=200,
    )