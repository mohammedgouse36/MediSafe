"""
Automated tests for Phase 6: Dashboard Analytics & Statistics.
Verifies accurate medicine counts, expiry status distributions, category
breakdowns, available inventory totals, recent activity feeds, and strict
per-user data isolation.
"""

from datetime import datetime, timedelta, timezone as dt_timezone
import json

from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone

from core.db.indexes import ensure_indexes
from core.db.mongo_client import (
    close_client,
    get_client,
    get_consumption_logs_collection,
)

TEST_DB_NAME = "medisafe_test_db"


@override_settings(MONGODB_DB_NAME=TEST_DB_NAME)
class DashboardSummaryTests(SimpleTestCase):
    """Verify dashboard KPIs, Chart.js datasets, activity lists, and user isolation."""

    databases = {"default"}

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        close_client()

    def setUp(self) -> None:
        client = get_client()
        client.drop_database(TEST_DB_NAME)
        ensure_indexes()

        self.client_a = Client()
        reg_a = self.client_a.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "dash_user_a",
                    "email": "dasha@example.com",
                    "password": "Password123",
                }
            ),
            content_type="application/json",
        )
        self.user_a_id = reg_a.json()["user"]["id"]

        self.client_b = Client()
        self.client_b.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "dash_user_b",
                    "email": "dashb@example.com",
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

    def _add_med(self, client: Client, payload: dict) -> dict:
        resp = client.post(
            "/api/medicines/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        return resp.json()["medicine"]

    def test_empty_dashboard_baseline(self) -> None:
        resp = self.client_a.get("/api/dashboard/summary/")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])

        kpis = body["dashboard"]["kpis"]
        self.assertEqual(kpis["total_medicines"], 0)
        self.assertEqual(kpis["active_medicines"], 0)
        self.assertEqual(kpis["expired_medicines"], 0)
        self.assertEqual(kpis["expiring_soon_medicines"], 0)
        self.assertEqual(kpis["critical_medicines"], 0)
        self.assertEqual(kpis["total_available_inventory"], 0)
        self.assertEqual(body["dashboard"]["recent_additions"], [])
        self.assertEqual(body["dashboard"]["recent_consumption"], [])

    def test_dashboard_kpis_charts_and_recent_activity(self) -> None:
        today = timezone.localdate()

        # 1. Expired medicine (10 units - must NOT count toward usable available inventory)
        self._add_med(
            self.client_a,
            {
                "name": "Expired Cough Syrup",
                "category": "Syrup",
                "quantity": 10,
                "unit": "ml",
                "expiry_date": (today - timedelta(days=3)).isoformat(),
            },
        )

        # 2. Critical medicine (4 units, low stock, expires in 2 days)
        crit_med = self._add_med(
            self.client_a,
            {
                "name": "Critical Insulin",
                "category": "Injection",
                "quantity": 4,
                "unit": "Units",
                "expiry_date": (today + timedelta(days=2)).isoformat(),
            },
        )

        # 3. Expiring Soon medicine (15 units, expires in 14 days)
        self._add_med(
            self.client_a,
            {
                "name": "Amoxicillin 250mg",
                "category": "Capsule",
                "quantity": 15,
                "unit": "Capsules",
                "expiry_date": (today + timedelta(days=14)).isoformat(),
            },
        )

        # 4. Safe medicine (30 units, expires in 120 days)
        self._add_med(
            self.client_a,
            {
                "name": "Paracetamol 500mg",
                "category": "Tablet",
                "quantity": 30,
                "unit": "Tablets",
                "expiry_date": (today + timedelta(days=120)).isoformat(),
            },
        )

        # Insert a consumption log entry for User A to test recent consumption feed
        get_consumption_logs_collection().insert_one(
            {
                "user_id": self.user_a_id,
                "medicine_id": crit_med["id"],
                "medicine_name": crit_med["name"],
                "quantity_consumed": 1,
                "unit": "Units",
                "consumed_at": datetime.now(dt_timezone.utc),
                "request_token": "tok-dashboard-test-1",
            }
        )

        resp = self.client_a.get("/api/dashboard/summary/")
        self.assertEqual(resp.status_code, 200)
        dash = resp.json()["dashboard"]
        kpis = dash["kpis"]

        # Verify KPI counts
        self.assertEqual(kpis["total_medicines"], 4)
        self.assertEqual(kpis["active_medicines"], 3)
        self.assertEqual(kpis["expired_medicines"], 1)
        self.assertEqual(kpis["critical_medicines"], 1)
        self.assertEqual(kpis["expiring_soon_medicines"], 1)
        self.assertEqual(kpis["safe_medicines"], 1)
        self.assertEqual(kpis["low_stock_medicines"], 1)
        # Usable available inventory = 4 + 15 + 30 = 49 (excludes the 10 expired units)
        self.assertEqual(kpis["total_available_inventory"], 49)
        self.assertEqual(kpis["expired_inventory_units"], 10)

        # Verify Expiry Distribution Chart arrays
        exp_chart = dash["charts"]["expiry_distribution"]
        self.assertEqual(
            exp_chart["labels"], ["Safe", "Expiring Soon", "Critical", "Expired"]
        )
        self.assertEqual(exp_chart["counts"], [1, 1, 1, 1])

        # Verify Category Chart arrays
        cat_chart = dash["charts"]["category_distribution"]
        self.assertEqual(
            cat_chart["labels"], ["Tablet", "Syrup", "Capsule", "Injection", "Other"]
        )
        self.assertEqual(cat_chart["counts"], [1, 1, 1, 1, 0])

        # Verify Recent Additions (most recently added item appears first)
        self.assertEqual(len(dash["recent_additions"]), 4)
        self.assertEqual(dash["recent_additions"][0]["name"], "Paracetamol 500mg")

        # Verify Recent Consumption Activity
        self.assertEqual(len(dash["recent_consumption"]), 1)
        self.assertEqual(
            dash["recent_consumption"][0]["medicine_name"], "Critical Insulin"
        )
        self.assertEqual(dash["recent_consumption"][0]["quantity_consumed"], 1)

    def test_dashboard_user_isolation(self) -> None:
        today = timezone.localdate()
        self._add_med(
            self.client_a,
            {
                "name": "User A Private Med",
                "category": "Tablet",
                "quantity": 50,
                "unit": "Tablets",
                "expiry_date": (today + timedelta(days=60)).isoformat(),
            },
        )

        # User B's dashboard must remain completely isolated (all zeros)
        b_resp = self.client_b.get("/api/dashboard/summary/")
        self.assertEqual(b_resp.status_code, 200)
        b_kpis = b_resp.json()["dashboard"]["kpis"]
        self.assertEqual(b_kpis["total_medicines"], 0)
        self.assertEqual(b_kpis["total_available_inventory"], 0)

        # Unauthenticated request must return 401
        anon = Client()
        self.assertEqual(anon.get("/api/dashboard/summary/").status_code, 401)