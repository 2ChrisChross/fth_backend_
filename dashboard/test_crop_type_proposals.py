"""Staff decide Proposed Crop Types (capstone ticket 43) on the Crop types
page: approve (with its shelf life), reject with a reason, or match to an
existing Crop Type. Each decision is audited and the Farmer is told."""

import os
from decimal import Decimal
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.test import TestCase, override_settings

from dashboard.test_needs_attention import staff_user
from dashboard.test_produce_pages import CROP_TYPES, audit, signed_in
from farmers.models import Crop, CropAlias, CropType, Farm
from farmers.test_crop_types import without_seeded_crop_types
from shared import fake_sms
from shared.models import Address, Notification, PhoneNumber, SmsSetting, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


def farmer(username, first_name="Ana", last_name="Reyes"):
    user = User.objects.create(
        username=username,
        password_hash=make_password("unused"),
        role=resolve_enum_order_id("role", "Farmer"),
        is_verified=1,
        first_name=first_name,
        last_name=last_name,
    )
    farm = Farm.objects.create(
        user=user,
        address=Address.objects.create(street_address="Sitio Malinis"),
        farm_size_hectares=Decimal("1"),
    )
    return user, farm


def proposal(by, name="Kamote Tops", category="vegetable"):
    return CropType.objects.create(
        crop_name=name,
        proposed_name=name,
        category=category,
        proposal_status=CropType.Proposal.WAITING,
        proposed_by=by,
    )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ProposalQueueTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        without_seeded_crop_types()
        self.staff = staff_user("proposal_clerk", "farmers.manage_crop_types")
        self.page = signed_in(self.staff)
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.farmer, self.farm = farmer("queue_farmer")
        self.proposed = proposal(self.farmer)
        Crop.objects.create(farm=self.farm, crop_type=self.proposed)
        Crop.objects.create(farm=self.farm, crop_type=self.proposed)

    def test_staff_see_each_waiting_proposal_with_its_proposer_and_crops(self):
        page = self.page.get(CROP_TYPES)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "1 proposed crop type waits for you")
        queue = page.context["proposals"]
        self.assertEqual([row.pk for row in queue], [self.proposed.pk])
        self.assertEqual(queue[0].proposer_name, "Ana Reyes")
        self.assertEqual(queue[0].crop_count, 2)
        self.assertContains(page, "Kamote Tops")
        self.assertContains(page, "Ana Reyes")
        self.assertContains(page, "2 Crops")

    def test_the_crop_types_staff_manage_leave_out_proposals(self):
        page = self.page.get(CROP_TYPES)
        self.assertEqual([row.pk for row in page.context["rows"]], [self.tomato.pk])
        rejected = proposal(self.farmer, "Saluyot Tops")
        CropType.objects.filter(pk=rejected.pk).update(
            proposal_status=CropType.Proposal.REJECTED
        )
        page = self.page.get(CROP_TYPES)
        self.assertEqual([row.pk for row in page.context["rows"]], [self.tomato.pk])
        self.assertEqual(
            [row.pk for row in page.context["proposals"]], [self.proposed.pk]
        )

    def test_a_proposal_is_not_edited_through_the_crop_type_form(self):
        page = self.page.post(
            CROP_TYPES,
            {
                "crop_type_id": self.proposed.pk,
                "crop_name": "Kamote Tops",
                "category": "vegetable",
            },
            follow=True,
        )
        self.assertContains(page, "That crop type no longer exists.")
        self.proposed.refresh_from_db()
        self.assertEqual(self.proposed.proposal_status, "waiting")

    def test_staff_without_the_permission_cannot_decide(self):
        other = signed_in(staff_user("orders_only", "businesses.manage_orders"))
        response = other.post(
            CROP_TYPES,
            {"proposal_action": "reject", "crop_type_id": self.proposed.pk},
        )
        self.assertEqual(response.status_code, 403)
        self.proposed.refresh_from_db()
        self.assertEqual(self.proposed.proposal_status, "waiting")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DecisionTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        without_seeded_crop_types()
        self.staff = staff_user("decision_clerk", "farmers.manage_crop_types")
        self.page = signed_in(self.staff)
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.farmer, self.farm = farmer("deciding_farmer")
        self.proposed = proposal(self.farmer, "Kamatis Cherry")
        self.crop = Crop.objects.create(farm=self.farm, crop_type=self.proposed)

    def decide(self, action, **fields):
        return self.page.post(
            CROP_TYPES,
            {"proposal_action": action, "crop_type_id": self.proposed.pk, **fields},
            follow=True,
        )

    def notification(self):
        return Notification.objects.filter(user=self.farmer).order_by("-pk").first()

    def test_approving_makes_it_an_ordinary_crop_type_and_is_audited(self):
        page = self.decide(
            "approve",
            crop_name=" Cherry  Tomato ",
            category="vegetable",
            base_shelf_life_days="6",
        )
        self.assertContains(page, "Cherry Tomato approved.")
        self.proposed.refresh_from_db()
        self.assertEqual(self.proposed.proposal_status, "approved")
        self.assertEqual(self.proposed.crop_name, "Cherry Tomato")
        self.assertEqual(self.proposed.proposed_name, "Kamatis Cherry")
        self.assertEqual(self.proposed.base_shelf_life_days, 6)
        self.assertEqual(self.proposed.decided_by, self.staff)
        self.assertIsNotNone(self.proposed.decided_at)
        old, new = audit("CROP_TYPE_APPROVED")
        self.assertEqual(
            old,
            {
                "crop_name": "Kamatis Cherry",
                "category": "vegetable",
                "base_shelf_life_days": None,
                "proposal_status": "waiting",
            },
        )
        self.assertEqual(
            new,
            {
                "crop_name": "Cherry Tomato",
                "category": "vegetable",
                "base_shelf_life_days": 6,
                "proposal_status": "approved",
            },
        )
        told = self.notification()
        self.assertEqual(told.kind, "crop_type.approved")
        self.assertEqual(told.title, "Cherry Tomato is approved")
        self.assertEqual(told.data, {"crop_type_id": self.proposed.pk})
        page = self.page.get(CROP_TYPES)
        self.assertIn(self.proposed.pk, [row.pk for row in page.context["rows"]])

    def test_the_approve_form_shows_the_suggested_shelf_life(self):
        mango = proposal(self.farmer, "Mango", "fruit")
        page = self.page.get(CROP_TYPES, {"decide": mango.pk})
        self.assertContains(page, 'name="proposal_action" value="approve"')
        self.assertContains(page, "Shelf life suggestion for Mango")
        self.assertIsNotNone(page.context["deciding"].shelf_life_suggestion)

    def test_approving_a_name_another_crop_type_has_is_refused(self):
        CropAlias.objects.create(alias="cherry tomato", crop_type=self.tomato)
        for name, error in (
            ("tomato", "There is already a crop type called tomato: match it"),
            ("Cherry tomato", "“cherry tomato” is a crop name of Tomato: match it"),
        ):
            with self.subTest(name=name):
                page = self.decide("approve", crop_name=name, category="vegetable")
                self.assertContains(page, error)
        self.proposed.refresh_from_db()
        self.assertEqual(self.proposed.proposal_status, "waiting")

    def test_approving_needs_an_active_category(self):
        page = self.decide("approve", crop_name="Kamatis Cherry", category="")
        self.assertContains(page, "Choose an active Produce Category.")
        self.proposed.refresh_from_db()
        self.assertEqual(self.proposed.proposal_status, "waiting")

    def test_rejecting_needs_a_reason_the_farmer_sees(self):
        page = self.decide("reject", reason="  ")
        self.assertContains(page, "Give the Farmer a reason.")
        page = self.decide("reject", reason="Not a fresh produce.")
        self.assertContains(page, "Kamatis Cherry rejected.")
        self.proposed.refresh_from_db()
        self.assertEqual(self.proposed.proposal_status, "rejected")
        self.assertEqual(self.proposed.rejection_reason, "Not a fresh produce.")
        self.crop.refresh_from_db()
        self.assertEqual(self.crop.crop_type_id, self.proposed.pk)
        old, new = audit("CROP_TYPE_REJECTED")
        self.assertEqual(old["proposal_status"], "waiting")
        self.assertEqual(new["proposal_status"], "rejected")
        self.assertEqual(new["rejection_reason"], "Not a fresh produce.")
        told = self.notification()
        self.assertEqual(told.kind, "crop_type.rejected")
        self.assertEqual(told.title, "Kamatis Cherry was not approved")
        self.assertIn("Not a fresh produce.", told.body)

    def test_matching_moves_the_crops_and_adds_a_crop_alias(self):
        page = self.decide("match", matched_to=self.tomato.pk)
        self.assertContains(page, "Kamatis Cherry matched to Tomato.")
        self.crop.refresh_from_db()
        self.assertEqual(self.crop.crop_type_id, self.tomato.pk)
        self.proposed.refresh_from_db()
        self.assertEqual(self.proposed.proposal_status, "matched")
        self.assertEqual(self.proposed.matched_to, self.tomato)
        self.assertEqual(
            list(CropAlias.objects.values_list("alias", "crop_type_id")),
            [("kamatis cherry", self.tomato.pk)],
        )
        _, new = audit("CROP_TYPE_MATCHED")
        self.assertEqual(new["matched_to"], self.tomato.pk)
        self.assertEqual(new["crop_alias"], "kamatis cherry")
        self.assertEqual(new["crops_moved"], 1)
        told = self.notification()
        self.assertEqual(told.kind, "crop_type.matched")
        self.assertEqual(told.title, "Kamatis Cherry is now Tomato")
        page = self.page.get(CROP_TYPES)
        self.assertEqual(list(page.context["proposals"]), [])

    def test_matching_adds_no_alias_that_would_clash(self):
        other_farmer, _ = farmer("other_matcher", "Ben", "Cruz")
        CropAlias.objects.create(alias="kamatis cherry", crop_type=self.tomato)
        self.decide("match", matched_to=self.tomato.pk)
        again = proposal(other_farmer, "Kamatis Cherry")
        self.page.post(
            CROP_TYPES,
            {
                "proposal_action": "match",
                "crop_type_id": again.pk,
                "matched_to": self.tomato.pk,
            },
        )
        self.assertEqual(CropAlias.objects.count(), 1)
        _, new = audit("CROP_TYPE_MATCHED")
        self.assertIsNone(new["crop_alias"])

    def test_a_proposal_is_matched_only_to_an_approved_crop_type(self):
        other = proposal(self.farmer, "Saluyot")
        page = self.decide("match", matched_to=other.pk)
        self.assertContains(page, "Choose the crop type it is.")
        self.proposed.refresh_from_db()
        self.assertEqual(self.proposed.proposal_status, "waiting")

    def test_a_decided_proposal_is_not_decided_again(self):
        self.decide("reject", reason="Not produce.")
        page = self.decide("approve", crop_name="Kamatis Cherry", category="vegetable")
        self.assertContains(page, "Staff already decided on that proposed crop type.")
        self.proposed.refresh_from_db()
        self.assertEqual(self.proposed.proposal_status, "rejected")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OtherStaffPagesTests(TestCase):
    """Ticket 43: the Staff pages that list Crop Types leave proposals out."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        without_seeded_crop_types()
        from django.contrib.auth import get_user_model

        self.page = signed_in(
            get_user_model().objects.create_superuser(
                username="pages_admin", password="LocalStaff!482"
            )
        )
        CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.farmer, _ = farmer("pages_farmer")
        self.proposed = proposal(self.farmer, "Kamote Tops")

    def test_no_crop_type_list_shows_a_proposal(self):
        for url in (
            "/dashboard/crop-names/",
            "/dashboard/reference-prices/",
            "/dashboard/listings/",
            "/dashboard/farmers/",
        ):
            with self.subTest(url=url):
                page = self.page.get(url)
                self.assertEqual(page.status_code, 200)
                self.assertContains(page, "Tomato")
                self.assertNotContains(page, "Kamote Tops")

    def test_a_proposal_has_no_regional_calendar_reference_price_or_crop_name(self):
        calendar = f"/dashboard/crop-types/{self.proposed.pk}/calendar/"
        self.assertEqual(self.page.get(calendar).status_code, 404)
        page = self.page.post(
            "/dashboard/reference-prices/",
            {
                "crop_type_id": self.proposed.pk,
                "low_price_per_kg": "10",
                "high_price_per_kg": "20",
                "market": "Balintawak",
                "observed_on": "2026-12-19",
                "source": "DA",
            },
            follow=True,
        )
        self.assertContains(page, "Choose a crop type.")
        page = self.page.post(
            "/dashboard/crop-names/",
            {"crop_type": self.proposed.pk, "alias": "talbos"},
            follow=True,
        )
        self.assertContains(page, "Choose a crop and type a name.")
        self.assertFalse(CropAlias.objects.exists())


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
@override_settings(
    SMS_PROVIDER="fake",
    NOTIFICATION_CHANNELS=["shared.sms_notifications.SmsChannel"],
)
class DecisionTextTests(TestCase):
    """Ticket 43: an SMS-only Farmer is texted each decision; a Farmer with
    the app hears of it in the app only, unless they turn the kind on."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()
    PHONE = "+639171110431"

    def setUp(self):
        without_seeded_crop_types()
        self.page = signed_in(staff_user("text_clerk", "farmers.manage_crop_types"))
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.farmer, _ = farmer("texted_farmer")
        PhoneNumber.objects.create(
            user=self.farmer, mobile_number=self.PHONE, is_verified=1
        )
        self.setting = SmsSetting.objects.create(
            user=self.farmer, enabled=True, sms_only=True
        )
        fake_sms.clear()

    def decide(self, action, **fields):
        proposed = proposal(self.farmer, "Kamatis Cherry")
        with self.captureOnCommitCallbacks(execute=True):
            self.page.post(
                CROP_TYPES,
                {"proposal_action": action, "crop_type_id": proposed.pk, **fields},
            )
        texts = [sent.text for sent in fake_sms.OUTBOX if sent.phone == self.PHONE]
        fake_sms.clear()
        return texts

    def test_an_sms_only_farmer_is_texted_each_decision(self):
        for action, fields, text in (
            (
                "approve",
                {"crop_name": "Cherry Tomato", "category": "vegetable"},
                "FTH: Staff approved Cherry Tomato as a crop type. List it in the "
                "app or reply LIST Cherry Tomato <kg> <price>",
            ),
            (
                "reject",
                {"reason": "Not fresh produce."},
                "FTH: Staff did not approve the crop type Kamatis Cherry: Not fresh "
                "produce. It can't be listed.",
            ),
            (
                "match",
                {"matched_to": self.tomato.pk},
                "FTH: Your crop type Kamatis Cherry is now Tomato. Your Crops use "
                "it: reply LIST Tomato <kg> <price> to list.",
            ),
        ):
            with self.subTest(action=action):
                CropAlias.objects.all().delete()
                CropType.objects.filter(crop_name__iexact="Cherry Tomato").update(
                    crop_name="Old cherry"
                )
                self.assertEqual(self.decide(action, **fields), [text])
                self.assertLessEqual(len(text), 160)

    def test_a_farmer_with_the_app_is_not_texted_by_default(self):
        SmsSetting.objects.filter(pk=self.setting.pk).update(sms_only=False)
        self.assertEqual(self.decide("reject", reason="Not produce."), [])
