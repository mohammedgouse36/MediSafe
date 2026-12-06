from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import Medicine, NotificationLog, DisposalRecord
from .notification_service import send_expiry_reminders
from .ocr_service import parse_expiry_date


User = get_user_model()


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ExpiryNotificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser", password="testpass123", email="test@example.com"
        )

    def add_medicine(self, days):
        return Medicine.objects.create(
            user=self.user, name=f"Medicine {days}",
            expiry_date=date.today() + timedelta(days=days),
            quantity=5, daily_dose=1,
        )

    def test_sends_reminder_at_each_supported_interval(self):
        for days in (30, 15, 7, 1):
            self.add_medicine(days)
        result = send_expiry_reminders()
        self.assertEqual(result["sent"], 4)
        self.assertEqual(len(mail.outbox), 4)
        self.assertEqual(NotificationLog.objects.count(), 4)

    def test_does_not_send_duplicate_reminder(self):
        self.add_medicine(7)
        first = send_expiry_reminders()
        second = send_expiry_reminders()
        self.assertEqual(first["sent"], 1)
        self.assertEqual(second["skipped"], 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_does_not_send_for_user_without_email(self):
        self.user.email = ""
        self.user.save()
        self.add_medicine(1)
        self.assertEqual(send_expiry_reminders()["sent"], 0)


class DisposalTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="disposer", password="testpass123", email="d@example.com"
        )
        self.client.login(username="disposer", password="testpass123")
        self.medicine = Medicine.objects.create(
            user=self.user, name="Expired tablets",
            expiry_date=date.today() - timedelta(days=2),
            quantity=Decimal("10"), daily_dose=1,
        )

    def test_partial_disposal_creates_history_and_reduces_quantity(self):
        response = self.client.post(
            reverse("mark_medicine_disposed", args=[self.medicine.id]),
            {"quantity": "4", "reason": "expired", "notes": "Taken to collection point"},
        )
        self.assertEqual(response.status_code, 302)
        self.medicine.refresh_from_db()
        self.assertEqual(self.medicine.quantity, Decimal("6"))
        self.assertEqual(DisposalRecord.objects.count(), 1)

    def test_full_disposal_marks_medicine_disposed(self):
        self.client.post(
            reverse("mark_medicine_disposed", args=[self.medicine.id]),
            {"quantity": "10", "reason": "expired"},
        )
        self.medicine.refresh_from_db()
        self.assertTrue(self.medicine.is_disposed)


class AnalyticsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="analyst", password="testpass123")
        self.client.login(username="analyst", password="testpass123")

    def test_analytics_endpoint_is_user_scoped(self):
        response = self.client.get(reverse("analytics_data"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_medicines"], 0)


class OCRParsingTests(TestCase):
    def test_parses_day_month_year(self):
        self.assertEqual(parse_expiry_date("EXP 25/12/2027"), date(2027, 12, 25))

    def test_parses_month_year_as_month_end(self):
        self.assertEqual(parse_expiry_date("EXP 12/2027"), date(2027, 12, 31))

    def test_invalid_date_returns_none(self):
        self.assertIsNone(parse_expiry_date("EXP 99/2027"))
