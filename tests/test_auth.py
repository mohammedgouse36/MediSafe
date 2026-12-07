"""
Automated tests for Phase 3: User Authentication, Session Management,
Password Hashing, and User-Specific Data Isolation.
"""

import json

from django.conf import settings
from django.test import Client, SimpleTestCase, override_settings

from core.db.indexes import ensure_indexes
from core.db.mongo_client import close_client, get_client, get_users_collection
from core.decorators import assert_resource_owner
from core.exceptions import AuthorizationError

TEST_DB_NAME = "medisafe_test_db"


@override_settings(MONGODB_DB_NAME=TEST_DB_NAME)
class AuthenticationTests(SimpleTestCase):
    """Verify registration, hashing, duplicate prevention, login, logout, and isolation."""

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

    def tearDown(self) -> None:
        client = get_client()
        client.drop_database(TEST_DB_NAME)

    @classmethod
    def tearDownClass(cls) -> None:
        close_client()
        super().tearDownClass()

    def _post_json(self, url: str, payload: dict):
        return self.http.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_successful_registration_and_password_hashing(self) -> None:
        response = self._post_json(
            "/api/auth/register/",
            {
                "username": "rafia_dev",
                "email": "Rafia@Example.com",
                "password": "Password123",
                "full_name": "Rafia",
            },
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["user"]["email"], "rafia@example.com")
        self.assertNotIn("password", body["user"])
        self.assertNotIn("password_hash", body["user"])

        # Inspect raw MongoDB document to confirm password is hashed, never plain text
        raw_doc = get_users_collection().find_one({"email": "rafia@example.com"})
        self.assertIsNotNone(raw_doc)
        assert raw_doc is not None
        self.assertNotEqual(raw_doc["password_hash"], "Password123")
        self.assertTrue(raw_doc["password_hash"].startswith("pbkdf2_sha256$"))

    def test_duplicate_email_and_username_prevention(self) -> None:
        payload = {
            "username": "user_one",
            "email": "duplicate@example.com",
            "password": "Password123",
        }
        first = self._post_json("/api/auth/register/", payload)
        self.assertEqual(first.status_code, 201)

        # Duplicate email
        second = self._post_json(
            "/api/auth/register/",
            {
                "username": "user_two",
                "email": "DUPLICATE@example.com",
                "password": "Password123",
            },
        )
        self.assertEqual(second.status_code, 409)
        self.assertFalse(second.json()["success"])

        # Duplicate username
        third = self._post_json(
            "/api/auth/register/",
            {
                "username": "user_one",
                "email": "unique@example.com",
                "password": "Password123",
            },
        )
        self.assertEqual(third.status_code, 409)
        self.assertFalse(third.json()["success"])

    def test_weak_password_rejected(self) -> None:
        response = self._post_json(
            "/api/auth/register/",
            {
                "username": "shortpass",
                "email": "short@example.com",
                "password": "123",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json()["details"])

    def test_login_session_and_logout_flow(self) -> None:
        self._post_json(
            "/api/auth/register/",
            {
                "username": "med_manager",
                "email": "manager@example.com",
                "password": "Password123",
            },
        )
        # Clear session from registration to test explicit login
        self.http.post("/api/auth/logout/")

        # Unauthorized access before login must fail with 401
        unauth_resp = self.http.get("/api/auth/me/")
        self.assertEqual(unauth_resp.status_code, 401)

        # Login with valid credentials
        login_resp = self._post_json(
            "/api/auth/login/",
            {"email": "manager@example.com", "password": "Password123"},
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertTrue(login_resp.json()["success"])

        # Authenticated session can now fetch /api/auth/me/
        me_resp = self.http.get("/api/auth/me/")
        self.assertEqual(me_resp.status_code, 200)
        self.assertEqual(me_resp.json()["user"]["username"], "med_manager")

        # Logout invalidates session
        logout_resp = self.http.post("/api/auth/logout/")
        self.assertEqual(logout_resp.status_code, 200)

        after_logout_resp = self.http.get("/api/auth/me/")
        self.assertEqual(after_logout_resp.status_code, 401)

    def test_incorrect_password_handling(self) -> None:
        self._post_json(
            "/api/auth/register/",
            {
                "username": "alice",
                "email": "alice@example.com",
                "password": "Password123",
            },
        )
        self.http.post("/api/auth/logout/")

        bad_login = self._post_json(
            "/api/auth/login/",
            {"email": "alice@example.com", "password": "WrongPassword999"},
        )
        self.assertEqual(bad_login.status_code, 401)
        self.assertEqual(bad_login.json()["error"], "Invalid email or password.")

    def test_user_isolation_and_ownership_enforcement(self) -> None:
        client_a = Client()
        client_b = Client()

        reg_a = client_a.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "user_alpha",
                    "email": "alpha@example.com",
                    "password": "Password123",
                }
            ),
            content_type="application/json",
        )
        reg_b = client_b.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "user_beta",
                    "email": "beta@example.com",
                    "password": "Password123",
                }
            ),
            content_type="application/json",
        )

        user_a_id = reg_a.json()["user"]["id"]
        user_b_id = reg_b.json()["user"]["id"]
        self.assertNotEqual(user_a_id, user_b_id)

        # Each client session resolves strictly to its own user record
        self.assertEqual(client_a.get("/api/auth/me/").json()["user"]["id"], user_a_id)
        self.assertEqual(client_b.get("/api/auth/me/").json()["user"]["id"], user_b_id)

        # Ownership guard blocks User A from modifying a document owned by User B
        foreign_medicine = {"user_id": user_b_id, "name": "Paracetamol 500mg"}
        with self.assertRaises(AuthorizationError):
            assert_resource_owner(foreign_medicine, user_a_id)