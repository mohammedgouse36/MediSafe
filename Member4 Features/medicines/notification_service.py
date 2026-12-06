from datetime import date, timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction

from .models import Medicine, NotificationLog

REMINDER_DAYS = (30, 15, 7, 1)


def send_expiry_reminders(today=None):
    """Send one reminder per medicine, expiry date and reminder interval."""
    today = today or date.today()
    result = {"sent": 0, "skipped": 0, "failed": 0}

    for days_remaining in REMINDER_DAYS:
        expiry = today + timedelta(days=days_remaining)
        medicines = (
            Medicine.objects.select_related("user")
            .filter(expiry_date=expiry, is_disposed=False)
            .exclude(user__email__isnull=True)
            .exclude(user__email="")
        )

        for medicine in medicines.iterator():
            # Reserve a unique log row before sending to prevent concurrent duplicate jobs.
            try:
                with transaction.atomic():
                    _, created = NotificationLog.objects.get_or_create(
                        medicine=medicine,
                        expiry_date=medicine.expiry_date,
                        days_before_expiry=days_remaining,
                    )
                if not created:
                    result["skipped"] += 1
                    continue
            except IntegrityError:
                result["skipped"] += 1
                continue

            name = medicine.user.first_name or medicine.user.username
            subject = f"MediSafe expiry reminder: {medicine.name}"
            message = (
                f"Hello {name},\n\n"
                f"Your medicine {medicine.name} expires on "
                f"{medicine.expiry_date:%d %B %Y}.\n"
                f"Days remaining: {days_remaining}.\n\n"
                "Please check the package and consult a pharmacist if you are "
                "unsure whether it is safe to use. Do not use medicine after "
                "its expiry date.\n\nMediSafe"
            )
            try:
                delivered = send_mail(
                    subject, message, settings.DEFAULT_FROM_EMAIL,
                    [medicine.user.email], fail_silently=False,
                )
                if delivered:
                    result["sent"] += 1
                else:
                    result["failed"] += 1
                    NotificationLog.objects.filter(
                        medicine=medicine, expiry_date=expiry,
                        days_before_expiry=days_remaining
                    ).delete()
            except Exception:
                result["failed"] += 1
                NotificationLog.objects.filter(
                    medicine=medicine, expiry_date=expiry,
                    days_before_expiry=days_remaining
                ).delete()
    return result
