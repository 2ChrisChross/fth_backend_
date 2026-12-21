"""The demo world looks like real data on every page."""

import os
from unittest import skipUnless

from django.test import TestCase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DemoWorldTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def test_every_address_names_its_barangay_town_and_province(self):
        from businesses.models import BulkBuyer
        from farmers.models import Farm
        from tools.demo.seed import seed

        seed()

        farm = Farm.objects.get(farm_name="Dela Cruz Farm").address
        buyers = {
            b.business_name: b.address
            for b in BulkBuyer.objects.select_related("address")
        }
        areas = {
            "farm": (farm.barangay, farm.municipality_city, farm.province),
            **{
                name: (a.barangay, a.municipality_city, a.province)
                for name, a in buyers.items()
            },
        }
        # Names as in the Region III localities list used by registration.
        self.assertEqual(
            areas,
            {
                "farm": ("Sapangbato", "City of Angeles", "Pampanga"),
                "Santos Fresh Market": (
                    "Santo Rosario",
                    "City of San Fernando",
                    "Pampanga",
                ),
                "Reyes Grocery": ("Dau", "Mabalacat City", "Pampanga"),
            },
        )

    def test_the_demo_farmer_has_the_phone_number_registration_asks_for(self):
        # Registration requires a phone number, so the Farmer's Profile
        # shows one (UI refresh ticket 09).
        from tools.demo.seed import seed

        seed()

        response = self.client.post(
            "/api/farmers/login/",
            {"username": "demo_farmer", "password": "DemoPass123!"},
            content_type="application/json",
        )
        me = self.client.get(
            "/api/farmers/me/",
            HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}",
        )
        self.assertEqual(me.json()["phone_number"], "+639170000301")

    def test_the_second_demo_buyer_has_a_strike_to_ask_a_review_of(self):
        # UI refresh ticket 20: the Strike screens and Strike Review have
        # something to show.
        from businesses.models import BuyerStrike
        from tools.demo.seed import seed

        seed()

        strike = BuyerStrike.objects.get(buyer__username="demo_buyer2")
        self.assertEqual(strike.reason, BuyerStrike.Reason.LATE_WITHDRAWAL)
        self.assertFalse(
            BuyerStrike.objects.filter(buyer__username="demo_buyer").exists()
        )

    def test_demo_staff_opens_every_staff_page_under_deny_by_default(self):
        # Ops-safety ticket 02: Staff with no group open nothing, so the
        # Staff flows need demo_staff to have every page (it's a superuser).
        from django.contrib.auth import get_user_model

        from dashboard.frame import STAFF_MENU, staff_frame
        from tools.demo.seed import seed

        seed()

        staff = get_user_model().objects.get(username="demo_staff")
        self.assertEqual(len(staff_frame(staff).items), len(STAFF_MENU))

    def test_the_demo_world_never_trips_the_new_commitment_gate(self):
        # Architecture ticket 02 (Q21): every demo account may make each of
        # its New Commitments, so the flows never meet a refusal by accident.
        from businesses.new_commitments import (
            CHANGE_LISTING,
            CHOOSE_DELIVERY,
            CHOOSE_GROUP,
            PLAN_TRIP,
            POST_LISTING,
            PROPOSE_ORDER,
            refusal,
        )
        from shared.models import User
        from tools.demo.seed import seed

        seed()

        commitments = {
            "demo_buyer": (PROPOSE_ORDER,),
            "demo_buyer2": (PROPOSE_ORDER,),
            "demo_farmer": (POST_LISTING, CHANGE_LISTING),
            "demo_mover": (CHOOSE_DELIVERY, CHOOSE_GROUP, PLAN_TRIP),
        }
        for username, theirs in commitments.items():
            user = User.objects.get(username=username)
            for commitment in theirs:
                with self.subTest(username=username, commitment=commitment):
                    self.assertIsNone(refusal(user, commitment))
