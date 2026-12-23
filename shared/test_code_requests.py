"""The one Code Request workflow (architecture ticket 11), tested at its
interface: each Staff step, for a Farmer's Code Request and for a Buyer's and
a Mover Manager's, over their two tables."""

from datetime import timedelta

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from farmers.models import (
    FarmerAdminAuditEvent,
    FarmerCodeRequest,
    FarmerDocumentRequest,
)
from shared import code_requests
from shared.code_requests import CodeRequestConflict, CodeRequestValidationError
from shared.models import (
    AccountCodeRequest,
    Address,
    AuditLog,
    Notification,
    PhoneNumber,
    User,
)
from shared.registration import resolve_enum_order_id

KEY = Fernet.generate_key().decode()


class KindTests(SimpleTestCase):
    def test_both_tables_move_through_the_same_statuses(self):
        self.assertEqual(
            FarmerCodeRequest.Status.values, AccountCodeRequest.Status.values
        )
        for status in code_requests.OPEN_STATUSES + code_requests.REISSUABLE_STATUSES:
            self.assertIn(status, FarmerCodeRequest.Status.values)

    def test_kinds_are_found_by_name(self):
        for name in ("farmers", "businesses", "movers"):
            self.assertEqual(code_requests.kind_named(name).name, name)
        self.assertIsNone(code_requests.kind_named("drivers"))
        self.assertIsNone(code_requests.kind_named(None))

    def test_a_request_knows_its_kind(self):
        self.assertIs(
            code_requests.kind_of(FarmerCodeRequest(purpose="recovery")),
            code_requests.FARMERS,
        )
        self.assertIs(
            code_requests.kind_of(AccountCodeRequest(kind="movers")),
            code_requests.MOVERS,
        )
        self.assertEqual(
            code_requests.purpose_of(FarmerCodeRequest(purpose="recovery")),
            "recovery",
        )
        self.assertEqual(
            code_requests.purpose_of(AccountCodeRequest(kind="businesses")),
            "verification",
        )

    def test_codes_live_fourteen_days(self):
        self.assertEqual(code_requests.CODE_LIFETIME, timedelta(days=14))


class StepsMixin:
    """The same tests for each kind; a subclass says how to make its
    Account and request."""

    kind = None
    role = ""
    phone = ""

    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_superuser(
            username=f"steps_staff_{cls.kind.name}", password="unused"
        )

    def setUp(self):
        self.account = User.objects.create(
            username=f"steps_{self.kind.name}",
            first_name="Ana",
            last_name="Reyes",
            role=resolve_enum_order_id("role", self.role),
            is_verified=0,
            personal_address=Address.objects.create(
                street_address="3 Rizal Street",
                municipality_city="Baler",
                province="Aurora",
            ),
        )
        PhoneNumber.objects.create(
            user=self.account, mobile_number=self.phone, is_verified=0
        )
        self.code_request = self.make_request()

    def make_request(self):
        raise NotImplementedError

    def verify_by_hand(self, reason):
        raise NotImplementedError

    def reload(self):
        self.code_request.refresh_from_db()
        self.account.refresh_from_db()

    def audit_actions(self):
        return list(
            AuditLog.objects.filter(
                target_table=self.kind.target_table,
                target_id=self.code_request.pk,
            )
            .order_by("log_id")
            .values_list("action_type", flat=True)
        )

    def notifications(self):
        return list(
            Notification.objects.filter(user=self.account)
            .order_by("notification_id")
            .values_list("kind", flat=True)
        )

    def approve(self):
        code_requests.review(self.kind, self.code_request.pk, self.staff, "approve")

    def issue(self, **options):
        _, code, expires_at = code_requests.issue(
            self.kind, self.code_request.pk, self.staff, **options
        )
        self.reload()
        return code, expires_at

    # Review

    def test_review_approves_and_tells_the_account(self):
        self.approve()
        self.reload()
        self.assertEqual(self.code_request.status, "approved")
        self.assertEqual(self.code_request.reviewed_by, self.staff)
        self.assertEqual(self.audit_actions(), ["CODE_REQUEST_APPROVED"])
        self.assertEqual(self.notifications(), ["account.approved"])

    def test_review_rejects_only_with_a_reason_and_only_once(self):
        with self.assertRaises(CodeRequestValidationError):
            code_requests.review(self.kind, self.code_request.pk, self.staff, "reject")
        with self.assertRaises(CodeRequestValidationError):
            code_requests.review(self.kind, self.code_request.pk, self.staff, "maybe")
        code_requests.review(
            self.kind, self.code_request.pk, self.staff, "reject", " Blurry ID "
        )
        self.reload()
        self.assertEqual(self.code_request.status, "rejected")
        self.assertEqual(self.code_request.review_reason, "Blurry ID")
        self.assertEqual(self.notifications(), ["account.rejected"])
        with self.assertRaisesMessage(
            CodeRequestConflict, "Only pending requests can be reviewed."
        ):
            self.approve()

    def test_a_request_is_found_only_under_its_own_kind(self):
        for other in code_requests.KINDS.values():
            if other is self.kind:
                continue
            with self.assertRaises(other.model.DoesNotExist):
                code_requests.review(other, self.code_request.pk, self.staff, "approve")
        self.reload()
        self.assertEqual(self.code_request.status, "pending_review")

    # Issue

    def test_issue_gives_a_code_kept_as_a_hash_and_an_encrypted_copy(self):
        self.approve()
        code, expires_at = self.issue()
        self.assertEqual(self.code_request.status, "code_issued")
        self.assertEqual(self.code_request.issued_by, self.staff)
        self.assertEqual(
            expires_at - self.code_request.code_issued_at,
            code_requests.CODE_LIFETIME,
        )
        self.assertEqual(self.account.verification_code_expires_at, expires_at)
        self.assertEqual(
            self.account.verification_code_purpose,
            self.kind.purpose_of(self.code_request),
        )
        self.assertTrue(check_password(code, self.account.verification_code))
        self.assertNotIn(code, self.account.verification_code_copy)
        self.assertEqual(code_requests.code_for(self.code_request), code)
        self.assertTrue(code_requests.can_show_again(self.code_request))
        self.assertEqual(self.audit_actions(), ["CODE_REQUEST_APPROVED", "CODE_ISSUED"])

    def test_issue_needs_an_approved_request(self):
        with self.assertRaisesMessage(
            CodeRequestConflict, "Only approved requests can receive a code."
        ):
            self.issue()

    def test_issue_refuses_an_account_already_verified(self):
        self.approve()
        User.objects.filter(pk=self.account.pk).update(is_verified=1)
        with self.assertRaisesMessage(CodeRequestConflict, self.kind.not_eligible):
            self.issue()

    def test_reissue_replaces_the_code(self):
        self.approve()
        with self.assertRaises(CodeRequestConflict):
            self.issue(reissue=True)
        old, _ = self.issue()
        new, _ = self.issue(reissue=True)
        self.assertFalse(check_password(old, self.account.verification_code))
        self.assertTrue(check_password(new, self.account.verification_code))
        self.assertEqual(code_requests.code_for(self.code_request), new)
        self.assertEqual(self.audit_actions()[-1], "CODE_REISSUED")

    # Mark mailed

    def test_mark_mailed_records_the_mailing(self):
        self.approve()
        with self.assertRaisesMessage(
            CodeRequestConflict, "Only issued codes can be marked as mailed."
        ):
            code_requests.mark_mailed(self.kind, self.code_request.pk, self.staff)
        self.issue()
        code_requests.mark_mailed(self.kind, self.code_request.pk, self.staff)
        self.reload()
        self.assertEqual(self.code_request.status, "mailed")
        self.assertEqual(self.code_request.mailed_by, self.staff)
        self.assertEqual(self.audit_actions()[-1], "CODE_MAILED")
        self.assertTrue(code_requests.can_show_again(self.code_request))

    def test_a_code_that_expired_before_mailing_expires_its_request(self):
        self.approve()
        self.issue()
        type(self.code_request).objects.filter(pk=self.code_request.pk).update(
            code_expires_at=timezone.now() - timedelta(minutes=1)
        )
        expired = self.kind.expired_on_mailing
        with self.assertRaisesMessage(CodeRequestConflict, expired):
            code_requests.mark_mailed(self.kind, self.code_request.pk, self.staff)
        self.reload()
        self.assertEqual(self.code_request.status, "expired")
        self.assertEqual(self.audit_actions()[-1], "CODE_EXPIRED")

    # Verify by hand

    def test_verify_by_hand_verifies_the_whole_account(self):
        self.approve()
        self.issue()
        with self.assertRaisesMessage(
            CodeRequestValidationError, "A reason is required for manual verification."
        ):
            self.verify_by_hand("  ")
        self.verify_by_hand(" Seen in person ")
        self.reload()
        self.assertEqual(self.account.is_verified, 1)
        self.assertIsNone(self.account.verification_code)
        self.assertIsNone(self.account.verification_code_copy)
        self.assertEqual(self.code_request.status, "completed")
        self.assertEqual(self.code_request.review_reason, "Seen in person")
        self.assertEqual(PhoneNumber.objects.get(user=self.account).is_verified, 1)
        self.assertIn("account.verified", self.notifications())
        self.assertIsNone(code_requests.code_for(self.code_request))
        with self.assertRaisesMessage(CodeRequestConflict, self.kind.already_verified):
            self.verify_by_hand("Again")

    # The letter

    def test_the_letter_is_for_this_kind_of_account(self):
        self.approve()
        code, expires_at = self.issue()
        letter = code_requests.letter_for(self.code_request, code)
        self.assertEqual(letter.role, self.kind.letter_role)
        self.assertEqual(letter.purpose, self.kind.purpose_of(self.code_request))
        self.assertEqual(letter.code, code)
        self.assertEqual(letter.expires_at, expires_at)
        self.assertEqual(letter.name, "Ana Reyes")
        self.assertEqual(letter.address_lines[0], "3 Rizal Street")


@override_settings(CODE_ENCRYPTION_KEY=KEY)
class FarmerStepsTests(StepsMixin, TestCase):
    kind = code_requests.FARMERS
    role = "Farmer"
    phone = "+639171110411"

    def make_request(self):
        return FarmerCodeRequest.objects.create(
            user=self.account, purpose=FarmerCodeRequest.Purpose.VERIFICATION
        )

    def verify_by_hand(self, reason):
        return code_requests.verify_by_hand(
            self.kind, self.staff, reason, user_id=self.account.pk
        )

    def test_each_step_is_also_in_the_farmers_own_record(self):
        self.approve()
        self.issue()
        code_requests.mark_mailed(self.kind, self.code_request.pk, self.staff)
        self.verify_by_hand("Seen in person")
        self.assertEqual(
            list(
                FarmerAdminAuditEvent.objects.filter(user=self.account)
                .order_by("event_id")
                .values_list("action", flat=True)
            ),
            ["approved", "code_issued", "code_mailed", "manually_verified"],
        )
        self.assertTrue(
            AuditLog.objects.filter(
                action_type="FARMER_MANUALLY_VERIFIED",
                target_table="USERS",
                target_id=self.account.pk,
            ).exists()
        )

    def test_a_recovery_code_is_for_a_verified_farmer(self):
        User.objects.filter(pk=self.account.pk).update(is_verified=1)
        recovery = FarmerCodeRequest.objects.create(
            user=self.account, purpose=FarmerCodeRequest.Purpose.RECOVERY
        )
        code_requests.review(self.kind, recovery.pk, self.staff, "approve")
        _, code, _ = code_requests.issue(self.kind, recovery.pk, self.staff)
        recovery.refresh_from_db()
        self.account.refresh_from_db()
        self.assertEqual(self.account.verification_code_purpose, "recovery")
        self.assertEqual(code_requests.letter_for(recovery, code).purpose, "recovery")

    def test_a_deleted_farmer_gets_no_code(self):
        # Staff "Delete Farmer" marks the Account deleted and keeps its Code
        # Requests (soft deletes ticket 01); no code is issued for them.
        self.approve()
        User.objects.filter(pk=self.account.pk).update(deleted_at=timezone.now())
        with self.assertRaisesMessage(CodeRequestConflict, self.kind.not_eligible):
            self.issue()
        self.reload()
        self.assertIsNone(self.account.verification_code)

    def test_unanswered_document_requests_come_first(self):
        self.approve()
        FarmerDocumentRequest.objects.create(
            user=self.account,
            doc_type=1,
            message="A clearer ID",
            requested_by=self.staff,
        )
        with self.assertRaisesMessage(CodeRequestConflict, "unanswered document"):
            self.issue()
        with self.assertRaisesMessage(CodeRequestConflict, "unanswered document"):
            self.verify_by_hand("Seen in person")


class AccountStepsMixin(StepsMixin):
    def make_request(self):
        return AccountCodeRequest.objects.create(user=self.account, kind=self.kind.name)

    def verify_by_hand(self, reason):
        return code_requests.verify_by_hand(
            self.kind, self.staff, reason, request_id=self.code_request.pk
        )

    def test_verifying_by_hand_is_logged_against_the_request(self):
        self.verify_by_hand("Seen in person")
        self.assertEqual(self.audit_actions(), ["ACCOUNT_MANUALLY_VERIFIED"])
        self.assertFalse(FarmerAdminAuditEvent.objects.exists())

    def test_verifying_by_hand_needs_the_request(self):
        with self.assertRaises(TypeError):
            code_requests.verify_by_hand(
                self.kind, self.staff, "Seen in person", user_id=self.account.pk
            )
        self.reload()
        self.assertEqual(self.account.is_verified, 0)

    def test_a_deleted_account_gets_no_code(self):
        self.approve()
        User.objects.filter(pk=self.account.pk).update(deleted_at=timezone.now())
        with self.assertRaisesMessage(CodeRequestConflict, self.kind.not_eligible):
            self.issue()
        with self.assertRaisesMessage(CodeRequestConflict, self.kind.not_verifiable):
            self.verify_by_hand("Seen in person")


@override_settings(CODE_ENCRYPTION_KEY=KEY)
class BuyerStepsTests(AccountStepsMixin, TestCase):
    kind = code_requests.BUSINESSES
    role = "Bulk_Buyer"
    phone = "+639171110412"


@override_settings(CODE_ENCRYPTION_KEY=KEY)
class MoverManagerStepsTests(AccountStepsMixin, TestCase):
    kind = code_requests.MOVERS
    role = "Mover_Manager"
    phone = "+639171110413"
