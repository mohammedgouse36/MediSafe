from django.db import models
from django.conf import settings
import uuid


class Medicine(models.Model):

    CATEGORY_CHOICES = [
        ('Tablet', 'Tablet'),
        ('Syrup', 'Syrup'),
        ('Capsule', 'Capsule'),
        ('Injection', 'Injection'),
        ('Other', 'Other'),
    ]

    UNIT_CHOICES = [
        ('tablets', 'Tablets'),
        ('capsules', 'Capsules'),
        ('ml', 'Millilitres (ml)'),
        ('units', 'Units'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='medicines',
        null=True,
        blank=True
    )

    name = models.CharField(max_length=100)

    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES,
        default='Other'
    )

    unit = models.CharField(
        max_length=20,
        choices=UNIT_CHOICES,
        default='units'
    )

    quantity = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=1
    )

    daily_dose = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=1
    )

    expiry_date = models.DateField()

    description = models.TextField(blank=True, null=True)

    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class ConsumptionLog(models.Model):

    medicine = models.ForeignKey(
        Medicine,
        on_delete=models.CASCADE,
        related_name='consumption_logs'
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    quantity_taken = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    unit = models.CharField(max_length=20)

    taken_at = models.DateTimeField(auto_now_add=True)

    request_token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False
    )

    def __str__(self):
        return f"{self.medicine.name} - {self.quantity_taken} {self.unit}"