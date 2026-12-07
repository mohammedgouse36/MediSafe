"""
Automated tests for Phase 8: Inventory Alerts & Notifications.
Verifies alert generation for expired, critical, expiring-soon, low-stock,
and out-of-stock medicines, deduplication, mark-as-read / mark-all-read
workflows, cleanup of resolved alerts, dashboard indicators, and user isolation.
"""

from datetime import timedelta
import json

from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone

from core.db.indexes import ensure_indexes
from core.db.mongo_client import close_client, get_client

TEST_DB_NAME = "medisafe_test_db"


@override_settings(MONGODB_DB_NAME=TEST_DB_NAME)
class NotificationSystemTests(SimpleTestCase):
    """Verify in-app alert generation, deduplication, read states, and isolation."""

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
                    "username": "notif_user_a",
                    "email": "notifa@example.com",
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
                    "username": "notif_user_b",
                    "email": "notifb@example.com",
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

    def _add_med(self, client: Client, name: str, quantity: int, days_offset: int) -> dict:
        exp_date = (timezone.localdate() + timedelta(days=days_offset)).isoformat()
        resp = client.post(
            "/api/medicines/",
            data=json.dumps(
                {
                    "name": name,
                    "category": "Tablet",
                    "quantity": quantity,
                    "unit": "Tablets",
                    "expiry_date": exp_date,
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201)
        return resp.json()["medicine"]

    def test_generates_all_alert_types_and_deduplicates(self) -> None:
        # 1. Expired (1 alert: expired)
        self._add_med(self.client_a, "Expired Med", quantity=10, days_offset=-2)
        # 2. Critical expiry + Low stock (2 alerts: critical_expiry + low_stock)
        self._add_med(self.client_a, "Critical Low Med", quantity=3, days_offset=3)
        # 3. Expiring Soon + Out of Stock (2 alerts: expiring_soon + out_of_stock)
        self._add_med(self.client_a, "Soon Empty Med", quantity=0, days_offset=15)
        # 4. Safe + Adequate stock (0 alerts)
        self._add_med(self.client_a, "Healthy Safe Med", quantity=30, days_offset=120)

        first_resp = self.client_a.get("/api/notifications/")
        self.assertEqual(first_resp.status_code, 200)
        body = first_resp.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["unread_count"], 5)
        self.assertEqual(body["count"], 5)

        alert_types = {item["type"] for item in body["notifications"]}
        self.assertEqual(
            alert_types,
            {
                "expired",
                "critical_expiry",
                "expiring_soon",
                "low_stock",
                "out_of_stock",
            },
        )

        # Calling GET /api/notifications/ again must NOT create duplicate notifications
        second_resp = self.client_a.get("/api/notifications/")
        self.assertEqual(second_resp.json()["count"], 5)
        self.assertEqual(second_resp.json()["unread_count"], 5)

        # Dashboard summary reflects the exact same unread indicator count
        dash_resp = self.client_a.get("/api/dashboard/summary/")
        self.assertEqual(
            dash_resp.json()["dashboard"]["kpis"]["unread_notifications_count"], 5
        )

    def test_mark_single_and_all_notifications_read(self) -> None:
        self._add_med(self.client_a, "Expired Item", quantity=5, days_offset=-1)
        self._add_med(self.client_a, "Low Stock Item", quantity=2, days_offset=90)

        list_resp = self.client_a.get("/api/notifications/").json()
        self.assertEqual(list_resp["unread_count"], 2)
        first_id = list_resp["notifications"][0]["id"]

        # Mark single notification as read
        single_read = self.client_a.post(f"/api/notifications/{first_id}/read/")
        self.assertEqual(single_read.status_code, 200)
        self.assertTrue(single_read.json()["notification"]["is_read"])
        self.assertEqual(single_read.json()["unread_count"], 1)

        # Re-syncing must NOT reset the acknowledged notification back to unread
        after_sync = self.client_a.get("/api/notifications/").json()
        self.assertEqual(after_sync["unread_count"], 1)
        self.assertEqual(after_sync["count"], 2)

        # Mark all remaining notifications as read
        all_read = self.client_a.post("/api/notifications/read-all/")
        self.assertEqual(all_read.status_code, 200)
        self.assertEqual(all_read.json()["unread_count"], 0)

        # History still preserves both acknowledged notifications
        history = self.client_a.get("/api/notifications/").json()
        self.assertEqual(history["unread_count"], 0)
        self.assertEqual(history["count"], 2)

    def test_resolved_condition_clears_unread_alert(self) -> None:
        med = self._add_med(self.client_a, "Replenish Me", quantity=2, days_offset=90)

        initial = self.client_a.get("/api/notifications/").json()
        self.assertEqual(initial["unread_count"], 1)

        # Restock medicine to 25 units -> low-stock condition resolved
        self.client_a.patch(
            f"/api/medicines/{med['id']}/",
            data=json.dumps({"quantity": 25}),
            content_type="application/json",
        )

        after_restock = self.client_a.get("/api/notifications/").json()
        self.assertEqual(after_restock["unread_count"], 0)
        self.assertEqual(after_restock["count"], 0)

    def test_notification_user_isolation(self) -> None:
        self._add_med(self.client_a, "User A Expired Med", quantity=5, days_offset=-5)
        a_notifs = self.client_a.get("/api/notifications/").json()["notifications"]
        notif_id = a_notifs[0]["id"]

        # User B sees 0 notifications
        b_list = self.client_b.get("/api/notifications/").json()
        self.assertEqual(b_list["count"], 0)

        # User B cannot mark User A's notification as read -> 403 Forbidden
        forbidden = self.client_b.post(f"/api/notifications/{notif_id}/read/")
        self.assertEqual(forbidden.status_code, 403)