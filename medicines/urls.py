from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),

    path("login/", views.login_view, name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),

    path("dashboard/", views.dashboard, name="dashboard"),
    path("add-medicine/", views.add_medicine, name="add_medicine"),

    path(
        "edit-medicine/<int:medicine_id>/",
        views.edit_medicine,
        name="edit_medicine"
    ),

    path(
        "delete-medicine/<int:medicine_id>/",
        views.delete_medicine,
        name="delete_medicine"
    ),

    path(
        "mark-as-taken/<int:medicine_id>/",
        views.mark_as_taken,
        name="mark_as_taken"
    ),
]