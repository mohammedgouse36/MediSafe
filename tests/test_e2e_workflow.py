"""
End-to-End Full-Stack Integration Tests for MediSafe (Phase 10).
Verifies public and protected HTML routes, authentication redirects,
complete user lifecycle across REST APIs and HTML views, expiry safety
enforcement, consumption stock deduction, alert synchronization, and logout.
"""

from datetime import timedelta
import json

from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone

from core.db.indexes import ensure_indexes
from core.db.mongo_client import close_client, get_client

TEST_DB_NAME = "medisafe_test_db"


@override_settings(MONGODB_DB_NAME=TEST_DB_NAME)
class MediSafeEndToEndTests(SimpleTestCase):
    """Verify the complete user journey from landing page to logout."""

    databases = {"default"}

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        close_client()

    def setUp(self) -> None:
        client = get_client()
        client.drop_database(TEST_DB_NAME)
        ensure_indexes()
        self.client = Client()

    def tearDown(self) -> None:
        client = get_client()
        client.drop_database(TEST_DB_NAME)

    @classmethod
    def tearDownClass(cls) -> None:
        close_client()
        super().tearDownClass()

    def test_public_pages_and_auth_guards(self) -> None:
        # Public pages render 200 OK
        for public_path in ["/", "/register/", "/login/"]:
            resp = self.client.get(public_path)
            self.assertEqual(resp.status_code, 200, f"Failed on {public_path}")

        # Health endpoint responds 200 OK
        health_resp = self.client.get("/api/health/")
        self.assertEqual(health_resp.status_code, 200)

        # Protected HTML pages redirect unauthenticated visitors to /login/
        protected_pages = [
            "/dashboard/",
            "/medicines/",
            "/medicines/add/",
            "/expiry/",
            "/consumption/track/",
            "/consumption/history/",
            "/notifications/",
            "/profile/",
        ]
        for path in protected_pages:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 302, f"Expected redirect on {path}")
            self.assertIn("/login/", resp["Location"])

        # Protected API endpoints return 401 Unauthorized
        api_resp = self.client.get("/api/medicines/")
        self.assertEqual(api_resp.status_code, 401)

    def test_complete_authenticated_lifecycle(self) -> None:
        # 1. Register new user
        reg_resp = self.client.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "full_name": "E2E Tester",
                    "username": "e2e_tester",
                    "email": "e2e@example.com",
                    "password": "Password123",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(reg_resp.status_code, 201)

        # 2. Add Safe, Critical, and Expired medicines
        today = timezone.localdate()
        safe_resp = self.client.post(
            "/api/medicines/",
            data=json.dumps(
                {
                    "name": "Paracetamol 500mg",
                    "category": "Tablet",
                    "quantity": 20,
                    "unit": "Tablets",
                    "daily_dose": 2,
                    "expiry_date": (today + timedelta(days=120)).isoformat(),
                    "batch_number": "BN-SAFE-01",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(safe_resp.status_code, 201)
        safe_med = safe_resp.json()["medicine"]

        expired_resp = self.client.post(
            "/api/medicines/",
            data=json.dumps(
                {
                    "name": "Old Cough Syrup",
                    "category": "Syrup",
                    "quantity": 100,
                    "unit": "ml",
                    "expiry_date": (today - timedelta(days=5)).isoformat(),
                    "batch_number": "BN-EXP-99",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(expired_resp.status_code, 201)
        expired_med = expired_resp.json()["medicine"]

        # 3. Verify all authenticated HTML pages render 200 OK
        authenticated_pages = [
            "/dashboard/",
            "/medicines/",
            "/medicines/add/",
            f"/medicines/{safe_med['id']}/",
            f"/medicines/{safe_med['id']}/edit/",
            "/expiry/",
            "/consumption/track/",
            "/consumption/history/",
            "/notifications/",
            "/profile/",
        ]
        for page_path in authenticated_pages:
            page_resp = self.client.get(page_path)
            self.assertEqual(page_resp.status_code, 200, f"Failed rendering {page_path}")

        # 4. Block consumption of expired medicine
        blocked_cons = self.client.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": expired_med["id"],
                    "quantity_consumed": 10,
                    "unit": "ml",
                    "request_token": "tok-e2e-expired-1",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(blocked_cons.status_code, 400)

        # 5. Record valid consumption of usable medicine & verify stock deduction
        valid_cons = self.client.post(
            "/api/consumption/",
            data=json.dumps(
                {
                    "medicine_id": safe_med["id"],
                    "quantity_consumed": 4,
                    "unit": "Tablets",
                    "notes": "Morning and evening dose",
                    "request_token": "tok-e2e-valid-1",
                }
            ),
            content_type="application/json",
        )
        self.assertIn(valid_cons.status_code, (200, 201))
        self.assertEqual(valid_cons.json()["medicine"]["quantity"], 16)

        # 6. Verify dashboard KPIs & notifications reflect accurate state
        dash_data = self.client.get("/api/dashboard/summary/").json()["dashboard"]
        self.assertEqual(dash_data["kpis"]["total_medicines"], 2)
        self.assertEqual(dash_data["kpis"]["active_medicines"], 1)
        self.assertEqual(dash_data["kpis"]["expired_medicines"], 1)
        self.assertEqual(dash_data["kpis"]["total_available_inventory"], 16)
        self.assertEqual(dash_data["kpis"]["unread_notifications_count"], 1)

        # 7. Logout invalidates session and blocks subsequent dashboard access
        logout_resp = self.client.post("/api/auth/logout/")
        self.assertEqual(logout_resp.status_code, 200)
        post_logout_dash = self.client.get("/dashboard/")
        self.assertEqual(post_logout_dash.status_code, 302)