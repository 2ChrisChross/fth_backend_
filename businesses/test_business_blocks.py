"""A Block hides a Farmer's Listings from the Buyer (business blocks ticket
01; GLOSSARY: Block).

A live block either way between a Buyer and a Farmer, set from chat, stops
new business between them: the Buyer doesn't see the Farmer's Listings or
profile and can't propose on them, and every answer is exactly the one for
a Listing or Farmer that isn't there. Orders already made carry on. Nothing
about hiding is stored: once neither blocks the other, everything shows on
the next request. Over HTTP, through the chat's own block and unblock.
"""

import os
import uuid
from decimal import Decimal
from unittest import skipUnless

from django.db import connection
from django.test.utils import CaptureQueriesContext

from businesses.test_cancellation import MoneyTestBase
from businesses.test_orders_v3 import give_business
from farmers.models import Crop, CropCalendar, Farm, MarketplaceListing
from payments.models import Payment

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
SECTIONS = {"Farmer": "farmers", "Bulk_Buyer": "businesses", "Mover_Manager": "movers"}


class BlockingMixin:
    """Blocks set and ended through chat, as the apps do."""

    def conversation_url(self, api, section, other):
        response = api.post(
            f"/api/{section}/conversations/", {"recipient_id": other.pk}, format="json"
        )
        self.assertIn(response.status_code, (200, 201), response.data)
        return f"/api/{section}/conversations/{response.data['conversation_id']}/"

    def block(self, api, section, other):
        url = self.conversation_url(api, section, other)
        response = api.post(url + "block/", {}, format="json")
        self.assertEqual(response.status_code, 200, response.data)

    def unblock(self, api, section, other):
        url = self.conversation_url(api, section, other)
        response = api.delete(url + "block/")
        self.assertEqual(response.status_code, 200, response.data)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class BuyerFarmerBlockTests(BlockingMixin, MoneyTestBase):
    """The Farmer has one Listing; the other Farmer has one too. The Buyer
    and the other Buyer each have a Business."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        give_business(cls.other_buyer)
        farm = Farm.objects.create(user=cls.other_farmer, address=cls.farm_address)
        crop = Crop.objects.create(
            farm=farm, crop_type=cls.crop.crop_type, available_stock_kg=Decimal("50")
        )
        cls.other_listing = MarketplaceListing.objects.create(
            crop=crop,
            calendar=CropCalendar.objects.create(
                crop=crop, pickup_address=cls.farm_address
            ),
            listing_title="Other tomatoes",
            listing_price_per_kg=Decimal("30.00"),
            is_active=1,
        )

    def setUp(self):
        super().setUp()
        self.other_buyer_api = self.login("businesses", self.other_buyer)

    # ---- What the Buyer sees and gets ----

    def feeds(self, api=None):
        """The Listing ids on the v1/v2 and v3 feeds, and on the Farmer's
        profile (None when it is 404)."""
        api = api or self.buyer_api
        profile = api.get(f"/api/businesses/farmers/{self.farmer.pk}/")
        return {
            "v1": [
                item["listing_id"] for item in api.get("/api/businesses/listings/").data
            ],
            "v3": [
                item["listing_id"]
                for item in api.get("/api/businesses/v3/listings/").data
            ],
            "profile": [item["listing_id"] for item in profile.data["listings"]]
            if profile.status_code == 200
            else None,
        }

    def answers(self, api=None):
        """{route: (status, body)} for everything a Buyer asks of the
        Farmer's Listing. Proposals are rolled back by their own refusal."""
        api = api or self.buyer_api
        listing = self.listing.pk
        v3 = {
            "listing_id": listing,
            "quantity_kg": "5.00",
            "agreed_price_per_kg": "35.00",
        }
        found = {}
        for name, method, path, body in (
            ("profile", "get", f"farmers/{self.farmer.pk}/", None),
            ("quote", "get", f"v3/listings/{listing}/quote/?quantity_kg=5", None),
            ("v1", "post", "orders/", {"listing_id": listing, "quantity_kg": "1.00"}),
            (
                "v2",
                "post",
                "v2/orders/",
                {
                    "listing_id": listing,
                    "quantity_kg": "1.00",
                    "idempotency_key": str(uuid.uuid4()),
                },
            ),
            ("v3", "post", "v3/orders/", v3 | {"idempotency_key": str(uuid.uuid4())}),
            (
                "batch",
                "post",
                "v3/orders/batch/",
                {
                    "items": [
                        v3 | {"idempotency_key": str(uuid.uuid4())},
                        {
                            "listing_id": self.other_listing.pk,
                            "quantity_kg": "1.00",
                            "agreed_price_per_kg": "30.00",
                            "idempotency_key": str(uuid.uuid4()),
                        },
                    ]
                },
            ),
        ):
            call = getattr(api, method)
            path = f"/api/businesses/{path}"
            response = call(path, body, format="json") if body else call(path)
            found[name] = (response.status_code, response.json())
        return found

    def gone_answers(self):
        """What the Buyer gets when the Listing isn't there: switched off,
        and a Farmer id nobody has."""
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(is_active=0)
        try:
            found = self.answers()
        finally:
            MarketplaceListing.objects.filter(pk=self.listing.pk).update(is_active=1)
        profile = self.buyer_api.get("/api/businesses/farmers/999999/")
        found["profile"] = (profile.status_code, profile.json())
        return found

    def assert_hidden(self, api=None):
        self.assertEqual(
            self.feeds(api),
            {
                "v1": [self.other_listing.pk],
                "v3": [self.other_listing.pk],
                "profile": None,
            },
        )
        self.assertEqual(self.answers(api), self.gone_answers())

    def assert_shown(self, api=None):
        both = [self.listing.pk, self.other_listing.pk]
        self.assertEqual(
            self.feeds(api), {"v1": both, "v3": both, "profile": [self.listing.pk]}
        )

    # ---- The tests ----

    def test_with_no_block_everything_shows(self):
        self.assert_shown()
        answers = self.answers()
        self.assertEqual(answers["profile"][0], 200)
        self.assertEqual(answers["quote"][0], 200)
        self.assertEqual(answers["v1"][0], 201)
        self.assertEqual(answers["v3"][0], 201)

    def test_hidden_answers_are_those_of_a_listing_that_is_not_there(self):
        gone = self.gone_answers()
        self.assertEqual(gone["profile"], (404, {"detail": "Farmer not found."}))
        self.assertEqual(gone["quote"][0], 404)
        for route in ("v1", "v2", "v3"):
            with self.subTest(route=route):
                self.assertEqual(
                    gone[route], (400, {"listing_id": ["Listing is not available."]})
                )
        self.assertEqual(gone["batch"][0], 400)
        self.assertEqual(
            gone["batch"][1]["items"][0],
            {"listing_id": ["Listing is not available."]},
        )

    def test_a_buyer_who_blocked_the_farmer_no_longer_sees_their_listings(self):
        self.block(self.buyer_api, "businesses", self.farmer)
        self.assert_hidden()

    def test_a_farmer_who_blocked_the_buyer_is_hidden_from_them(self):
        self.block(self.farmer_api, "farmers", self.buyer)
        self.assert_hidden()

    def test_another_buyer_is_unaffected(self):
        self.block(self.farmer_api, "farmers", self.buyer)
        self.assert_shown(self.other_buyer_api)
        answers = self.answers(self.other_buyer_api)
        self.assertEqual(answers["profile"][0], 200)
        self.assertEqual(answers["v3"][0], 201)

    def test_another_farmers_listings_still_show(self):
        self.block(self.buyer_api, "businesses", self.farmer)
        response = self.buyer_api.get(
            f"/api/businesses/farmers/{self.other_farmer.pk}/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["listing_id"] for item in response.data["listings"]],
            [self.other_listing.pk],
        )

    def test_unblocking_shows_everything_again_at_once(self):
        self.block(self.buyer_api, "businesses", self.farmer)
        self.assert_hidden()
        self.unblock(self.buyer_api, "businesses", self.farmer)
        self.assert_shown()

    def test_when_both_blocked_both_must_unblock(self):
        self.block(self.buyer_api, "businesses", self.farmer)
        self.block(self.farmer_api, "farmers", self.buyer)
        self.unblock(self.buyer_api, "businesses", self.farmer)
        self.assert_hidden()
        self.unblock(self.farmer_api, "farmers", self.buyer)
        self.assert_shown()

    def test_an_order_made_before_the_block_carries_on(self):
        key = uuid.uuid4()
        order_id = self.propose(quantity="10.00", key=key).data["order_id"]
        self.block(self.farmer_api, "farmers", self.buyer)
        # A retry of the proposal already made still answers with it.
        again = self.propose(quantity="10.00", key=key)
        self.assertEqual((again.status_code, again.data["order_id"]), (200, order_id))
        self.assertEqual(self.accept(order_id).status_code, 200)
        chosen = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(chosen.status_code, 201, chosen.data)
        self.assertEqual(self.plan([order_id]).status_code, 201)
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        self.assertEqual(self.arrive(order_id).status_code, 200)
        paying = self.buyer_api.post(f"/api/businesses/v3/orders/{order_id}/pay/")
        self.assertEqual(paying.status_code, 201, paying.data)
        payment = Payment.objects.get(order_id=order_id)
        self.assertEqual(self.clear(payment).data["outcome"], "paid")
        listed = self.buyer_api.get("/api/businesses/v3/orders/").data
        self.assertEqual([item["order_id"] for item in listed], [order_id])

    def feed_queries(self, path):
        self.buyer_api.get(path)  # warm
        with CaptureQueriesContext(connection) as captured:
            response = self.buyer_api.get(path)
        self.assertEqual(response.status_code, 200)
        return len(captured.captured_queries)

    def test_the_feeds_queries_do_not_grow_with_listings(self):
        self.block(self.farmer_api, "farmers", self.buyer)
        paths = (
            "/api/businesses/listings/",
            "/api/businesses/v3/listings/",
            f"/api/businesses/farmers/{self.other_farmer.pk}/",
        )
        few = {path: self.feed_queries(path) for path in paths}
        for number in range(3):
            for listing in (self.listing, self.other_listing):
                MarketplaceListing.objects.create(
                    crop=listing.crop,
                    calendar=listing.calendar,
                    listing_title=f"More {number}",
                    listing_price_per_kg=Decimal("41.00"),
                    is_active=1,
                )
        many = {path: self.feed_queries(path) for path in paths}
        self.assertEqual(many, few)
