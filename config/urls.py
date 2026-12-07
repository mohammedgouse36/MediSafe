"""
Root URL configuration for the MediSafe project.
Delegates all application page and API routes to core.urls.
"""

from django.urls import include, path

urlpatterns = [
    path("", include("core.urls")),
]