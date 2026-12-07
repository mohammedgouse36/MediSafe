"""
Automated tests for Phase 4: Medicine Inventory Management.
Covers CRUD operations, input validation, search, category/stock filtering,
sorting by expiry date and name, and strict user-specific access isolation.
"""

import json

from django.test import Client, SimpleTestCase, override_settings

from core.db.indexes import ensure_indexes
from core.db.mongo_client import close_client, get_client

TEST_DB_NAME = "medisafe_test_db"


@override_settings(MONGODB_DB_NAME=TEST_DB_NAME)
class MedicineInventoryTests(SimpleTestCase):
    """Verify full CRUD, validation, search/filter/sort, and multi-user isolation."""

    databases = {"default"}

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        close_client()

    def setUp(self) -> None:
        client = get_client()
        client.drop_database(TEST_DB_NAME)
        ensure_indexes()

        # Register and authenticate primary user (User A)
        self.client_a = Client()
        self.client_a.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "user_a",
                    "email": "usera@example.com",
                    "password": "Password123",
                }
            ),
            content_type="application/json",
        )

        # Register and authenticate secondary user (User B)
        self.client_b = Client()
        self.client_b.post(
            "/api/auth/register/",
            data=json.dumps(
                {
                    "username": "user_b",
                    "email": "userb@example.com",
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

    def _create_med(self, client: Client, overrides: dict | None = None):
        payload = {
            "name": "Paracetamol 500mg",
            "category": "Tablet",
            "quantity": 20,
            "unit": "Tablets",
            "daily_dose": 2,
            "purchase_date": "2026-11-01",
            "expiry_date": "2027-06-30",
            "batch_number": "BATCH-001",
            "description": "Fever and mild pain relief",
        }
        if overrides:
            payload.update(overrides)
        return client.post(
            "/api/medicines/",
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_add_and_view_medicine(self) -> None:
        create_resp = self._create_med(self.client_a)
        self.assertEqual(create_resp.status_code, 201)
        body = create_resp.json()
        self.assertTrue(body["success"])
        med = body["medicine"]
        self.assertEqual(med["name"], "Paracetamol 500mg")
        self.assertEqual(med["quantity"], 20)

        # Retrieve single medicine detail
        detail_resp = self.client_a.get(f"/api/medicines/{med['id']}/")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()["medicine"]["batch_number"], "BATCH-001")

    def test_medicine_validation_rules(self) -> None:
        # Missing name & negative quantity
        bad_resp = self._create_med(
            self.client_a,
            {"name": "", "quantity": -5, "category": "InvalidCategory"},
        )
        self.assertEqual(bad_resp.status_code, 400)
        details = bad_resp.json()["details"]
        self.assertIn("name", details)
        self.assertIn("quantity", details)
        self.assertIn("category", details)

        # Expiry date earlier than purchase date
        date_err_resp = self._create_med(
            self.client_a,
            {"purchase_date": "2026-12-10", "expiry_date": "2026-11-01"},
        )
        self.assertEqual(date_err_resp.status_code, 400)
        self.assertIn("expiry_date", date_err_resp.json()["details"])

    def test_update_and_delete_medicine(self) -> None:
        med_id = self._create_med(self.client_a).json()["medicine"]["id"]

        # Partial update via PATCH
        patch_resp = self.client_a.patch(
            f"/api/medicines/{med_id}/",
            data=json.dumps({"quantity": 12, "batch_number": "BATCH-UPDATED"}),
            content_type="application/json",
        )
        self.assertEqual(patch_resp.status_code, 200)
        updated = patch_resp.json()["medicine"]
        self.assertEqual(updated["quantity"], 12)
        self.assertEqual(updated["batch_number"], "BATCH-UPDATED")

        # Delete medicine
        del_resp = self.client_a.delete(f"/api/medicines/{med_id}/")
        self.assertEqual(del_resp.status_code, 200)

        # Confirm 404 after deletion
        after_del = self.client_a.get(f"/api/medicines/{med_id}/")
        self.assertEqual(after_del.status_code, 404)

    def test_search_filter_and_sort_medicines(self) -> None:
        self._create_med(
            self.client_a,
            {
                "name": "Zyrtec 10mg",
                "category": "Tablet",
                "quantity": 15,
                "expiry_date": "2027-09-01",
            },
        )
        self._create_med(
            self.client_a,
            {
                "name": "Amoxicillin Syrup",
                "category": "Syrup",
                "quantity": 3,
                "unit": "Bottles",
                "expiry_date": "2027-01-15",
            },
        )
        self._create_med(
            self.client_a,
            {
                "name": "Vitamin D3 Capsules",
                "category": "Capsule",
                "quantity": 0,
                "unit": "Capsules",
                "expiry_date": "2027-04-20",
            },
        )

        # 1. Search by partial name (case-insensitive)
        search_resp = self.client_a.get("/api/medicines/?q=amox")
        self.assertEqual(search_resp.status_code, 200)
        self.assertEqual(search_resp.json()["count"], 1)
        self.assertEqual(
            search_resp.json()["medicines"][0]["name"], "Amoxicillin Syrup"
        )

        # 2. Filter by category
        cat_resp = self.client_a.get("/api/medicines/?category=Capsule")
        self.assertEqual(cat_resp.json()["count"], 1)
        self.assertEqual(
            cat_resp.json()["medicines"][0]["name"], "Vitamin D3 Capsules"
        )

        # 3. Filter by stock availability (low_stock vs out_of_stock)
        low_resp = self.client_a.get("/api/medicines/?stock=low_stock")
        self.assertEqual(low_resp.json()["count"], 1)
        self.assertEqual(
            low_resp.json()["medicines"][0]["name"], "Amoxicillin Syrup"
        )

        out_resp = self.client_a.get("/api/medicines/?stock=out_of_stock")
        self.assertEqual(out_resp.json()["count"], 1)
        self.assertEqual(
            out_resp.json()["medicines"][0]["name"], "Vitamin D3 Capsules"
        )

        # 4. Sort by expiry_date ascending (earliest expiry first)
        sort_exp = self.client_a.get("/api/medicines/?sort_by=expiry_date&order=asc")
        names_by_exp = [m["name"] for m in sort_exp.json()["medicines"]]
        self.assertEqual(
            names_by_exp,
            ["Amoxicillin Syrup", "Vitamin D3 Capsules", "Zyrtec 10mg"],
        )

        # 5. Sort by name ascending
        sort_name = self.client_a.get("/api/medicines/?sort_by=name&order=asc")
        names_alpha = [m["name"] for m in sort_name.json()["medicines"]]
        self.assertEqual(
            names_alpha,
            ["Amoxicillin Syrup", "Vitamin D3 Capsules", "Zyrtec 10mg"],
        )

    def test_user_specific_inventory_isolation(self) -> None:
        # User A adds a medicine
        med_id = self._create_med(self.client_a).json()["medicine"]["id"]

        # User B's list endpoint must return 0 medicines
        b_list = self.client_b.get("/api/medicines/")
        self.assertEqual(b_list.status_code, 200)
        self.assertEqual(b_list.json()["count"], 0)

        # User B attempting to view, update, or delete User A's medicine must get 403 Forbidden
        self.assertEqual(
            self.client_b.get(f"/api/medicines/{med_id}/").status_code, 403
        )
        self.assertEqual(
            self.client_b.put(
                f"/api/medicines/{med_id}/",
                data=json.dumps({"quantity": 999}),
                content_type="application/json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client_b.delete(f"/api/medicines/{med_id}/").status_code, 403
        )

        # Unauthenticated client must get 401 Unauthorized
        anon = Client()
        self.assertEqual(anon.get("/api/medicines/").status_code, 401)