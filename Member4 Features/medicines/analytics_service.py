from datetime import date
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from .models import Medicine, DisposalRecord


def get_medicine_analytics(user, today=None):
    today = today or date.today()
    medicines = Medicine.objects.filter(user=user)
    active = medicines.filter(is_disposed=False)
    expired = active.filter(expiry_date__lt=today)
    expiring = active.filter(expiry_date__gte=today, expiry_date__lte=date.fromordinal(today.toordinal() + 30))
    disposal_qs = DisposalRecord.objects.filter(user=user)

    monthly = (
        disposal_qs.annotate(month=TruncMonth("disposed_at"))
        .values("month").annotate(quantity=Sum("quantity"))
        .order_by("month")
    )
    return {
        "total_medicines": medicines.count(),
        "active_medicines": active.count(),
        "expiring_medicines": expiring.count(),
        "expired_medicines": expired.count(),
        "medicines_disposed": disposal_qs.count(),
        "quantity_wasted": disposal_qs.aggregate(total=Sum("quantity"))["total"] or 0,
        "monthly_disposal": [
            {"month": row["month"].strftime("%b %Y"), "quantity": float(row["quantity"] or 0)}
            for row in monthly
        ],
    }
