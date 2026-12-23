"""Account rules from the marketplace redesign (tickets 01-03).

01: Verification Codes typed in lowercase or with separators still work.
02: Becoming Verified covers the whole Account, including its emails.
03: Each Account has a phone number no other Account uses.
"""

import os
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from businesses.serializers import BulkBuyerRegistrationSerializer
from farmers.models import FarmerCodeRequest
from farmers.serializers import FarmerRegistrationSerializer
from farmers.workflows import (
    issue_farmer_code,
    mark_farmer_code_mailed,
    review_farmer_code_request,
)
from movers.serializers import MoverRegistrationSerializer
from shared.code_workflows import (
    issue_account_code,
    manually_verify_account,
    mark_account_code_mailed,
    review_account_code_request,
)
from shared.management.commands.audit_data_integrity import shared_phone_numbers
from shared.models import AccountCodeRequest, EmailAddress, PhoneNumber, User
from shared.registration import PHONE_IN_USE_MESSAGE, resolve_enum_order_id
from shared.verification_codes import normalize_code

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


class NormalizeCodeTests(SimpleTestCase):
    def test_typing_differences_are_undone(self):
        for typed in ("abcd2345", "ABCD-2345", " abcd 2345 ", "Ab Cd-23 45"):
            with self.subTest(typed=typed):
                self.assertEqual(normalize_code(typed), "ABCD2345")

    def test_empty_input_stays_empty(self):
        self.assertEqual(normalize_code(None), "")
        self.assertEqual(normalize_code("  "), "")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class AccountRulesTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_superuser(
            username="account_rules_staff", password="LocalStaff!482"
        )

    def make_account(self, username, role, phone, email=None):
        user = User.objects.create(
            username=username,
            role=resolve_enum_order_id("role", role),
            is_verified=0,
        )
        PhoneNumber.objects.create(user=user, mobile_number=phone, is_verified=0)
        if email:
            EmailAddress.objects.create(user=user, email_address=email, is_verified=0)
        return user

    def mailed_account_code(self, user, kind):
        code_request = AccountCodeRequest.objects.create(user=user, kind=kind)
        review_account_code_request(code_request.pk, self.staff, "approve")
        _, code, _ = issue_account_code(code_request.pk, self.staff)
        mark_account_code_mailed(code_request.pk, self.staff)
        return code

    # Ticket 01 ---------------------------------------------------------------

    def test_buyer_and_mover_codes_accept_lowercase_and_separators(self):
        for kind, role, phone in (
            ("businesses", "Bulk_Buyer", "+639170000101"),
            ("movers", "Mover_Manager", "+639170000102"),
        ):
            with self.subTest(kind=kind):
                user = self.make_account(f"lower_{kind}", role, phone, "a@example.com")
                code = self.mailed_account_code(user, kind)
                url = f"/api/{kind}/verify-code/"
                client = APIClient()
                wrong = client.post(
                    url,
                    {"phone_number": phone, "verification_code": "ZZZZ-ZZZZ"},
                    format="json",
                )
                self.assertFalse(wrong.data["valid"])
                typed = f"{code[:4].lower()}-{code[4:].lower()}"
                response = client.post(
                    url,
                    {"phone_number": phone, "verification_code": typed},
                    format="json",
                )
                self.assertTrue(response.data["valid"])
                user.refresh_from_db()
                self.assertEqual(user.is_verified, 1)

    def test_legacy_codes_still_need_an_exact_match(self):
        legacy = User.objects.create(
            username="legacy_exact",
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=0,
            verification_code="LEGACY02",
        )
        PhoneNumber.objects.create(user=legacy, mobile_number="+639170000103")
        client = APIClient()
        url = "/api/businesses/verify-code/"
        payload = {"phone_number": "+639170000103", "verification_code": "legacy02"}
        self.assertFalse(client.post(url, payload, format="json").data["valid"])
        payload["verification_code"] = "LEGACY02"
        self.assertTrue(client.post(url, payload, format="json").data["valid"])

    def test_a_deleted_account_is_not_verified_by_its_legacy_code(self):
        legacy = User.objects.create(
            username="legacy_deleted",
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=0,
            verification_code="LEGACY03",
            deleted_at=timezone.now(),
        )
        PhoneNumber.objects.create(user=legacy, mobile_number="+639170000105")
        response = APIClient().post(
            "/api/businesses/verify-code/",
            {"phone_number": "+639170000105", "verification_code": "LEGACY03"},
            format="json",
        )
        self.assertFalse(response.data["valid"])
        legacy.refresh_from_db()
        self.assertEqual(legacy.is_verified, 0)

    def test_farmer_code_accepts_lowercase_and_spaces(self):
        farmer = self.make_account(
            "lower_farmer", "Farmer", "+639170000104", "farmer@example.com"
        )
        code_request = FarmerCodeRequest.objects.create(
            user=farmer, purpose=FarmerCodeRequest.Purpose.VERIFICATION
        )
        review_farmer_code_request(code_request.pk, self.staff, "approve")
        _, code, _ = issue_farmer_code(code_request.pk, self.staff)
        mark_farmer_code_mailed(code_request.pk, self.staff)
        typed = f" {code[:4].lower()} {code[4:].lower()} "
        response = APIClient().post(
            "/api/farmers/verify-code/",
            {"phone_number": "+639170000104", "verification_code": typed},
            format="json",
        )
        self.assertTrue(response.data["valid"], response.data)
        farmer.refresh_from_db()
        self.assertEqual(farmer.is_verified, 1)
        # Ticket 02: the Account's email is verified with it.
        self.assertEqual(EmailAddress.objects.get(user=farmer).is_verified, 1)

    def test_a_farmers_recovery_code_restores_access(self):
        farmer = self.make_account("recovering_farmer", "Farmer", "+639170000107")
        User.objects.filter(pk=farmer.pk).update(is_verified=1)
        code_request = FarmerCodeRequest.objects.create(
            user=farmer, purpose=FarmerCodeRequest.Purpose.RECOVERY
        )
        review_farmer_code_request(code_request.pk, self.staff, "approve")
        _, code, _ = issue_farmer_code(code_request.pk, self.staff)
        client = APIClient()
        url = "/api/farmers/recover/"
        payload = {"phone_number": "+639170000107", "verification_code": code}
        # Not until Staff have mailed it.
        self.assertEqual(client.post(url, payload, format="json").status_code, 400)
        mark_farmer_code_mailed(code_request.pk, self.staff)
        wrong = {**payload, "verification_code": "ZZZZ-ZZZZ"}
        self.assertEqual(client.post(url, wrong, format="json").status_code, 400)
        response = client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        signed_in = APIClient()
        signed_in.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        self.assertEqual(signed_in.get("/api/farmers/me/").status_code, 200)
        # The code works once.
        self.assertEqual(client.post(url, payload, format="json").status_code, 400)
        code_request.refresh_from_db()
        self.assertEqual(code_request.status, FarmerCodeRequest.Status.COMPLETED)

    # Ticket 02 ---------------------------------------------------------------

    def test_redeeming_a_code_verifies_every_phone_and_email(self):
        user = self.make_account(
            "whole_account", "Bulk_Buyer", "+639170000105", "one@example.com"
        )
        EmailAddress.objects.create(user=user, email_address="two@example.com")
        code = self.mailed_account_code(user, "businesses")
        APIClient().post(
            "/api/businesses/verify-code/",
            {"phone_number": "+639170000105", "verification_code": code},
            format="json",
        )
        self.assertEqual(
            set(
                EmailAddress.objects.filter(user=user).values_list(
                    "is_verified", flat=True
                )
            ),
            {1},
        )
        self.assertEqual(PhoneNumber.objects.get(user=user).is_verified, 1)

    def test_manual_verification_verifies_emails_too(self):
        user = self.make_account(
            "manual_whole", "Mover_Manager", "+639170000106", "m@example.com"
        )
        code_request = AccountCodeRequest.objects.create(user=user, kind="movers")
        manually_verify_account(code_request.pk, self.staff, "Documents checked")
        self.assertEqual(EmailAddress.objects.get(user=user).is_verified, 1)

    # Ticket 03 ---------------------------------------------------------------

    def test_registration_rejects_a_phone_number_in_use(self):
        self.make_account("phone_owner", "Farmer", "+639171234567")
        for serializer_class, field in (
            (BulkBuyerRegistrationSerializer, "phone_number"),
            (MoverRegistrationSerializer, "phone_number"),
            (FarmerRegistrationSerializer, "phonenumber"),
        ):
            with self.subTest(serializer=serializer_class.__name__):
                for spelling in ("0917 123 4567", "+639171234567", "639171234567"):
                    serializer = serializer_class(data={field: spelling})
                    serializer.is_valid()
                    self.assertEqual(
                        [str(e) for e in serializer.errors.get(field, [])],
                        [PHONE_IN_USE_MESSAGE],
                    )
                free = serializer_class(data={field: "09179999999"})
                free.is_valid()
                self.assertNotIn(field, free.errors)

    def test_a_deleted_accounts_number_can_be_reused(self):
        owner = self.make_account("deleted_owner", "Farmer", "+639175550000")
        owner.deleted_at = timezone.now()
        owner.save(update_fields=["deleted_at"])
        serializer = BulkBuyerRegistrationSerializer(
            data={"phone_number": "09175550000"}
        )
        serializer.is_valid()
        self.assertNotIn("phone_number", serializer.errors)

    def test_audit_lists_accounts_that_share_a_number(self):
        first = self.make_account("shared_one", "Farmer", "09176660000")
        second = self.make_account("shared_two", "Bulk_Buyer", "+639176660000")
        self.make_account("not_shared", "Farmer", "+639176660001")
        self.assertIn(sorted([first.pk, second.pk]), shared_phone_numbers())
