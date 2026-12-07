"""
URL routing for the MediSafe core application.
Includes all 13 HTML page routes and all JSON REST API endpoints.
"""

from django.urls import path

from core.views.auth_api import (
    current_user_endpoint,
    get_csrf_token,
    login_endpoint,
    logout_endpoint,
    register_endpoint,
)
from core.views.consumption_api import (
    consumption_collection_endpoint,
    low_stock_endpoint,
)
from core.views.dashboard_api import dashboard_summary_endpoint
from core.views.health_api import health_check
from core.views.medicine_api import (
    medicine_detail_endpoint,
    medicines_collection_endpoint,
)
from core.views.notification_api import (
    notification_mark_read_endpoint,
    notifications_list_endpoint,
    notifications_mark_all_read_endpoint,
)
from core.views.page_views import (
    add_medicine_page,
    consumption_history_page,
    consumption_track_page,
    dashboard_page,
    edit_medicine_page,
    expiry_monitor_page,
    inventory_page,
    landing_page,
    login_page,
    medicine_detail_page,
    notifications_page,
    profile_page,
    register_page,
)

urlpatterns = [
    # --------------------------------------------------------------------------
    # HTML Page Routes (All 13 Required Application Pages)
    # --------------------------------------------------------------------------
    path("", landing_page, name="page_landing"),
    path("register/", register_page, name="page_register"),
    path("login/", login_page, name="page_login"),
    path("dashboard/", dashboard_page, name="page_dashboard"),
    path("medicines/", inventory_page, name="page_inventory"),
    path("medicines/add/", add_medicine_page, name="page_add_medicine"),
    path(
        "medicines/<str:medicine_id>/edit/",
        edit_medicine_page,
        name="page_edit_medicine",
    ),
    path(
        "medicines/<str:medicine_id>/",
        medicine_detail_page,
        name="page_medicine_detail",
    ),
    path("expiry/", expiry_monitor_page, name="page_expiry_monitor"),
    path(
        "consumption/track/",
        consumption_track_page,
        name="page_consumption_track",
    ),
    path(
        "consumption/history/",
        consumption_history_page,
        name="page_consumption_history",
    ),
    path("notifications/", notifications_page, name="page_notifications"),
    path("profile/", profile_page, name="page_profile"),
    # --------------------------------------------------------------------------
    # JSON REST API Endpoints
    # --------------------------------------------------------------------------
    path("api/health/", health_check, name="api_health_check"),
    path("api/auth/csrf/", get_csrf_token, name="api_auth_csrf"),
    path("api/auth/register/", register_endpoint, name="api_auth_register"),
    path("api/auth/login/", login_endpoint, name="api_auth_login"),
    path("api/auth/logout/", logout_endpoint, name="api_auth_logout"),
    path("api/auth/me/", current_user_endpoint, name="api_auth_me"),
    path("api/medicines/", medicines_collection_endpoint, name="api_medicines_list"),
    path(
        "api/medicines/<str:medicine_id>/",
        medicine_detail_endpoint,
        name="api_medicine_detail",
    ),
    path(
        "api/dashboard/summary/",
        dashboard_summary_endpoint,
        name="api_dashboard_summary",
    ),
    path(
        "api/consumption/",
        consumption_collection_endpoint,
        name="api_consumption_list",
    ),
    path(
        "api/consumption/low-stock/",
        low_stock_endpoint,
        name="api_consumption_low_stock",
    ),
    path(
        "api/notifications/",
        notifications_list_endpoint,
        name="api_notifications_list",
    ),
    path(
        "api/notifications/read-all/",
        notifications_mark_all_read_endpoint,
        name="api_notifications_read_all",
    ),
    path(
        "api/notifications/<str:notification_id>/read/",
        notification_mark_read_endpoint,
        name="api_notification_mark_read",
    ),
]