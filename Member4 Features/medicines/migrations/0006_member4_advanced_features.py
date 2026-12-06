from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("medicines", "0005_consumptionlog_unit_medicine_daily_dose_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="medicine",
            name="is_disposed",
            field=models.BooleanField(default=False),
        ),
        migrations.CreateModel(
            name="NotificationLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("expiry_date", models.DateField()),
                ("days_before_expiry", models.PositiveSmallIntegerField()),
                ("sent_at", models.DateTimeField(auto_now_add=True)),
                ("medicine", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notification_logs", to="medicines.medicine")),
            ],
            options={"ordering": ["-sent_at"]},
        ),
        migrations.AddConstraint(
            model_name="notificationlog",
            constraint=models.UniqueConstraint(fields=("medicine", "expiry_date", "days_before_expiry"), name="unique_medicine_expiry_reminder"),
        ),
        migrations.CreateModel(
            name="DisposalRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("medicine_name", models.CharField(max_length=100)),
                ("quantity", models.DecimalField(decimal_places=2, max_digits=10)),
                ("unit", models.CharField(max_length=20)),
                ("reason", models.CharField(choices=[("expired", "Expired"), ("unneeded", "No longer needed"), ("damaged", "Damaged or contaminated"), ("other", "Other")], default="expired", max_length=20)),
                ("notes", models.TextField(blank=True)),
                ("disposed_at", models.DateTimeField(auto_now_add=True)),
                ("medicine", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="disposal_records", to="medicines.medicine")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-disposed_at"]},
        ),
    ]
