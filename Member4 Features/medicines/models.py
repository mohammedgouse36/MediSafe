from django.db import models
from django.conf import settings
import uuid


class Medicine(models.Model):
    CATEGORY_CHOICES = [
        ("Tablet", "Tablet"),
        ("Syrup", "Syrup"),
        ("Capsule", "Capsule"),
        ("Injection", "Injection"),
        ("Other", "Other"),
    ]
    UNIT_CHOICES = [
        ("tablets", "Tablets"),
        ("capsules", "Capsules"),
        ("ml", "Millilitres (ml)"),
        ("units", "Units"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="medicines", null=True, blank=True
    )
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="Other")
    unit = models.CharField(max_length=20, choices=UNIT_CHOICES, default="units")
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    daily_dose = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    expiry_date = models.DateField()
    description = models.TextField(blank=True, null=True)
    added_at = models.DateTimeField(auto_now_add=True)
    is_disposed = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class ConsumptionLog(models.Model):
    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name="consumption_logs")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    quantity_taken = models.DecimalField(max_digits=10, decimal_places=2)
    unit = models.CharField(max_length=20)
    taken_at = models.DateTimeField(auto_now_add=True)
    request_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    def __str__(self):
        return f"{self.medicine.name} - {self.quantity_taken} {self.unit}"


class NotificationLog(models.Model):
    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name="notification_logs")
    expiry_date = models.DateField()
    days_before_expiry = models.PositiveSmallIntegerField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sent_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["medicine", "expiry_date", "days_before_expiry"],
                name="unique_medicine_expiry_reminder",
            )
        ]

    def __str__(self):
        return f"{self.medicine.name}: {self.days_before_expiry}-day reminder"


class DisposalRecord(models.Model):
    REASON_CHOICES = [
        ("expired", "Expired"),
        ("unneeded", "No longer needed"),
        ("damaged", "Damaged or contaminated"),
        ("other", "Other"),
    ]
    medicine = models.ForeignKey(
        Medicine, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="disposal_records"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    medicine_name = models.CharField(max_length=100)
    quantity = models.DecimalField(max_digits=10, decimal_places=2)
    unit = models.CharField(max_length=20)
    reason = models.CharField(max_length=20, choices=REASON_CHOICES, default="expired")
    notes = models.TextField(blank=True)
    disposed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-disposed_at"]

    def __str__(self):
        return f"{self.medicine_name} - {self.quantity} {self.unit}"
