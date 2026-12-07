"""
Automated tests for Phase 5: Expiry Tracking Engine.
Tests all required boundary conditions (expired, 0 days, 1 day, 7 days,
8 days, 30 days, 31 days), configurable thresholds, usability flags,
timezone handling, and API integration.
"""

from datetime import date, timedelta
import json

from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone

from core.db.indexes import ensure_indexes
from core.db.mongo_client import close_client, get_client
from core.services.expiry_engine import (
    STATUS_CRITICAL,
    STATUS_EXPIRED,
    STATUS_EXPIRING_SOON,
    STATUS_SAFE,
    evaluate_expiry,
)

TEST_DB_NAME = "medisafe_test_db"


class ExpiryEngineUnitTests(SimpleTestCase):
    """Pure unit tests verifying exact day-boundary classification and usability rules."""

    def setUp(self) -> None:
        self.ref_today = date(2026, 12, 7)

    def test_expired_medicine(self) -> None:
        yesterday = (self.ref_today - timedelta(days=1)).isoformat()
        result = evaluate_expiry(
            expiry_date_value=yesterday,
            quantity=10,
            reference_date=self.ref_today,
        )
        self.assertEqual(result["days_remaining"], -1)
        self.assertEqual(result["expiry_status"], STATUS_EXPIRED)
        self.assertTrue(result["is_expired"])
        self.assertFalse(result["is_approaching_expiry"])
        self.assertFalse(result["is_usable"])
        self.assertIn("EXPIRED", result["warning_message"] or "")

    def test_expiring_today_is_critical(self) -> None:
        today_str = self.ref_today.isoformat()
        result = evaluate_expiry(
            expiry_date_value=today_str,
            quantity=5,
            reference_date=self.ref_today,
        )
        self.assertEqual(result["days_remaining"], 0)
        self.assertEqual(result["expiry_status"], STATUS_CRITICAL)
        self.assertFalse(result["is_expired"])
        self.assertTrue(result["is_approaching_expiry"])
        self.assertTrue(result["is_usable"])

    def test_expiring_in_1_day_is_critical(self) -> None:
        target = (self.ref_today + timedelta(days=1)).isoformat()
        result = evaluate_expiry(
            expiry_date_value=target,
            quantity=5,
            reference_date=self.ref_today,
        )
        self.assertEqual(result["days_remaining"], 1)
        self.assertEqual(result["expiry_status"], STATUS_CRITICAL)
        self.assertTrue(result["is_approaching_expiry"])
        self.assertTrue(result["is_usable"])

    def test_expiring_in_7_days_is_critical(self) -> None:
        target = (self.ref_today + timedelta(days=7)).isoformat()
        result = evaluate_expiry(
            expiry_date_value=target,
            quantity=5,
            reference_date=self.ref_today,
        )
        self.assertEqual(result["days_remaining"], 7)
        self.assertEqual(result["expiry_status"], STATUS_CRITICAL)
        self.assertTrue(result["is_approaching_expiry"])

    def test_expiring_in_8_days_is_expiring_soon(self) -> None:
        target = (self.ref_today + timedelta(days=8)).isoformat()
        result = evaluate_expiry(
            expiry_date_value=target,
            quantity=5,
            reference_date=self.ref_today,
        )
        self.assertEqual(result["days_remaining"], 8)
        self.assertEqual(result["expiry_status"], STATUS_EXPIRING_SOON)
        self.assertFalse(result["is_expired"])
        self.assertTrue(result["is_approaching_expiry"])
        self.assertTrue(result["is_usable"])

    def test_expiring_in_30_days_is_expiring_soon(self) -> None:
        target = (self.ref_today + timedelta(days=30)).isoformat()
        result = evaluate_expiry(
            expiry_date_value=target,
            quantity=5,
            reference_date=self.ref_today,
        )
        self.assertEqual(result["days_remaining"], 30)
        self.assertEqual(result["expiry_status"], STATUS_EXPIRING_SOON)
        self.assertTrue(result["is_approaching_expiry"])

    def test_expiring_in_31_days_is_safe(self) -> None:
        target = (self.ref_today + timedelta(days=31)).isoformat()
        result = evaluate_expiry(
            expiry_date_value=target,
            quantity=12,
            reference_date=self.ref_today,
        )
        self.assertEqual(result["days_remaining"], 31)
        self.assertEqual(result["expiry_status"], STATUS_SAFE)
        self.assertFalse(result["is_expired"])
        self.assertFalse(result["is_approaching_expiry"])
        self.assertTrue(result["is_usable"])
        self.assertIsNone(result["warning_message"])

    def test_configurable_thresholds_and_zero_stock_usability(self) -> None:
        # Custom thresholds: critical <= 3 days, soon <= 14 days
        target_5_days = (self.ref_today + timedelta(days=5)).isoformat()
        custom = evaluate_expiry(
            expiry_date_value=target_5_days,
            quantity=10,
            reference_date=self.ref_today,
            critical_days=3,
            soon_days=14,
        )
        self.assertEqual(custom["expiry_status"], STATUS_EXPIRING_SOON)

        # Safe medicine with 0 stock must not be marked usable
        safe_empty = evaluate_expiry(
            expiry_date_value=(self.ref_today + timedelta(days=60)).isoformat(),
            quantity=0,
            reference_date=self.ref_today,
        )
        self.assertEqual(safe_empty["expiry_status"], STATUS_SAFE)
        self.assertFalse(safe_empty["is_usable"])
        self.assertTrue(safe_empty["is_out_of_stock"])


@override_settings(MONGODB_DB_NAME=TEST_DB_NAME)
class ExpiryEngineApiIntegrationTests(SimpleTestCase):
    """Verify live API enrichment and expiry-status filtering against MongoDB."""

    databases = {"default"}

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        close_client()

    def setUp(self) -> None:
        client = get_client()
        client.drop_database(TEST_DB_NAME)
        ensure_indexes()

        self.http = Client()
        self.http.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "expiry_tester",
                    "email": "expiry@example.com",
                    "password": "Password123",
                }
            ),
            content_type="application/json",
        )

    def tearDown(self) -> None:
        client = get_client()
        client.drop_database(TEST_DB_NAME)

    @classmethod
    def tearDownClass(cls) -> None:
        close_client()
        super().tearDownClass()

    def test_api_enriches_and_filters_by_expiry_status(self) -> None:
        today = timezone.localdate()
        samples = [
            ("Expired Med", (today - timedelta(days=2)).isoformat()),
            ("Critical Med", (today + timedelta(days=4)).isoformat()),
            ("Soon Med", (today + timedelta(days=15)).isoformat()),
            ("Safe Med", (today + timedelta(days=90)).isoformat()),
        ]

        for name, exp_str in samples:
            resp = self.http.post(
                "/api/medicines/",
                data=json.dumps(
                    {
                        "name": name,
                        "category": "Tablet",
                        "quantity": 10,
                        "unit": "Tablets",
                        "expiry_date": exp_str,
                    }
                ),
                content_type="application/json",
            )
            self.assertEqual(resp.status_code, 201)

        # Filter by critical
        crit_resp = self.http.get("/api/medicines/?status=critical")
        self.assertEqual(crit_resp.status_code, 200)
        crit_data = crit_resp.json()
        self.assertEqual(crit_data["count"], 1)
        self.assertEqual(crit_data["medicines"][0]["name"], "Critical Med")
        self.assertEqual(crit_data["medicines"][0]["expiry_status"], STATUS_CRITICAL)

        # Filter by expired
        exp_resp = self.http.get("/api/medicines/?status=expired")
        self.assertEqual(exp_resp.json()["count"], 1)
        self.assertFalse(exp_resp.json()["medicines"][0]["is_usable"])

        # Filter by approaching (Critical + Expiring Soon)
        app_resp = self.http.get("/api/medicines/?status=approaching")
        self.assertEqual(app_resp.json()["count"], 2)