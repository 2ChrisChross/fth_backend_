"""Business addresses looked up once per list, not once per row
(performance ticket 03).

Safety net: on Orders in every state, for several Buyers with several
Businesses each (a deleted one first, one with no address, two live ones),
every affected route answers byte for byte as when each row looked its
Buyer's address up alone, and the number of queries does not grow with the
number of Deliveries.
"""

import os
from datetime import datetime, timezone
from unittest import skipUnless
from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone as django_timezone

from businesses.delivery_fees import business_address
from businesses.models import BulkBuyer
from businesses.test_order_fixtures import OrderFixturesTests
from farmers.models import Crop
from movers import open_deliveries
from shared.models import Address, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
DELETED_AT = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
MOVER_ROUTES = (
    "open-deliveries/",
    "open-deliveries/?limit=3&offset=1",
    "open-deliveries/?sort=-distance",
    "open-deliveries/?max_km_from_dropoff=500",
    "open-deliveries/groups/",
    "v3/deliveries/",
    "v3/deliveries/?limit=2",
    "notifications/",
    "notifications/?limit=20",
)
BUYER_ROUTES = ("v3/orders/", "notifications/", "notifications/?limit=20")
FARMER_ROUTES = ("v3/orders/", "notifications/?limit=20")


def pinned(street, town, gps):
    return Address.objects.create(
        street_address=street,
        barangay="Poblacion",
        municipality_city=town,
        province="Pampanga",
        gps_coordinates=gps,
    )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class BusinessAddressOutputTests(OrderFixturesTests):
    # The Order fixtures' own comparison runs in businesses; only the world
    # is wanted here.
    test_the_fixtures_are_what_the_server_sends = None

    def setUp(self):
        super().setUp()
        for mover, gps in ((self.haul, "15.03, 120.69"), (self.rival, "15.18, 120.59")):
            mover.address = pinned("Depot", "City of San Fernando", gps)
            mover.save(update_fields=["address"])
        role = resolve_enum_order_id("role", "Bulk_Buyer")
        self.buyers = [self.buyer]
        self.apis = {self.buyer.pk: self.buyer_api}
        for number, businesses in enumerate(
            (
                # (deleted, address) per Business, in business_id order.
                [
                    (True, ("Old shop", "Mexico", "15.06, 120.72")),
                    (False, None),
                    (False, ("New shop", "City of Angeles", "15.14, 120.59")),
                    (False, ("Annex", "Porac", "15.07, 120.54")),
                ],
                [
                    (False, ("Main", "Mabalacat City", "15.18, 120.59")),
                    (False, ("Branch", "Mexico", "15.06, 120.72")),
                ],
                [(False, ("Stall", "Porac", "15.07, 120.54"))],
            ),
            start=2,
        ):
            user = User.objects.create(
                username=f"addr_buyer{number}",
                password_hash=self.buyer.password_hash,
                role=role,
                is_verified=1,
            )
            for deleted, address in businesses:
                BulkBuyer.objects.create(
                    user=user,
                    business_name=f"Buyer {number} business",
                    address=pinned(*address) if address else None,
                    date_time_deleted=DELETED_AT if deleted else None,
                )
            self.buyers.append(user)
            self.apis[user.pk] = self.login("businesses", user)
        self.cases = self.build()
        self.fixed_now = django_timezone.now()
        # The states above sold most of the stock.
        Crop.objects.filter(pk=self.crop.pk).update(available_stock_kg=10000)
        for user in self.buyers[1:]:
            self.orders_for(user, open_count=2, chosen_count=1)
        # One Buyer's Business lost its map pin after ordering.
        last = BulkBuyer.objects.filter(user=self.buyers[-1]).get()
        Address.objects.filter(pk=last.address_id).update(gps_coordinates="")

    def orders_for(self, buyer, open_count, chosen_count):
        api = self.apis[buyer.pk]
        for number in range(open_count + chosen_count):
            response = self.propose(quantity="3.00", client=api)
            self.assertEqual(response.status_code, 201, response.data)
            order_id = response.data["order_id"]
            self.assertEqual(self.accept(order_id).status_code, 200)
            if number >= open_count:
                chosen = self.haul_api.post(
                    f"/api/movers/open-deliveries/{order_id}/choose/"
                )
                self.assertEqual(chosen.status_code, 201, chosen.data)

    def answers(self):
        """{(who, path): (status, exact bytes)} at a fixed time."""
        callers = [
            ("mover", self.haul_api, MOVER_ROUTES),
            ("rival", self.rival_api, MOVER_ROUTES[:5]),
            ("farmer", self.farmer_api, FARMER_ROUTES),
        ] + [
            (f"buyer{user.pk}", self.apis[user.pk], BUYER_ROUTES)
            for user in self.buyers
        ]
        sections = {"mover": "movers", "rival": "movers", "farmer": "farmers"}
        found = {}
        with patch("django.utils.timezone.now", return_value=self.fixed_now):
            for who, api, paths in callers:
                prefix = f"/api/{sections.get(who, 'businesses')}/"
                for path in paths:
                    response = api.get(prefix + path)
                    found[who, path] = (response.status_code, response.content)
        return found

    def test_every_route_answers_as_with_one_lookup_per_row(self):
        now = self.answers()
        with patch.object(
            open_deliveries, "with_business_addresses", lambda terms, *args: terms
        ):
            before = self.answers()
        self.assertEqual(set(now), set(before))
        for key, answer in before.items():
            with self.subTest(key=key):
                self.assertEqual(answer[0], 200, answer[1][:300])
                self.assertEqual(now[key], answer)

    def test_the_first_live_business_with_an_address(self):
        second = self.buyers[1]
        expected = (
            BulkBuyer.objects.filter(user=second, date_time_deleted__isnull=True)
            .exclude(address=None)
            .order_by("business_id")
            .first()
            .address
        )
        terms = [
            item
            for item in open_deliveries.open_deliveries()
            if item.order.buyer_id == second.pk
        ]
        self.assertTrue(terms)
        with self.assertNumQueries(0):
            found = [business_address(item.order.buyer) for item in terms]
        self.assertEqual({address.pk for address in found}, {expected.pk})
        self.assertEqual(found[0].street_address, "New shop")
        # A single caller (a Buyer read alone) gets the same answer.
        self.assertEqual(business_address(second), expected)

    def counts(self, path):
        self.haul_api.get(f"/api/movers/{path}")  # warm
        with CaptureQueriesContext(connection) as captured:
            response = self.haul_api.get(f"/api/movers/{path}")
        self.assertEqual(response.status_code, 200)
        sql = [query["sql"] for query in captured.captured_queries]
        return len(sql), len([query for query in sql if '"BULK_BUYERS"' in query])

    def test_queries_do_not_grow_with_deliveries(self):
        paths = ("open-deliveries/", "open-deliveries/groups/", "v3/deliveries/")
        few = {path: self.counts(path) for path in paths}
        self.orders_for(self.buyers[1], open_count=3, chosen_count=2)
        self.orders_for(self.buyers[2], open_count=2, chosen_count=2)
        many = {path: self.counts(path) for path in paths}
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(many[path], few[path])

    def test_a_buyer_with_no_business_address(self):
        lonely = User.objects.create(username="addr_lonely", role=self.buyer.role)
        BulkBuyer.objects.create(user=lonely, business_name="No address")
        self.assertIsNone(business_address(lonely))
