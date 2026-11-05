from .models import Medicine
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from datetime import date, timedelta
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.contrib import messages
from django.http import HttpResponseForbidden
from .models import  ConsumptionLog
# Home Page
def home(request):
    today = date.today()
    warning_date = today + timedelta(days=30)

    if request.user.is_authenticated:
        medicines = Medicine.objects.filter(user=request.user)

        total_medicines = medicines.count()

        expiring_soon = medicines.filter(
            expiry_date__gte=today,
            expiry_date__lte=warning_date
        ).count()

        expired_medicines = medicines.filter(
            expiry_date__lt=today
        ).count()

        preview_medicines = medicines.order_by('expiry_date')[:3]

        context = {
            'total_medicines': total_medicines,
            'expiring_soon': expiring_soon,
            'expired_medicines': expired_medicines,
            'preview_medicines': preview_medicines,
            'is_sample': False,
            'today': today,
            'warning_date': warning_date,
        }

    else:
        context = {
            'total_medicines': 24,
            'expiring_soon': 3,
            'expired_medicines': 1,
            'is_sample': True,
            'preview_medicines': [
                {
                    'name': 'Vitamin C tablets',
                    'expiry_date': date(2026, 11, 15),
                    'unit': 'tablets',
                    'quantity': 10,
                },
                {
                    'name': 'Cough syrup',
                    'expiry_date': date(2026, 11, 5),
                    'unit': 'ml',
                    'quantity': 100,
                },
                {
                    'name': 'First-aid tablets',
                    'expiry_date': date(2027, 8, 20),
                    'unit': 'tablets',
                    'quantity': 20,
                },
            ],
            'today': today,
            'warning_date': warning_date,
        }

    return render(request, "medicines/home.html", context)
#login View
def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None:
            login(request, user)
            return redirect("dashboard")

        return render(request, "medicines/login.html", {
            "error": "Invalid username or password"
        })

    return render(request, "medicines/login.html")
#Register View
def register_view(request):
    if request.method == "POST":
        name = request.POST.get("name")
        email = request.POST.get("email")
        password = request.POST.get("password")

        if not name or not email or not password:
            return render(request, "medicines/register.html", {
                "error": "All fields are required"
            })

        if User.objects.filter(email=email).exists():
            return render(request, "medicines/register.html", {
                "error": "Email already registered"
            })

        username = email.split("@")[0]

        if User.objects.filter(username=username).exists():
            return render(request, "medicines/register.html", {
                "error": "Username already exists"
            })

        User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=name
        )

        return render(request, "medicines/register.html", {
            "success": True,
            "generated_username": username
        })

    return render(request, "medicines/register.html")
# User Registration
def register_view(request):
    if request.method == "POST":
        name = request.POST.get("name")
        email = request.POST.get("email")
        password = request.POST.get("password")

        if not name or not email or not password:
            return render(request, "medicines/register.html", {
                "error": "All fields are required"
            })

        if User.objects.filter(email=email).exists():
            return render(request, "medicines/register.html", {
                "error": "Email already registered"
            })

        username = email.split("@")[0]

        if User.objects.filter(username=username).exists():
            return render(request, "medicines/register.html", {
                "error": "Username already exists. Try another email."
            })

        User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=name
        )

        return render(request, "medicines/register.html", {
    "success": True,
    "generated_username": username
})

    return render(request, "medicines/register.html")


# User Logout
def logout_view(request):
    logout(request)
    return redirect("login")
@login_required
def dashboard(request):

    medicines = Medicine.objects.filter(
        user=request.user
    ).order_by('-added_at')

    today = date.today()
    warning_date = today + timedelta(days=30)

    total_medicines = medicines.count()

    expired_medicines = medicines.filter(
        expiry_date__lt=today
    ).count()

    expiring_soon = medicines.filter(
        expiry_date__gte=today,
        expiry_date__lte=warning_date
    ).count()

    safe_medicines = medicines.filter(
        expiry_date__gt=warning_date
    ).count()

    context = {
        'medicines': medicines,
        'today': today,
        'warning_date': warning_date,
        'total_medicines': total_medicines,
        'expired_medicines': expired_medicines,
        'expiring_soon': expiring_soon,
        'safe_medicines': safe_medicines,
    }

    return render(request, "medicines/dashboard.html", context)


# Add Medicine
@login_required
def add_medicine(request):

    if request.method == "POST":

        name = request.POST.get("name")
        category = request.POST.get("category")
        unit = request.POST.get("unit")
        quantity = request.POST.get("quantity")
        daily_dose = request.POST.get("daily_dose")
        expiry_date = request.POST.get("expiry_date")
        description = request.POST.get("description")

        Medicine.objects.create(
            user=request.user,
            name=name,
            category=category,
            unit=unit,
            quantity=quantity,
            daily_dose=daily_dose,
            expiry_date=expiry_date,
            description=description
        )

        return redirect("dashboard")

    return render(request, "medicines/add_medicine.html")
# Delete Medicine
@login_required
def delete_medicine(request, medicine_id):

    if request.method == "POST":
        medicine = get_object_or_404(
            Medicine,
            id=medicine_id,
            user=request.user
        )

        medicine.delete()

    return redirect("dashboard")
# Edit Medicine
@login_required
def edit_medicine(request, medicine_id):

    medicine = get_object_or_404(
        Medicine,
        id=medicine_id,
        user=request.user
    )

    if request.method == "POST":

        medicine.name = request.POST.get("name")
        medicine.category = request.POST.get("category")
        medicine.unit = request.POST.get("unit")
        medicine.quantity = request.POST.get("quantity")
        medicine.daily_dose = request.POST.get("daily_dose")
        medicine.expiry_date = request.POST.get("expiry_date")
        medicine.description = request.POST.get("description")

        medicine.save()

        return redirect("/dashboard/#medicine-inventory")

    return render(request, "medicines/edit_medicine.html", {
        "medicine": medicine
    })
@login_required
@transaction.atomic
def mark_as_taken(request, medicine_id):

    if request.method != "POST":
        return redirect("dashboard")

    medicine = get_object_or_404(
        Medicine.objects.select_for_update(),
        id=medicine_id,
        user=request.user
    )

    dose = medicine.daily_dose

    if medicine.quantity <= 0:
        messages.error(request, "Medicine is out of stock!")

    elif medicine.quantity < dose:
        messages.error(
            request,
            f"Insufficient quantity of {medicine.name}!"
        )

    else:
        medicine.quantity -= dose
        medicine.save(update_fields=["quantity"])

        ConsumptionLog.objects.create(
            medicine=medicine,
            user=request.user,
            quantity_taken=dose,
            unit=medicine.unit
        )

        messages.success(
            request,
            f"{dose} {medicine.unit} of {medicine.name} consumed successfully!"
        )

    return redirect("/dashboard/#medicine-inventory")