"""Staff "Delete Farmer" is a soft delete (soft deletes ticket 01, the
owner's rule: nothing a person gave us is ever erased). The Account is
marked deleted (``USERS.deleted_at``) as Accounts already are, and every row
stays; the Farmer can't sign in, and Staff and Buyers no longer see them."""

import os
from unittest import skipUnless

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from businesses.test_orders_v3 import PASSWORD, OrderFlowTestBase
from dashboard.test_accounts_pages import text
from farmers.models import Crop, Farm, FarmerCodeRequest, MarketplaceListing
from shared.models import AuditLog, PhoneNumber, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class StaffDeleteFarmerTests(OrderFlowTestBase):
    def setUp(self):
        super().setUp()
        self.staff = get_user_model().objects.create_superuser(
            username="soft_delete_staff", password="LocalStaff!482"
        )
        self.client.force_login(self.staff)
        self.phone = PhoneNumber.objects.create(
            user=self.farmer, mobile_number="09170000001"
        )
        self.code_request = FarmerCodeRequest.objects.create(user=self.farmer)
        self.page = f"/dashboard/farmers/{self.farmer.pk}/"

    def delete(self):
        return self.client.post(
            f"/dashboard/farmers/delete/{self.farmer.pk}/",
            {"confirm_name": self.farmer.username},
        )

    def test_the_answer_is_unchanged(self):
        self.assertRedirects(
            self.delete(), "/dashboard/farmers/", fetch_redirect_response=False
        )

    def test_the_account_is_marked_deleted_and_every_row_is_kept(self):
        self.delete()
        farmer = User.objects.get(pk=self.farmer.pk)
        self.assertIsNotNone(farmer.deleted_at)
        self.assertEqual(farmer.username, "v3_farmer")
        self.assertTrue(PhoneNumber.objects.filter(pk=self.phone.pk).exists())
        self.assertTrue(
            FarmerCodeRequest.objects.filter(pk=self.code_request.pk).exists()
        )
        self.assertEqual(Farm.objects.get(pk=self.crop.farm_id).user_id, farmer.pk)
        self.assertTrue(Crop.objects.filter(pk=self.crop.pk).exists())
        self.assertTrue(MarketplaceListing.objects.filter(pk=self.listing.pk).exists())

    def test_the_staff_audit_entry_stays(self):
        self.delete()
        entry = AuditLog.objects.get(action_type="DELETE", target_table="USERS")
        self.assertEqual(entry.target_id, self.farmer.pk)
        self.assertIn("09170000001", entry.old_values)

    def test_the_farmer_can_no_longer_sign_in(self):
        self.delete()
        self.assertEqual(self.farmer_api.get("/api/farmers/me/").status_code, 401)
        login = APIClient().post(
            "/api/farmers/login/",
            {"username": "v3_farmer", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(login.status_code, 401)
        self.assertEqual(login.data, {"detail": "Invalid username or password."})

    def test_staff_no_longer_see_the_farmer(self):
        self.delete()
        listed = self.client.get("/dashboard/farmers/")
        self.assertNotIn(self.farmer.pk, [row["id"] for row in listed.context["rows"]])
        self.assertEqual(self.client.get(self.page).status_code, 404)
        self.assertEqual(self.delete().status_code, 404)

    def test_buyers_no_longer_see_the_farmer(self):
        self.assertTrue(self.buyer_api.get("/api/businesses/listings/").data)
        self.delete()
        for url in ("/api/businesses/listings/", "/api/businesses/v3/listings/"):
            with self.subTest(url=url):
                listed = self.buyer_api.get(url).data
                self.assertNotIn(
                    self.listing.pk, [item["listing_id"] for item in listed]
                )
        profile = self.buyer_api.get(f"/api/businesses/farmers/{self.farmer.pk}/")
        self.assertEqual(profile.status_code, 404)
        proposed = self.propose()
        self.assertEqual(proposed.status_code, 400)
        self.assertEqual(proposed.data["listing_id"], ["Listing is not available."])

    def test_the_page_says_the_farmer_is_deleted_not_erased(self):
        html = self.client.get(self.page).content.decode()
        zone = html.split('class="staff-danger-zone"')[1].split("</section>")[0]
        words = " ".join(text(type("Page", (), {"content": zone.encode()})).split())
        self.assertIn("Delete this Farmer", words)
        self.assertIn("Marks the Account deleted", words)
        self.assertIn("Nothing is erased", words)
        for erased in ("for good", "Removes the Account", "permanent"):
            self.assertNotIn(erased, words)
