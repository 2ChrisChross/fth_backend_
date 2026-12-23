"""A Farmer's profile for Buyers (mobile-app-asks ticket 03):
``GET /api/businesses/farmers/<farmer_id>/``, over HTTP.

The id is the ``farmer_id`` the marketplace feed sends. The page names the
Farmer (GLOSSARY: Party name), says they are Verified, lists their Farms by
place only, their rating summary and their active Listings, each exactly as
the feed draws it. Never a phone number, email, street, house number, map
pin or GPS coordinates."""

import json
import os
from decimal import Decimal
from unittest import skipUnless

from django.utils import timezone
from rest_framework.renderers import JSONRenderer
from rest_framework.test import APIClient

from businesses.test_orders_v3 import OrderFlowTestBase
from businesses.test_ratings import BUYER_API, FARMER_API, RatingsTestBase
from farmers.models import Crop, CropCalendar, CropType, Farm, MarketplaceListing
from shared.models import Address, EmailAddress, PhoneNumber, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PROFILE = "/api/businesses/farmers/{}/"
FEED = "/api/businesses/v3/listings/"

PHONE = "+639171234567"
EMAIL = "ana.delacruz@example.com"
HOUSE_NUMBER = "4417-B"
STREET = f"{HOUSE_NUMBER} Rizal Street, Purok Malinis"
GPS = "15.1450, 120.5887"
# Keys that would carry contact or street data, anywhere in the body.
PRIVATE_KEYS = (
    "phone",
    "mobile",
    "email",
    "street",
    "house",
    "address",
    "gps",
    "pin",
    "coordinates",
    "latitude",
    "longitude",
)


def keys_of(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from keys_of(item)
    elif isinstance(value, list):
        for item in value:
            yield from keys_of(item)


def body_text(response):
    return JSONRenderer().render(response.data).decode("utf-8")


def place_the_farm(farmer, farm_address):
    """Name the Farmer and their Farm, and give them contact details and a
    street that must never be shown."""
    User.objects.filter(pk=farmer.pk).update(first_name="Ana", last_name="Dela Cruz")
    Address.objects.filter(pk=farm_address.pk).update(
        street_address=STREET,
        barangay="Sto. Rosario",
        municipality_city="Angeles City",
        province="Pampanga",
        postal_code="2009",
        gps_coordinates=GPS,
    )
    Farm.objects.filter(user=farmer).update(farm_name="Dela Cruz Farm")
    PhoneNumber.objects.create(user=farmer, mobile_number=PHONE, is_verified=1)
    EmailAddress.objects.create(user=farmer, email_address=EMAIL)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FarmerProfileTests(OrderFlowTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        place_the_farm(cls.farmer, cls.farm_address)
        # A Farm the Farmer removed, and a Listing taken down: neither shows.
        Farm.objects.create(
            user=cls.farmer,
            farm_name="Old Farm",
            address=Address.objects.create(barangay="Gone", province="Pampanga"),
            deleted_at=timezone.now(),
        )
        MarketplaceListing.objects.create(
            crop=cls.crop,
            calendar=cls.calendar,
            listing_title="Taken down",
            listing_price_per_kg=Decimal("30.00"),
            is_active=0,
        )
        # Another Farmer's Listing stays on their own page.
        farm = Farm.objects.create(
            user=cls.other_farmer,
            farm_name="Other Farm",
            address=Address.objects.create(
                street_address="Elsewhere", gps_coordinates="15.2, 120.6"
            ),
        )
        crop = Crop.objects.create(
            farm=farm,
            crop_type=CropType.objects.create(crop_name="Other eggplant"),
            available_stock_kg=Decimal("50"),
        )
        cls.other_listing = MarketplaceListing.objects.create(
            crop=crop,
            calendar=CropCalendar.objects.create(crop=crop),
            listing_title="Eggplant",
            listing_price_per_kg=Decimal("25.00"),
            is_active=1,
        )

    def profile(self, farmer_id, client=None):
        return (client or self.buyer_api).get(PROFILE.format(farmer_id))

    def feed(self):
        response = self.buyer_api.get(FEED)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def test_the_profile_names_the_farmer_and_lists_farms_and_listings(self):
        response = self.profile(self.farmer.pk)

        self.assertEqual(response.status_code, 200, response.data)
        data = response.data
        self.assertEqual(
            set(data),
            {"farmer_id", "name", "verified", "farms", "farmer_rating", "listings"},
        )
        self.assertEqual(data["farmer_id"], self.farmer.pk)
        self.assertEqual(data["name"], "Ana Dela Cruz")
        self.assertIs(data["verified"], True)
        self.assertEqual(
            data["farms"],
            [
                {
                    "farm_name": "Dela Cruz Farm",
                    "barangay": "Sto. Rosario",
                    "municipality_city": "Angeles City",
                    "province": "Pampanga",
                }
            ],
        )
        self.assertIsNone(data["farmer_rating"])
        self.assertEqual(
            [item["listing_id"] for item in data["listings"]], [self.listing.pk]
        )

    def test_the_id_is_the_farmer_id_the_feed_sends(self):
        sent = {item["farmer_id"] for item in self.feed()}
        self.assertIn(self.farmer.pk, sent)
        for farmer_id in sent:
            with self.subTest(farmer_id=farmer_id):
                self.assertEqual(self.profile(farmer_id).status_code, 200)

    def test_listing_items_equal_the_feeds_items_for_the_same_listings(self):
        feed = {
            item["listing_id"]: item
            for item in self.feed()
            if item["farmer_id"] == self.farmer.pk
        }

        listings = self.profile(self.farmer.pk).data["listings"]

        self.assertEqual(len(listings), len(feed))
        for item in listings:
            self.assertEqual(
                json.dumps(item, default=str),
                json.dumps(feed[item["listing_id"]], default=str),
            )

    def test_no_contact_or_street_data_anywhere_in_the_body(self):
        response = self.profile(self.farmer.pk)
        self.assertEqual(response.status_code, 200, response.data)

        text = body_text(response)
        for value in (PHONE, PHONE[3:], EMAIL, STREET, HOUSE_NUMBER, "Rizal", GPS):
            with self.subTest(value=value):
                self.assertNotIn(value, text)
        for part in GPS.split(", "):
            with self.subTest(gps=part):
                self.assertNotIn(part, text)
                self.assertNotIn(str(float(part)), text)
        for key in keys_of(json.loads(text)):
            with self.subTest(key=key):
                self.assertFalse(any(word in key.lower() for word in PRIVATE_KEYS), key)

    def test_a_farmer_with_no_name_is_named_by_their_farm(self):
        User.objects.filter(pk=self.farmer.pk).update(first_name="", last_name=None)

        self.assertEqual(self.profile(self.farmer.pk).data["name"], "Dela Cruz Farm")

    def test_404_for_an_id_that_is_not_an_active_verified_farmer(self):
        role = resolve_enum_order_id("role", "Farmer")
        unverified = User.objects.create(
            username="pf_unverified", role=role, is_verified=0
        )
        rejected = User.objects.create(username="pf_rejected", role=role, is_verified=2)
        deleted = User.objects.create(
            username="pf_deleted", role=role, is_verified=1, deleted_at=timezone.now()
        )
        for name, farmer_id in (
            ("unverified (or suspended)", unverified.pk),
            ("rejected", rejected.pk),
            ("deleted", deleted.pk),
            ("a Buyer", self.buyer.pk),
            ("no one", 999_999_999),
        ):
            with self.subTest(name):
                response = self.profile(farmer_id)
                self.assertEqual(response.status_code, 404)
                self.assertNotIn("farms", response.data)

    def test_a_farmer_verified_no_longer_is_404(self):
        User.objects.filter(pk=self.farmer.pk).update(is_verified=0)
        self.assertEqual(self.profile(self.farmer.pk).status_code, 404)

    def test_only_a_signed_in_buyer_may_look(self):
        self.assertEqual(self.profile(self.farmer.pk, APIClient()).status_code, 401)
        self.assertEqual(self.profile(self.farmer.pk, self.farmer_api).status_code, 401)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FarmerProfileRatingTests(RatingsTestBase):
    def test_the_rating_summary_is_the_feeds_farmer_rating(self):
        for stars in (5, 4, 3):
            order_id = self.completed_pickup()
            self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=stars)
            self.rate(self.farmer_api, FARMER_API, order_id, "buyer", no_opinion=True)
        feed = self.buyer_api.get(FEED).data[0]["farmer_rating"]
        self.assertEqual(feed["count"], 3)

        response = self.buyer_api.get(PROFILE.format(self.farmer.pk))

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["farmer_rating"], feed)
