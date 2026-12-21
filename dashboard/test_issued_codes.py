"""Seeing an issued Verification Code again (capstone ticket 45, ADR 0011):
a code is kept encrypted while it works and the copy is wiped the moment it
stops working: redeemed, expired, replaced, or verified by hand."""

from datetime import timedelta
from io import StringIO

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from farmers.models import FarmerCodeRequest
from farmers.verification import VALID, verify_farmer_code
from farmers.workflows import (
    issue_farmer_code,
    manually_verify_farmer,
    mark_farmer_code_mailed,
    review_farmer_code_request,
)
from shared import code_requests
from shared.code_workflows import (
    issue_account_code,
    mark_account_code_mailed,
    review_account_code_request,
    verify_account_code,
)
from shared.models import AccountCodeRequest, Address, PhoneNumber, User
from shared.registration import resolve_enum_order_id

KEY = Fernet.generate_key().decode()
FARMER_PHONE = "+639171110045"
BUYER_PHONE = "+639171110046"


def stored_copy(user):
    return User.objects.values_list("verification_code_copy", flat=True).get(pk=user.pk)


@override_settings(CODE_ENCRYPTION_KEY=KEY)
class IssuedCodeCopyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_superuser(
            username="code_copy_staff", password="unused"
        )

    def setUp(self):
        home = Address.objects.create(
            street_address="12 Mabini Street",
            barangay="San Jose",
            municipality_city="Baler",
            province="Aurora",
            postal_code="3200",
        )
        self.farmer = User.objects.create(
            username="copy_farmer",
            first_name="Juan",
            last_name="Dela Cruz",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=0,
            personal_address=home,
        )
        PhoneNumber.objects.create(user=self.farmer, mobile_number=FARMER_PHONE)
        self.farmer_request = FarmerCodeRequest.objects.create(
            user=self.farmer, purpose=FarmerCodeRequest.Purpose.VERIFICATION
        )
        review_farmer_code_request(self.farmer_request.pk, self.staff, "approve")

    def issue_farmer(self, reissue=False):
        _, code, _ = issue_farmer_code(
            self.farmer_request.pk, self.staff, reissue=reissue
        )
        self.farmer_request.refresh_from_db()
        return code

    def test_an_issued_code_is_kept_encrypted_and_can_be_shown_again(self):
        code = self.issue_farmer()
        copy = stored_copy(self.farmer)
        self.assertTrue(copy)
        self.assertNotIn(code, copy)
        self.assertEqual(code_requests.code_for(self.farmer_request), code)
        self.assertTrue(code_requests.can_show_again(self.farmer_request))
        mark_farmer_code_mailed(self.farmer_request.pk, self.staff)
        self.farmer_request.refresh_from_db()
        self.assertEqual(code_requests.code_for(self.farmer_request), code)

    def test_a_redeemed_code_is_wiped(self):
        code = self.issue_farmer()
        mark_farmer_code_mailed(self.farmer_request.pk, self.staff)
        outcome, _ = verify_farmer_code(FARMER_PHONE, code)
        self.assertEqual(outcome, VALID)
        self.assertIsNone(stored_copy(self.farmer))
        self.farmer_request.refresh_from_db()
        self.assertIsNone(code_requests.code_for(self.farmer_request))
        self.assertFalse(code_requests.can_show_again(self.farmer_request))

    def test_a_reissued_code_replaces_the_old_one(self):
        old = self.issue_farmer()
        new = self.issue_farmer(reissue=True)
        self.assertNotEqual(old, new)
        self.assertEqual(code_requests.code_for(self.farmer_request), new)

    def test_an_expired_code_is_never_shown_and_its_copy_is_wiped(self):
        self.issue_farmer()
        past = timezone.now() - timedelta(minutes=1)
        User.objects.filter(pk=self.farmer.pk).update(verification_code_expires_at=past)
        FarmerCodeRequest.objects.filter(pk=self.farmer_request.pk).update(
            code_expires_at=past
        )
        self.farmer_request.refresh_from_db()
        self.assertFalse(code_requests.can_show_again(self.farmer_request))
        self.assertIsNone(code_requests.code_for(self.farmer_request))
        self.assertIsNone(stored_copy(self.farmer))

    def test_the_daily_sweep_wipes_expired_copies(self):
        self.issue_farmer()
        User.objects.filter(pk=self.farmer.pk).update(
            verification_code_expires_at=timezone.now() - timedelta(minutes=1)
        )
        call_command("run_daily_maintenance", stdout=StringIO(), stderr=StringIO())
        self.assertIsNone(stored_copy(self.farmer))

    def test_verifying_by_hand_wipes_the_copy(self):
        self.issue_farmer()
        manually_verify_farmer(self.farmer.pk, self.staff, "No mail service")
        self.assertIsNone(stored_copy(self.farmer))

    def test_a_copy_that_no_longer_matches_the_code_is_not_shown(self):
        self.issue_farmer()
        User.objects.filter(pk=self.farmer.pk).update(verification_code="changed")
        self.assertIsNone(code_requests.code_for(self.farmer_request))

    def test_an_older_request_of_the_same_account_shows_nothing(self):
        self.issue_farmer()
        older = FarmerCodeRequest.objects.create(
            user=self.farmer,
            purpose=FarmerCodeRequest.Purpose.VERIFICATION,
            status=FarmerCodeRequest.Status.MAILED,
            code_issued_at=timezone.now() - timedelta(days=20),
            code_expires_at=timezone.now() + timedelta(days=1),
        )
        self.assertFalse(code_requests.can_show_again(older))
        self.assertIsNone(code_requests.code_for(older))

    def test_without_a_key_nothing_is_kept(self):
        with override_settings(CODE_ENCRYPTION_KEY=""):
            self.issue_farmer()
            self.assertIsNone(stored_copy(self.farmer))
            self.assertFalse(code_requests.can_show_again(self.farmer_request))
            self.assertIsNone(code_requests.code_for(self.farmer_request))

    def test_an_account_code_is_kept_until_redeemed(self):
        buyer = User.objects.create(
            username="copy_buyer",
            first_name="Maria",
            last_name="Santos",
            role=resolve_enum_order_id("role", "Bulk_Buyer"),
            is_verified=0,
        )
        PhoneNumber.objects.create(user=buyer, mobile_number=BUYER_PHONE)
        code_request = AccountCodeRequest.objects.create(user=buyer, kind="businesses")
        review_account_code_request(code_request.pk, self.staff, "approve")
        _, code, _ = issue_account_code(code_request.pk, self.staff)
        code_request.refresh_from_db()
        self.assertNotIn(code, stored_copy(buyer))
        self.assertEqual(code_requests.code_for(code_request), code)
        mark_account_code_mailed(code_request.pk, self.staff)
        self.assertTrue(verify_account_code(BUYER_PHONE, code, "businesses"))
        code_request.refresh_from_db()
        self.assertIsNone(stored_copy(buyer))
        self.assertIsNone(code_requests.code_for(code_request))


class EnvelopeAddressTests(SimpleTestCase):
    """The recipient block reads cleanly whatever is left blank: house
    number and street are optional at registration."""

    def test_no_house_number_or_street(self):
        for street in (None, "", "   "):
            with self.subTest(street=street):
                address = Address(
                    street_address=street,
                    barangay="San Jose",
                    municipality_city="Baler",
                    province="Aurora",
                    postal_code="3200",
                )
                self.assertEqual(
                    code_requests.address_lines(address),
                    ("San Jose, Baler", "Aurora 3200"),
                )

    def test_other_blank_parts_leave_no_stray_commas(self):
        address = Address(
            street_address="12 Mabini Street",
            barangay=" ",
            municipality_city="Baler",
            province=None,
            postal_code="3200",
            country="Philippines",
        )
        self.assertEqual(
            code_requests.address_lines(address),
            ("12 Mabini Street", "Baler", "3200"),
        )
        self.assertEqual(code_requests.address_lines(None), ())
