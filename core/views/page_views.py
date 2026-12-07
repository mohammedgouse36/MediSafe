"""
HTML Page Views for MediSafe – Smart Medicine Inventory and Expiry Management System.
Renders all 13 required application pages, enforcing session authentication on
private routes and passing user context, thresholds, and initial metadata to templates.
"""

from typing import Any, Dict

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from core.decorators import login_required_mongo
from core.exceptions import AuthorizationError, NotFoundError
from core.services.auth_service import get_current_user
from core.services.medicine_service import get_medicine_detail
from core.validators import ALLOWED_MEDICINE_CATEGORIES

COMMON_UNITS = [
    "Tablets",
    "Capsules",
    "ml",
    "mg",
    "Drops",
    "Units",
    "Bottles",
    "Strips",
    "Tubes",
    "Other",
]


def _get_thresholds() -> Dict[str, int]:
    """Return configured expiry and low-stock thresholds from Django settings."""
    return {
        "critical_days": int(getattr(settings, "EXPIRY_CRITICAL_DAYS", 7)),
        "soon_days": int(getattr(settings, "EXPIRY_SOON_DAYS", 30)),
        "low_stock": int(getattr(settings, "LOW_STOCK_THRESHOLD", 5)),
    }


def _base_context(request: HttpRequest, active_page: str) -> Dict[str, Any]:
    """Build shared template context for authenticated pages."""
    user = getattr(request, "mongo_user", None)
    return {
        "current_user": user,
        "active_page": active_page,
        "thresholds": _get_thresholds(),
        "categories": ALLOWED_MEDICINE_CATEGORIES,
        "units": COMMON_UNITS,
    }


# ------------------------------------------------------------------------------
# Public Pages (1. Landing, 2. Register, 3. Login)
# ------------------------------------------------------------------------------


@require_GET
def landing_page(request: HttpRequest) -> HttpResponse:
    """
    1. Public Landing Page (GET /)
    Displays MediSafe capabilities, expiry tracking overview, and UN SDG alignment.
    """
    current_user = None
    user_id = request.session.get("user_id")
    if isinstance(user_id, str) and user_id:
        try:
            current_user = get_current_user(user_id)
        except Exception:
            request.session.flush()

    return render(
        request,
        "landing.html",
        {
            "current_user": current_user,
            "active_page": "landing",
            "thresholds": _get_thresholds(),
        },
    )


@require_GET
def register_page(request: HttpRequest) -> HttpResponse:
    """
    2. Registration Page (GET /register/)
    Redirects already-authenticated users to /dashboard/.
    """
    if request.session.get("user_id"):
        return redirect("/dashboard/")
    return render(
        request,
        "auth/register.html",
        {"current_user": None, "active_page": "register"},
    )


@require_GET
def login_page(request: HttpRequest) -> HttpResponse:
    """
    3. Login Page (GET /login/)
    Redirects already-authenticated users to /dashboard/.
    """
    if request.session.get("user_id"):
        return redirect("/dashboard/")
    next_url = request.GET.get("next", "/dashboard/")
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = "/dashboard/"
    return render(
        request,
        "auth/login.html",
        {
            "current_user": None,
            "active_page": "login",
            "next_url": next_url,
        },
    )


# ------------------------------------------------------------------------------
# Authenticated Pages (4 through 13)
# ------------------------------------------------------------------------------


@require_GET
@login_required_mongo
def dashboard_page(request: HttpRequest) -> HttpResponse:
    """4. Dashboard Page (GET /dashboard/)"""
    context = _base_context(request, active_page="dashboard")
    return render(request, "dashboard/index.html", context)


@require_GET
@login_required_mongo
def inventory_page(request: HttpRequest) -> HttpResponse:
    """5. Medicine Inventory Page (GET /medicines/)"""
    context = _base_context(request, active_page="inventory")
    context["initial_status"] = request.GET.get("status", "")
    context["initial_stock"] = request.GET.get("stock", "")
    context["initial_category"] = request.GET.get("category", "")
    return render(request, "medicines/inventory.html", context)


@require_GET
@login_required_mongo
def add_medicine_page(request: HttpRequest) -> HttpResponse:
    """6. Add Medicine Page (GET /medicines/add/)"""
    context = _base_context(request, active_page="add_medicine")
    return render(request, "medicines/add.html", context)


@require_GET
@login_required_mongo
def edit_medicine_page(request: HttpRequest, medicine_id: str) -> HttpResponse:
    """7. Edit Medicine Page (GET /medicines/<medicine_id>/edit/)"""
    context = _base_context(request, active_page="inventory")
    user_id = request.mongo_user["id"]  # type: ignore[attr-defined]
    try:
        context["medicine"] = get_medicine_detail(
            user_id=user_id, medicine_id=medicine_id
        )
        context["error_message"] = ""
    except (NotFoundError, AuthorizationError) as exc:
        context["medicine"] = None
        context["error_message"] = exc.message

    return render(request, "medicines/edit.html", context)


@require_GET
@login_required_mongo
def medicine_detail_page(request: HttpRequest, medicine_id: str) -> HttpResponse:
    """8. Medicine Details Page (GET /medicines/<medicine_id>/)"""
    context = _base_context(request, active_page="inventory")
    user_id = request.mongo_user["id"]  # type: ignore[attr-defined]
    try:
        context["medicine"] = get_medicine_detail(
            user_id=user_id, medicine_id=medicine_id
        )
        context["error_message"] = ""
    except (NotFoundError, AuthorizationError) as exc:
        context["medicine"] = None
        context["error_message"] = exc.message

    return render(request, "medicines/detail.html", context)


@require_GET
@login_required_mongo
def expiry_monitor_page(request: HttpRequest) -> HttpResponse:
    """9. Expiry Monitoring Page (GET /expiry/)"""
    context = _base_context(request, active_page="expiry")
    return render(request, "expiry/monitor.html", context)


@require_GET
@login_required_mongo
def consumption_track_page(request: HttpRequest) -> HttpResponse:
    """10. Consumption Tracking Page (GET /consumption/track/)"""
    context = _base_context(request, active_page="consumption_track")
    context["preselected_medicine_id"] = request.GET.get("medicine_id", "")
    return render(request, "consumption/track.html", context)


@require_GET
@login_required_mongo
def consumption_history_page(request: HttpRequest) -> HttpResponse:
    """11. Consumption History Page (GET /consumption/history/)"""
    context = _base_context(request, active_page="consumption_history")
    context["preselected_medicine_id"] = request.GET.get("medicine_id", "")
    return render(request, "consumption/history.html", context)


@require_GET
@login_required_mongo
def notifications_page(request: HttpRequest) -> HttpResponse:
    """12. Notifications Page (GET /notifications/)"""
    context = _base_context(request, active_page="notifications")
    return render(request, "notifications/list.html", context)


@require_GET
@login_required_mongo
def profile_page(request: HttpRequest) -> HttpResponse:
    """13. User Profile Page (GET /profile/)"""
    context = _base_context(request, active_page="profile")
    return render(request, "profile/index.html", context)