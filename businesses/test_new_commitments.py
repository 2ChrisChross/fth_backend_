"""Architecture ticket 02: one gate for every New Commitment (GLOSSARY).

A Buyer proposing an Order, a Farmer posting a Listing or changing its price
or stock, and a Mover choosing a Delivery or a Consolidation Group or
planning a Trip each ask ``businesses.new_commitments.gate`` inside their own
transaction. It refuses while the person has Ratings Due (``ratings_due``),
and a Buyer's proposal also while a Payment is overdue (``payment_overdue``)
or after an Order was closed Unpaid (``unpaid_block``). Taking a Listing down
and work already under way never ask it.

The HTTP adapter answers as before: 403 ``ratings_pending`` with the Orders to
rate, and 409 with the same messages, now with a ``code``. The SMS adapter's
side is in ``farmers/test_sms_ratings.py``.
"""

import uuid
from decimal import Decimal

from django.utils import timezone

from businesses.models import OrderRequest, OrderTerms
from businesses.new_commitments import (
    CHANGE_LISTING,
    CHOOSE_DELIVERY,
    CHOOSE_GROUP,
    COMMITMENTS,
    PAYMENT_OVERDUE,
    PLAN_TRIP,
    POST_LISTING,
    PROPOSE_ORDER,
    RATINGS_DUE,
    UNPAID_BLOCK,
    NewCommitmentRefused,
    refusal,
)
from businesses.order_flow import accept, propose
from businesses.ratings_due import due
from businesses.test_ratings import BUYER_API
from businesses.test_ratings_due import RatingsDueTestBase
from farmers.marketplace import create_listing, update_listing
from farmers.models import MarketplaceListing
from movers.consolidation_groups import choose_group
from movers.models import Delivery
from movers.open_deliveries import choose
from shared.models import Order

RATE_FIRST = (
    "Rate the people on your Completed Orders first, or skip them. Then try "
    "again. Ratings help everyone on Farm to Home find people they can trust."
)
OVERDUE = (
    "Your Payment for an earlier Order is overdue. Pay for it before proposing "
    "a new Order."
)
UNPAID = (
    "An earlier Order of yours was closed as Unpaid. Contact Farm to Home "
    "before proposing a new Order."
)


class NewCommitmentTestBase(RatingsDueTestBase):
    def carried_and_due(self):
        """An Order a Mover carried, on day 3 after it completed: the Buyer,
        the Farmer and the Mover all have Ratings Due on it."""
        done = self.completed_by_mover()
        self.on_day(done, 3)
        return done

    def earlier_order(self, **fields):
        now = timezone.now()
        order = Order.objects.create(
            buyer=self.buyer, total_payment=0, created_at=now, updated_at=now
        )
        return OrderTerms.objects.create(
            order=order,
            listing=self.listing,
            crop=self.crop,
            farmer=self.farmer,
            quantity_kg=Decimal("1"),
            agreed_price_per_kg=Decimal("40"),
            **fields,
        )

    def overdue(self):
        """An earlier Order of the Buyer's whose 24 hours to pay ran out."""
        now = timezone.now()
        return self.earlier_order(
            status=OrderTerms.Status.ARRIVED,
            payment_requested_at=now,
            payment_overdue_at=now,
        )

    def closed_unpaid(self, lifted=False):
        return self.earlier_order(
            status=OrderTerms.Status.UNPAID,
            unpaid_block_lifted_at=timezone.now() if lifted else None,
        )

    def propose_directly(self, key=None):
        return propose(
            self.buyer,
            self.listing.pk,
            Decimal("5.00"),
            Decimal("35.00"),
            str(key or uuid.uuid4()),
        )

    def listing_data(self):
        return {
            "crop_id": self.crop.pk,
            "title": "More tomatoes",
            "price_per_kg": Decimal("40.00"),
            "is_active": True,
            "farmer_delivers": False,
        }


class TheGateTests(NewCommitmentTestBase):
    def test_the_new_commitments_are_the_glossarys(self):
        self.assertEqual(
            COMMITMENTS,
            (
                PROPOSE_ORDER,
                POST_LISTING,
                CHANGE_LISTING,
                CHOOSE_DELIVERY,
                CHOOSE_GROUP,
                PLAN_TRIP,
            ),
        )
        # Accepting or declining an Order is not one.
        with self.assertRaises(ValueError):
            refusal(self.farmer, "accept_order")

    def test_nothing_holds_a_person_with_nothing_due(self):
        for user in (self.buyer, self.farmer, self.haul.user):
            for commitment in COMMITMENTS:
                with self.subTest(user=user.username, commitment=commitment):
                    self.assertIsNone(refusal(user, commitment))

    def test_ratings_due_holds_every_new_commitment_with_the_orders_to_rate(self):
        done = self.carried_and_due()
        for user in (self.buyer, self.farmer, self.haul.user):
            for commitment in COMMITMENTS:
                with self.subTest(user=user.username, commitment=commitment):
                    refused = refusal(user, commitment)
                    self.assertEqual(refused.code, RATINGS_DUE)
                    self.assertEqual(refused.message, RATE_FIRST)
                    self.assertEqual(refused.orders, due(user))
                    self.assertEqual(
                        [item["order_id"] for item in refused.orders], [done]
                    )

    def test_an_overdue_payment_holds_only_the_buyers_proposals(self):
        self.overdue()
        refused = refusal(self.buyer, PROPOSE_ORDER)
        self.assertEqual(refused.code, PAYMENT_OVERDUE)
        self.assertEqual(refused.message, OVERDUE)
        self.assertEqual(refused.orders, [])
        # The Farmer on that Order is not held.
        self.assertIsNone(refusal(self.farmer, POST_LISTING))

    def test_an_unpaid_block_holds_proposals_until_staff_lift_it(self):
        terms = self.closed_unpaid()
        refused = refusal(self.buyer, PROPOSE_ORDER)
        self.assertEqual(refused.code, UNPAID_BLOCK)
        self.assertEqual(refused.message, UNPAID)

        terms.unpaid_block_lifted_at = timezone.now()
        terms.save(update_fields=["unpaid_block_lifted_at"])
        self.assertIsNone(refusal(self.buyer, PROPOSE_ORDER))

    def test_ratings_due_is_named_first_then_the_overdue_payment(self):
        self.carried_and_due()
        self.overdue()
        self.closed_unpaid()
        self.assertEqual(refusal(self.buyer, PROPOSE_ORDER).code, RATINGS_DUE)
        self.buyer_api.post(f"{BUYER_API}/due/skip-all/")
        self.assertEqual(refusal(self.buyer, PROPOSE_ORDER).code, PAYMENT_OVERDUE)


class EachNewCommitmentAsksTheGateTests(NewCommitmentTestBase):
    """Through the operations themselves, not their screens."""

    def assertRefused(self, code, operation, *args, **kwargs):
        with self.assertRaises(NewCommitmentRefused) as caught:
            operation(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_proposing_waits_for_ratings_and_for_the_buyers_payments(self):
        self.carried_and_due()
        proposals_before = OrderRequest.objects.count()
        self.assertRefused(RATINGS_DUE, self.propose_directly)
        self.buyer_api.post(f"{BUYER_API}/due/skip-all/")

        overdue = self.overdue()
        self.assertRefused(PAYMENT_OVERDUE, self.propose_directly)
        overdue.status = OrderTerms.Status.UNPAID
        overdue.save(update_fields=["status"])
        self.assertRefused(UNPAID_BLOCK, self.propose_directly)
        self.assertEqual(OrderRequest.objects.count(), proposals_before)

    def test_a_retried_proposal_returns_its_order_and_commits_nothing_new(self):
        key = uuid.uuid4()
        first, created = self.propose_directly(key)
        self.assertTrue(created)
        self.overdue()

        again, created = self.propose_directly(key)

        self.assertFalse(created)
        self.assertEqual(again.pk, first.pk)

    def test_posting_a_listing_or_changing_its_price_or_stock_waits(self):
        self.carried_and_due()
        listings_before = MarketplaceListing.objects.filter(crop=self.crop).count()
        self.assertRefused(
            RATINGS_DUE, create_listing, self.farmer, self.listing_data()
        )
        for change in (
            {"price_per_kg": Decimal("45.00")},
            {"available_stock_kg": Decimal("80.00")},
            {"title": "Renamed"},
            {"is_active": True},
        ):
            with self.subTest(change=change):
                self.assertRefused(
                    RATINGS_DUE, update_listing, self.farmer, self.listing.pk, change
                )
        self.assertEqual(
            MarketplaceListing.objects.filter(crop=self.crop).count(), listings_before
        )
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.listing_price_per_kg, Decimal("40.00"))

    def test_taking_a_listing_down_never_asks_the_gate(self):
        self.carried_and_due()

        listing = update_listing(self.farmer, self.listing.pk, {"is_active": False})

        self.assertFalse(listing.is_active)
        # Putting it back up is posting it again.
        self.assertRefused(
            RATINGS_DUE,
            update_listing,
            self.farmer,
            self.listing.pk,
            {"is_active": True},
        )

    def test_choosing_a_delivery_or_a_group_waits(self):
        first, second = self.accepted_order("5.00"), self.accepted_order("5.00")
        self.carried_and_due()
        chosen_before = Delivery.objects.count()

        self.assertRefused(RATINGS_DUE, choose, self.haul, self.haul.user, first)
        self.assertRefused(
            RATINGS_DUE, choose_group, self.haul, self.haul.user, [first, second]
        )
        self.assertEqual(Delivery.objects.count(), chosen_before)

    def test_work_under_way_is_not_a_new_commitment(self):
        proposed = self.propose(delivery_choice="buyer_pickup").data["order_id"]
        self.carried_and_due()

        terms = accept(self.farmer, proposed, timezone.localdate())

        self.assertEqual(terms.status, OrderTerms.Status.ACCEPTED)


class EveryScreenRendersTheRefusalTests(NewCommitmentTestBase):
    """Every HTTP endpoint for a New Commitment answers a refusal as the
    mobile app has always read it."""

    def proposal(self):
        return {
            "listing_id": self.listing.pk,
            "quantity_kg": "5.00",
            "agreed_price_per_kg": "35.00",
            "idempotency_key": str(uuid.uuid4()),
        }

    def buyer_requests(self):
        return {
            "v3 orders": ("/api/businesses/v3/orders/", self.proposal()),
            "v3 batch": (
                "/api/businesses/v3/orders/batch/",
                {"items": [self.proposal()]},
            ),
            "v1 orders": (
                "/api/businesses/orders/",
                {"listing_id": self.listing.pk, "quantity_kg": "5.00"},
            ),
            "v2 orders": (
                "/api/businesses/v2/orders/",
                {
                    "listing_id": self.listing.pk,
                    "quantity_kg": "5.00",
                    "idempotency_key": str(uuid.uuid4()),
                },
            ),
        }

    def test_ratings_due_answers_403_ratings_pending_everywhere(self):
        waiting = self.chosen_order("5.00")
        first, second = self.accepted_order("5.00"), self.accepted_order("5.00")
        self.carried_and_due()
        listing = f"/api/farmers/listings/{self.listing.pk}"
        trip = {
            "driver_id": self.driver.pk,
            "vehicle_id": self.truck.pk,
            "order_ids": [waiting],
        }
        requests = [
            (self.buyer, self.buyer_api.post, url, body)
            for url, body in self.buyer_requests().values()
        ] + [
            (
                self.farmer,
                self.farmer_api.post,
                "/api/farmers/listings/",
                {
                    "crop_id": self.crop.pk,
                    "title": "More",
                    "price_per_kg": "40.00",
                    "is_active": True,
                },
            ),
            (self.farmer, self.farmer_api.patch, f"{listing}/", {"price_per_kg": "45"}),
            (
                self.farmer,
                self.farmer_api.patch,
                f"{listing}/",
                {"available_stock_kg": "80"},
            ),
            (
                self.farmer,
                self.farmer_api.patch,
                f"{listing}/pricing/",
                {"markup_per_kg": "1.00"},
            ),
            (
                self.farmer,
                self.farmer_api.patch,
                f"{listing}/calendar/",
                {"crop_stage": "growing"},
            ),
            (
                self.haul.user,
                self.haul_api.post,
                f"/api/movers/open-deliveries/{first}/choose/",
                {},
            ),
            (
                self.haul.user,
                self.haul_api.post,
                "/api/movers/open-deliveries/groups/choose/",
                {"order_ids": [first, second]},
            ),
            (self.haul.user, self.haul_api.post, "/api/movers/v3/trips/", trip),
            (self.haul.user, self.haul_api.post, "/api/movers/trips/", trip),
        ]
        for user, send, url, body in requests:
            with self.subTest(url=url, body=body):
                response = send(url, body, format="json")
                self.assertEqual(response.status_code, 403, response.data)
                orders = due(user)
                self.assertEqual(
                    response.data,
                    {
                        "code": "ratings_pending",
                        "detail": RATE_FIRST,
                        "count": len(orders),
                        "orders": orders,
                    },
                )
                self.assertEqual(response.json()["code"], "ratings_pending")
        self.assertEqual(Delivery.objects.filter(order_id=first).count(), 0)

    def test_a_malformed_listing_change_gets_its_400_first_while_due(self):
        """As for every other New Commitment (architecture ticket 02), the
        body is checked before Ratings Due is: price, pricing and calendar."""
        self.carried_and_due()
        listing = f"/api/farmers/listings/{self.listing.pk}"
        for url, body in [
            (f"{listing}/", {"price_per_kg": "not a price"}),
            (f"{listing}/pricing/", {"markup_per_kg": "not a price"}),
            (f"{listing}/calendar/", {"crop_stage": "not a stage"}),
            (f"{listing}/calendar/", {}),
        ]:
            with self.subTest(url=url, body=body):
                response = self.farmer_api.patch(url, body, format="json")
                self.assertEqual(response.status_code, 400, response.data)

    def test_another_farmers_listing_is_not_found_while_due(self):
        self.carried_and_due()
        missing = "/api/farmers/listings/999999"
        for url, body in [
            (f"{missing}/pricing/", {"markup_per_kg": "1.00"}),
            (f"{missing}/calendar/", {"crop_stage": "growing"}),
        ]:
            with self.subTest(url=url):
                response = self.farmer_api.patch(url, body, format="json")
                self.assertEqual(response.status_code, 404, response.data)

    def assertBuyerHeld(self, code, message):
        orders_before = OrderTerms.objects.count()
        refused = {"detail": message, "code": code}
        for name, (url, body) in self.buyer_requests().items():
            with self.subTest(name):
                response = self.buyer_api.post(url, body, format="json")
                self.assertEqual(response.status_code, 409, response.data)
                if name == "v3 batch":
                    self.assertEqual(response.data, {**refused, "items": [refused]})
                else:
                    self.assertEqual(response.data, refused)
        self.assertEqual(OrderTerms.objects.count(), orders_before)

    def test_an_overdue_payment_keeps_its_409_and_message_and_gains_a_code(self):
        self.overdue()
        self.assertBuyerHeld("payment_overdue", OVERDUE)

    def test_an_unpaid_block_keeps_its_409_and_message_and_gains_a_code(self):
        self.closed_unpaid()
        self.assertBuyerHeld("unpaid_block", UNPAID)
