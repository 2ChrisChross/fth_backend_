"""Proposed Crop Types over the Farmer API (capstone ticket 43): a Farmer
proposes a name and a Produce Category; only they see it until Staff decide,
they may use it on their own Farm, and it can't be listed until approved."""

import os
from unittest import skipUnless

from django.test import TestCase

from farmers.models import CropAlias, CropType
from farmers.test_crop_types import farmer_client, without_seeded_crop_types

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PROPOSALS = "/api/farmers/crop-types/proposals/"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ProposingTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        without_seeded_crop_types()
        self.api, self.farm = farmer_client("proposing_farmer")
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")

    def propose(self, name, category="vegetable", api=None):
        return (api or self.api).post(
            PROPOSALS, {"crop_name": name, "category": category}, format="json"
        )

    def test_a_proposal_waits_for_staff_and_is_in_the_farmers_list(self):
        created = self.propose("  Kamote   Tops ")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["crop_name"], "Kamote Tops")
        self.assertEqual(created.data["proposed_name"], "Kamote Tops")
        self.assertEqual(created.data["category"], "vegetable")
        self.assertEqual(created.data["category_name"], "Vegetable")
        self.assertEqual(created.data["status"], "waiting")
        self.assertEqual(created.data["rejection_reason"], "")
        self.assertIsNone(created.data["matched_to"])
        self.assertIsNone(created.data["decided_at"])
        listed = self.api.get(PROPOSALS)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(
            [(item["crop_name"], item["status"]) for item in listed.data],
            [("Kamote Tops", "waiting")],
        )

    def test_a_name_that_is_already_a_crop_type_is_refused_with_that_crop_type(self):
        refused = self.propose(" TOMATO ")
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.data["crop_type"]["crop_type_id"], self.tomato.pk)
        self.assertEqual(refused.data["crop_type"]["crop_name"], "Tomato")
        self.assertEqual(
            str(refused.data["detail"]), "Tomato is already a crop type: use it."
        )
        self.assertEqual(CropType.objects.count(), 1)

    def test_a_name_that_is_a_crop_alias_is_refused_with_its_crop_type(self):
        CropAlias.objects.create(alias="kamatis", crop_type=self.tomato)
        refused = self.propose("Kamatis")
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.data["crop_type"]["crop_type_id"], self.tomato.pk)
        self.assertEqual(
            str(refused.data["detail"]), "Kamatis is another name for Tomato: use it."
        )

    def test_another_farmers_waiting_proposal_is_neither_returned_nor_a_clash(self):
        other, _ = farmer_client("other_proposer")
        self.assertEqual(self.propose("Kamote Tops", api=other).status_code, 201)
        created = self.propose("kamote tops")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(len(self.api.get(PROPOSALS).data), 1)

    def test_proposing_the_same_name_again_returns_the_farmers_own_proposal(self):
        first = self.propose("Kamote Tops")
        again = self.propose("KAMOTE TOPS")
        self.assertEqual(again.status_code, 409)
        self.assertEqual(
            again.data["crop_type"]["crop_type_id"], first.data["crop_type_id"]
        )
        self.assertEqual(again.data["crop_type"]["proposal_status"], "waiting")

    def test_at_most_five_proposals_wait_per_farmer(self):
        for number in range(5):
            self.assertEqual(self.propose(f"Crop {number}").status_code, 201)
        refused = self.propose("Crop 5")
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(
            str(refused.data["detail"]),
            "You have 5 crop types waiting for Staff. Propose more once Staff "
            "decide on one.",
        )

    def test_a_blank_or_long_name_or_an_inactive_category_is_refused(self):
        from farmers.models import ProduceCategory

        ProduceCategory.objects.filter(slug="grain").update(retired_at="2026-12-01")
        for name, category, field in (
            ("  ", "vegetable", "crop_name"),
            ("x" * 61, "vegetable", "crop_name"),
            ("Kamote Tops", "livestock", "category"),
            ("Kamote Tops", "grain", "category"),
        ):
            with self.subTest(name=name, category=category):
                refused = self.propose(name, category)
                self.assertEqual(refused.status_code, 400)
                self.assertIn(field, refused.data)
        self.assertEqual(CropType.objects.count(), 1)


def waiting_proposal(api, name="Kamote Tops", category="vegetable"):
    created = api.post(
        PROPOSALS, {"crop_name": name, "category": category}, format="json"
    )
    assert created.status_code == 201, created.data
    return CropType.objects.get(pk=created.data["crop_type_id"])


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OnlyTheProposerSeesItTests(TestCase):
    """Ticket 43: a waiting or rejected one shows to nobody but its proposer."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        without_seeded_crop_types()
        self.api, self.farm = farmer_client("seeing_farmer")
        self.other, _ = farmer_client("not_the_proposer")
        CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.proposed = waiting_proposal(self.api)

    def names(self, api):
        listed = api.get("/api/farmers/crop-types/")
        self.assertEqual(listed.status_code, 200)
        return [(item["crop_name"], item["proposal_status"]) for item in listed.data]

    def test_the_proposer_sees_it_among_crop_types_as_waiting(self):
        self.assertEqual(
            self.names(self.api), [("Kamote Tops", "waiting"), ("Tomato", "approved")]
        )

    def test_other_farmers_do_not_see_it(self):
        self.assertEqual(self.names(self.other), [("Tomato", "approved")])
        for path in ("calendar", "reference-price"):
            with self.subTest(path=path):
                url = f"/api/farmers/crop-types/{self.proposed.pk}/{path}/"
                self.assertEqual(self.other.get(url).status_code, 404)
                self.assertEqual(self.api.get(url).status_code, 200)

    def test_a_rejected_one_is_not_offered_for_new_crops(self):
        CropType.objects.filter(pk=self.proposed.pk).update(
            proposal_status=CropType.Proposal.REJECTED
        )
        self.assertEqual(self.names(self.api), [("Tomato", "approved")])


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FarmUseOnlyTests(TestCase):
    """Ticket 43: the proposer may use a waiting one on their own Farm, but
    the listing endpoints refuse it until Staff approve it."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        without_seeded_crop_types()
        self.api, self.farm = farmer_client("farm_use_farmer")
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")
        self.proposed = waiting_proposal(self.api)

    def add_crop(self, crop_type, api=None, farm=None):
        return (api or self.api).post(
            "/api/farmers/crops/",
            {
                "farm_id": (farm or self.farm).pk,
                "crop_type_id": crop_type.pk,
                "batch_number": "B-1",
            },
            format="json",
        )

    def new_listing(self, **fields):
        return self.api.post(
            "/api/farmers/listings/",
            {
                "title": "Kamote tops",
                "price_per_kg": "40.00",
                "is_active": True,
                **fields,
            },
            format="json",
        )

    def test_the_proposer_adds_a_crop_of_it_to_their_farm(self):
        added = self.add_crop(self.proposed)
        self.assertEqual(added.status_code, 201, added.data)
        self.assertEqual(added.data["crop_type_id"], self.proposed.pk)
        self.assertEqual(added.data["crop_name"], "Kamote Tops")
        self.assertEqual(added.data["farm_id"], self.farm.pk)
        self.assertEqual(added.data["batch_number"], "B-1")
        crops = self.api.get("/api/farmers/crops/").data
        self.assertEqual([crop["crop_id"] for crop in crops], [added.data["crop_id"]])

    def test_another_farmer_cannot_use_it(self):
        other, other_farm = farmer_client("other_farm_user")
        refused = self.add_crop(self.proposed, api=other, farm=other_farm)
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(
            str(refused.data["crop_type_id"][0]), "Choose one of your crop types."
        )

    def test_a_new_listing_of_it_is_refused_until_staff_approve_it(self):
        refused = self.new_listing(
            farm_id=self.farm.pk,
            crop_type_id=self.proposed.pk,
            available_stock_kg="10.00",
        )
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(
            str(refused.data["crop_type_id"][0]),
            "Kamote Tops can't be listed until Staff approve it.",
        )
        crop_id = self.add_crop(self.proposed).data["crop_id"]
        refused = self.new_listing(crop_id=crop_id)
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(
            str(refused.data["crop_id"][0]),
            "Kamote Tops can't be listed until Staff approve it.",
        )

    def test_a_rejected_one_is_never_listed_and_the_crop_can_change_type(self):
        crop_id = self.add_crop(self.proposed).data["crop_id"]
        CropType.objects.filter(pk=self.proposed.pk).update(
            proposal_status=CropType.Proposal.REJECTED
        )
        refused = self.new_listing(crop_id=crop_id)
        self.assertEqual(
            str(refused.data["crop_id"][0]),
            "Kamote Tops can't be listed: Staff did not approve it. Change the "
            "Crop's crop type to list it.",
        )
        changed = self.api.patch(
            f"/api/farmers/crops/{crop_id}/",
            {"crop_type_id": self.tomato.pk},
            format="json",
        )
        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertEqual(changed.data["crop_name"], "Tomato")
        self.assertEqual(self.new_listing(crop_id=crop_id).status_code, 201)

    def test_a_listed_crop_keeps_its_crop_type(self):
        listed = self.new_listing(
            farm_id=self.farm.pk, crop_type_id=self.tomato.pk, available_stock_kg="5"
        )
        refused = self.api.patch(
            f"/api/farmers/crops/{listed.data['crop_id']}/",
            {"crop_type_id": self.proposed.pk},
            format="json",
        )
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(
            str(refused.data["crop_type_id"][0]),
            "A Crop that has been listed keeps its crop type.",
        )

    def test_the_proposer_keeps_a_crop_calendar_for_the_crop(self):
        crop_id = self.add_crop(self.proposed).data["crop_id"]
        url = f"/api/farmers/crops/{crop_id}/calendar/"
        empty = self.api.get(url)
        self.assertEqual(empty.status_code, 200)
        self.assertIsNone(empty.data["calendar_id"])
        saved = self.api.patch(
            url,
            {"planting_start": "2027-01-04", "expected_quantity_kg": "120.00"},
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["planting_start"], "2027-01-04")
        again = self.api.get(url)
        self.assertEqual(again.data["calendar_id"], saved.data["calendar_id"])
        self.assertEqual(again.data["expected_quantity_kg"], "120.00")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DecidedProposalTests(TestCase):
    """Ticket 43: the Farmer sees each proposal's state once Staff decide
    (the decisions through farmers/crop_type_proposals.py directly)."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        without_seeded_crop_types()
        from django.contrib.auth import get_user_model

        self.staff = get_user_model().objects.create_user(
            username="deciding_staff", password="unused", is_staff=True
        )
        self.api, self.farm = farmer_client("decided_farmer")
        self.tomato = CropType.objects.create(crop_name="Tomato", category="vegetable")

    def states(self):
        return {item["proposed_name"]: item for item in self.api.get(PROPOSALS).data}

    def test_the_farmer_sees_approved_rejected_and_matched_proposals(self):
        from farmers import crop_type_proposals as rules

        approved = waiting_proposal(self.api, "Kamote Tops")
        rejected = waiting_proposal(self.api, "Plastic Flowers")
        matched = waiting_proposal(self.api, "Kamatis")
        rules.approve(
            approved.pk,
            self.staff,
            name="Sweet Potato Tops",
            category="vegetable",
            shelf_life_days=3,
        )
        rules.reject(rejected.pk, self.staff, reason="Not produce.")
        rules.match(matched.pk, self.staff, matched_to=self.tomato.pk)
        states = self.states()
        self.assertEqual(states["Kamote Tops"]["status"], "approved")
        self.assertEqual(states["Kamote Tops"]["crop_name"], "Sweet Potato Tops")
        self.assertIsNotNone(states["Kamote Tops"]["decided_at"])
        self.assertEqual(states["Plastic Flowers"]["status"], "rejected")
        self.assertEqual(states["Plastic Flowers"]["rejection_reason"], "Not produce.")
        self.assertEqual(states["Kamatis"]["status"], "matched")
        self.assertEqual(
            states["Kamatis"]["matched_to"],
            {"crop_type_id": self.tomato.pk, "crop_name": "Tomato"},
        )
        # A decided one no longer counts toward the waiting limit, and the
        # matched name now finds Tomato.
        again = self.api.post(
            PROPOSALS, {"crop_name": "kamatis", "category": "vegetable"}, format="json"
        )
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.data["crop_type"]["crop_type_id"], self.tomato.pk)

    def test_an_approved_one_is_seen_and_listed_by_every_farmer(self):
        from farmers import crop_type_proposals as rules

        proposed = waiting_proposal(self.api, "Kamote Tops")
        rules.approve(
            proposed.pk,
            self.staff,
            name="Kamote Tops",
            category="vegetable",
            shelf_life_days=None,
        )
        other, other_farm = farmer_client("every_farmer")
        names = [
            item["crop_name"] for item in other.get("/api/farmers/crop-types/").data
        ]
        self.assertIn("Kamote Tops", names)
        listed = other.post(
            "/api/farmers/listings/",
            {
                "farm_id": other_farm.pk,
                "crop_type_id": proposed.pk,
                "title": "Kamote tops",
                "available_stock_kg": "5",
                "price_per_kg": "30",
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(listed.status_code, 201, listed.data)
