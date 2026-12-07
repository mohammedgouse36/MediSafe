"""
Automated tests for Phase 7: Medicine Consumption Tracking.
Verifies successful consumption, inventory quantity updates, insufficient stock
rejection, invalid quantity validation, expired medicine protection, duplicate
request_token idempotency, consumption history, low-stock identification, and
user isolation.
"""

from datetime import timedelta
import json

from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone

from core.db.indexes import ensure_indexes
from core.db.mongo_client import close_client, get_client

TEST_DB_NAME = "medisafe_test_db"


@override_settings(MONGODB_DB_NAME=TEST_DB_NAME)
class ConsumptionTrackingTests(SimpleTestCase):
    """Verify consumption workflows, atomic stock updates, idempotency, and isolation."""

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
        self.client_a.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "cons_user_a",
                    "email": "consa@example.com",
                    "password": "Password123",
                }
            ),
            content_type="application/json",
        )

        self.client_b = Client()
        self.client_b.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "cons_user_b",
                    "email": "consb@example.com",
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

    def _create_med(
        self,
        client: Client,
        name: str = "Paracetamol 500mg",
        quantity: int | float = 10,
        unit: str = "Tablets",
        days_offset: int = 90,
    ) -> dict:
        exp_date = (timezone.localdate() + timedelta(days=days_offset)).isoformat()
        resp = client.post(
            "/api/medicines/",
            data=json.dumps(
                {
                    "name": name,
                    "category": "Tablet",
                    "quantity": quantity,
                    "unit": unit,
                    "expiry_date": exp_date,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        return resp.json()["medicine"]

    def test_successful_consumption_and_inventory_update(self) -> None:
        med = self._create_med(self.client_a, quantity=10, unit="Tablets")

        resp = self.client_a.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": med["id"],
                    "quantity_consumed": 3,
                    "unit": "Tablets",
                    "request_token": "req-token-consume-001",
                    "notes": "Morning dose after breakfast",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["consumption_log"]["quantity_consumed"], 3)
        self.assertEqual(body["consumption_log"]["medicine_name"], "Paracetamol 500mg")
        self.assertEqual(body["medicine"]["quantity"], 7)

        # Verify persisted quantity in GET /api/medicines/<id>/
        detail_resp = self.client_a.get(f"/api/medicines/{med['id']}/")
        self.assertEqual(detail_resp.json()["medicine"]["quantity"], 7)

    def test_insufficient_stock_rejected_without_modifying_inventory(self) -> None:
        med = self._create_med(self.client_a, quantity=4, unit="Tablets")

        resp = self.client_a.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": med["id"],
                    "quantity_consumed": 5,
                    "unit": "Tablets",
                    "request_token": "req-token-overstock-001",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Insufficient stock", resp.json()["error"])

        # Stock must remain unchanged at 4
        detail_resp = self.client_a.get(f"/api/medicines/{med['id']}/")
        self.assertEqual(detail_resp.json()["medicine"]["quantity"], 4)

    def test_invalid_quantity_and_unit_mismatch_rejected(self) -> None:
        med = self._create_med(self.client_a, quantity=10, unit="Tablets")

        # Zero quantity
        zero_resp = self.client_a.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": med["id"],
                    "quantity_consumed": 0,
                    "unit": "Tablets",
                    "request_token": "req-token-zero-001",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(zero_resp.status_code, 400)

        # Negative quantity
        neg_resp = self.client_a.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": med["id"],
                    "quantity_consumed": -2,
                    "unit": "Tablets",
                    "request_token": "req-token-neg-001",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(neg_resp.status_code, 400)

        # Unit mismatch
        unit_resp = self.client_a.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": med["id"],
                    "quantity_consumed": 2,
                    "unit": "ml",
                    "request_token": "req-token-unit-001",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(unit_resp.status_code, 400)
        self.assertIn("Unit mismatch", unit_resp.json()["error"])

    def test_expired_medicine_cannot_be_consumed(self) -> None:
        expired_med = self._create_med(
            self.client_a,
            name="Old Antibiotic",
            quantity=10,
            unit="Tablets",
            days_offset=-2,
        )

        resp = self.client_a.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": expired_med["id"],
                    "quantity_consumed": 1,
                    "unit": "Tablets",
                    "request_token": "req-token-expired-001",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("expired", resp.json()["error"].lower())

        # Inventory must remain untouched
        detail_resp = self.client_a.get(f"/api/medicines/{expired_med['id']}/")
        self.assertEqual(detail_resp.json()["medicine"]["quantity"], 10)

    def test_duplicate_request_token_prevented(self) -> None:
        med = self._create_med(self.client_a, quantity=10, unit="Tablets")

        payload = {
            "medicine_id": med["id"],
            "quantity_consumed": 2,
            "unit": "Tablets",
            "request_token": "duplicate-token-xyz-123",
        }

        first = self.client_a.post(
            "/api/consumption/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["medicine"]["quantity"], 8)

        # Re-submitting the exact same request_token must return 409 Conflict
        second = self.client_a.post(
            "/api/consumption/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(second.status_code, 409)
        self.assertIn("Duplicate", second.json()["error"])

        # Stock must be 8 (deducted once, NOT twice)
        detail_resp = self.client_a.get(f"/api/medicines/{med['id']}/")
        self.assertEqual(detail_resp.json()["medicine"]["quantity"], 8)

    def test_consumption_history_and_low_stock_identification(self) -> None:
        med_1 = self._create_med(
            self.client_a, name="Cetirizine 10mg", quantity=6, unit="Tablets"
        )
        med_2 = self._create_med(
            self.client_a, name="Ibuprofen 400mg", quantity=20, unit="Tablets"
        )

        # Consume 2 Cetirizine -> drops from 6 to 4 (<= LOW_STOCK_THRESHOLD of 5)
        self.client_a.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": med_1["id"],
                    "quantity_consumed": 2,
                    "unit": "Tablets",
                    "request_token": "hist-token-001",
                }
            ),
            content_type="application/json",
        )
        self.client_a.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": med_2["id"],
                    "quantity_consumed": 1,
                    "unit": "Tablets",
                    "request_token": "hist-token-002",
                }
            ),
            content_type="application/json",
        )

        # Full history returns 2 logs newest-first
        hist_resp = self.client_a.get("/api/consumption/")
        self.assertEqual(hist_resp.status_code, 200)
        logs = hist_resp.json()["logs"]
        self.assertEqual(len(logs), 2)
        self.assertEqual(logs[0]["medicine_name"], "Ibuprofen 400mg")
        self.assertEqual(logs[1]["medicine_name"], "Cetirizine 10mg")

        # Filtered history by medicine_id
        filtered_resp = self.client_a.get(f"/api/consumption/?medicine_id={med_1['id']}")
        self.assertEqual(filtered_resp.json()["count"], 1)

        # Low-stock endpoint identifies Cetirizine 10mg (4 left)
        low_resp = self.client_a.get("/api/consumption/low-stock/")
        self.assertEqual(low_resp.status_code, 200)
        low_items = low_resp.json()["medicines"]
        self.assertEqual(len(low_items), 1)
        self.assertEqual(low_items[0]["name"], "Cetirizine 10mg")

    def test_consumption_user_isolation(self) -> None:
        med_a = self._create_med(self.client_a, quantity=10, unit="Tablets")

        # User B attempting to consume User A's medicine must get 403 Forbidden
        forbidden_resp = self.client_b.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": med_a["id"],
                    "quantity_consumed": 1,
                    "unit": "Tablets",
                    "request_token": "cross-user-token-001",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(forbidden_resp.status_code, 403)

        # User B's consumption history must remain empty
        b_hist = self.client_b.get("/api/consumption/")
        self.assertEqual(b_hist.status_code, 200)
        self.assertEqual(b_hist.json()["count"], 0)