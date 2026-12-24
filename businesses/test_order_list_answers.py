"""Performance tickets 04 and 05: the Farmer's and the Buyer's v3 Orders lists,
and the notifications that carry the same Orders, answer exactly as each
Order's own page does, in a number of queries that doesn't grow with the
Orders.

The fixture is rich on purpose: three Farmers (two in one town, so their
Orders pool), four Buyers (one whose Business was deleted after ordering),
two Movers, an Order in every state, Consolidation Groups open and chosen, a
released Delivery, Payments pending, cleared and failed, and revealed Ratings.

With ``FTH_ANSWERS_SNAPSHOT=<file>`` the test also writes every answer to
that file the first time and compares with it after: run it once before a
change and once after to show the answers are byte for byte the same. The
flows run on a fixed clock, and ids, times and uuids are numbered in the
order they are met, so two runs compare equal.
"""

import json
import os
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.db import connection
from django.utils import timezone

from businesses.models import BulkBuyer, OrderTerms, Rating
from businesses.test_cancellation import MoneyTestBase
from businesses.test_order_fixtures import OrderStatesMixin
from businesses.test_orders_v3 import PASSWORD
from farmers.models import Crop, CropCalendar, CropType, Farm, MarketplaceListing
from movers.models import Delivery
from payments.models import Payment
from shared.models import Address, Notification, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
SNAPSHOT = os.environ.get("FTH_ANSWERS_SNAPSHOT")

USER_KEYS = {"buyer_id", "farmer_id", "user_id", "rated_id", "rater_id", "payer_id"}
DATETIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)?")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
REFERENCE = re.compile(r"fth-order-\d+-[0-9a-f]{12}")
ORDER_NUMBER = re.compile(r"#(\d+)")


# 10 AM in Manila: the snapshot's clock, so its times and texts repeat.
CLOCK_START = datetime(2026, 12, 24, 2, 0, tzinfo=UTC)


class Clock:
    """timezone.now() that moves 1 ms each time it is asked."""

    def __init__(self):
        self.at = CLOCK_START

    def __call__(self):
        self.at += timedelta(milliseconds=1)
        return self.at


class Numbered:
    """Ids, times and uuids numbered in the order they are met, so two runs
    of the same flows compare equal."""

    def __init__(self):
        self.seen = {}

    def __call__(self, kind, value):
        found = self.seen.setdefault(kind, {})
        return f"{kind}:{found.setdefault(value, len(found) + 1)}"

    def text(self, value):
        value = REFERENCE.sub("fth-order-reference", value)
        value = DATETIME.sub(lambda match: self("time", match.group()), value)
        value = UUID.sub(lambda match: self("uuid", match.group()), value)
        return ORDER_NUMBER.sub(lambda match: self("order_id", int(match[1])), value)

    def walk(self, value, key=None):
        if isinstance(value, dict):
            return {name: self.walk(item, name) for name, item in value.items()}
        if isinstance(value, list):
            kind = "order_id" if key == "order_ids" else None
            return [
                self(kind, item)
                if kind and isinstance(item, int)
                else self.walk(item, key)
                for item in value
            ]
        if isinstance(value, bool) or value is None:
            return value
        if isinstance(value, int) and key and (key.endswith("_id") or key == "id"):
            return self("user_id" if key in USER_KEYS else key, value)
        if isinstance(value, str):
            return self.text(value)
        return value


class RichOrdersTestBase(OrderStatesMixin, MoneyTestBase):
    """The Farm is in Capas, Tarlac, and so is a neighbour's; a third Farm is
    in Tarlac City with a short-lived Crop. The Buyer and a near Buyer are in
    San Fernando, Pampanga, another Buyer in Angeles, Pampanga, and one
    Buyer's Business is deleted after ordering."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Address.objects.filter(pk=cls.farm_address.pk).update(
            barangay="Cristo Rey", municipality_city="Capas", province="Tarlac"
        )
        Address.objects.filter(businesses__user=cls.buyer).update(
            barangay="Dolores", municipality_city="San Fernando", province="Pampanga"
        )
        Crop.objects.filter(pk=cls.crop.pk).update(available_stock_kg=Decimal("5000"))
        roles = {
            name: resolve_enum_order_id("role", name)
            for name in ("Farmer", "Bulk_Buyer")
        }

        def account(username, role, first="", last=""):
            return User.objects.create(
                username=username,
                password_hash=make_password(PASSWORD),
                role=roles[role],
                is_verified=1,
                first_name=first,
                last_name=last,
            )

        def place(town, province, gps):
            return Address.objects.create(
                street_address=f"{town} road",
                barangay="Centro",
                municipality_city=town,
                province=province,
                gps_coordinates=gps,
            )

        def listing(farmer, town, province, name, shelf_life=None):
            address = place(town, province, "15.3300, 120.5900")
            farm = Farm.objects.create(user=farmer, address=address, farm_name=name)
            crop_type = CropType.objects.create(
                crop_name=f"{name} crop", base_shelf_life_days=shelf_life
            )
            crop = Crop.objects.create(
                farm=farm, crop_type=crop_type, available_stock_kg=Decimal("5000")
            )
            return MarketplaceListing.objects.create(
                crop=crop,
                calendar=CropCalendar.objects.create(crop=crop, pickup_address=address),
                listing_title=f"{name} produce",
                listing_price_per_kg=Decimal("40.00"),
                is_active=1,
            )

        def business(buyer, name, town):
            BulkBuyer.objects.create(
                user=buyer,
                business_name=name,
                address=place(town, "Pampanga", "15.0300, 120.6900"),
            )

        User.objects.filter(pk=cls.other_farmer.pk).update(
            first_name="Nina", last_name="Neighbour"
        )
        cls.neighbour_listing = listing(cls.other_farmer, "Capas", "Tarlac", "Nina")
        cls.far_farmer = account("answers_far_farmer", "Farmer", "Fe", "Far")
        cls.far_listing = listing(cls.far_farmer, "Tarlac City", "Tarlac", "Fe", 2)
        business(cls.other_buyer, "Gone Business", "San Fernando")
        cls.near_buyer = account("answers_near_buyer", "Bulk_Buyer")
        business(cls.near_buyer, "Near Business", "San Fernando")
        cls.angeles_buyer = account("answers_angeles_buyer", "Bulk_Buyer")
        business(cls.angeles_buyer, "Angeles Business", "Angeles")

    def setUp(self):
        super().setUp()
        self.neighbour_api = self.login("farmers", self.other_farmer)
        self.far_api = self.login("farmers", self.far_farmer)
        self.other_buyer_api = self.login("businesses", self.other_buyer)
        self.near_api = self.login("businesses", self.near_buyer)
        self.angeles_api = self.login("businesses", self.angeles_buyer)
        self.farmer_apis = [self.farmer_api, self.neighbour_api, self.far_api]
        self.buyer_apis = [
            self.buyer_api,
            self.other_buyer_api,
            self.near_api,
            self.angeles_api,
        ]
        self.farmer_of = {
            self.listing.pk: self.farmer_api,
            self.neighbour_listing.pk: self.neighbour_api,
            self.far_listing.pk: self.far_api,
        }

    # ---- More Orders, between the Farmers and Buyers ----

    def placed(self, listing, buyer_api, days=1, kg="5.00", accept=True):
        response = self.propose(quantity=kg, listing_id=listing.pk, client=buyer_api)
        self.assertEqual(response.status_code, 201, response.data)
        order_id = response.data["order_id"]
        if accept:
            accepted = self.accept(
                order_id, days=days, client=self.farmer_of[listing.pk]
            )
            self.assertEqual(accepted.status_code, 200, accepted.data)
        return order_id

    def choose(self, order_id, api=None):
        response = (api or self.haul_api).post(
            f"/api/movers/open-deliveries/{order_id}/choose/"
        )
        self.assertEqual(response.status_code, 201, response.data)

    def choose_group(self, order_ids, api=None):
        response = (api or self.haul_api).post(
            "/api/movers/open-deliveries/groups/choose/",
            {"order_ids": order_ids},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)

    def batch(self):
        """A round of Orders that pool, group, are chosen, paid or not."""
        # Pooling: the Farmer and the neighbour ship from Capas to San
        # Fernando within one window; the Farmer is open to sharing one.
        mine = self.placed(self.listing, self.buyer_api, days=1)
        self.farmer_api.put(
            f"/api/farmers/v3/orders/{mine}/shared-pickup/",
            {"open_to_shared_pickup": True},
            format="json",
        )
        self.placed(self.listing, self.near_api, days=2, kg="7.50")
        self.placed(self.neighbour_listing, self.buyer_api, days=2, kg="12.00")
        self.placed(self.neighbour_listing, self.near_api, days=3, kg="3.00")
        self.placed(self.neighbour_listing, self.buyer_api, days=6)  # too late
        # Another town in the same province: groups, never pools.
        self.placed(self.far_listing, self.buyer_api, days=1)
        self.placed(self.far_listing, self.near_api, days=2)
        # Chosen one by one, and a Consolidation Group chosen whole.
        self.choose(self.placed(self.listing, self.buyer_api, days=4))
        self.choose_group(
            [
                self.placed(self.far_listing, self.angeles_api, days=1),
                self.placed(self.neighbour_listing, self.angeles_api, days=2),
                self.placed(self.listing, self.angeles_api, days=2),
            ],
            api=self.rival_api,
        )
        # Released by its Mover (ticket 23): open again.
        released = self.placed(self.neighbour_listing, self.near_api, days=4)
        self.choose(released)
        Delivery.objects.filter(order_id=released).update(released_at=timezone.now())
        # Proposed only, and a Buyer whose Business then went.
        self.placed(self.listing, self.near_api, accept=False)
        self.placed(self.listing, self.other_buyer_api, days=2)
        # Paying, paid, and a failed Payment before a pending one.
        self.paying(self.arrived())
        completed = self.arrived()
        self.clear(self.paying(completed), webhook_id=f"wh_clear_{completed}")
        failed = self.arrived()
        Payment.objects.create(
            order_id=failed,
            payer=self.buyer,
            amount=Decimal("10.00"),
            gateway="xendit",
            reference_id=f"fth-order-{failed}-{failed:012x}",
            status=Payment.Status.FAILED,
        )
        twice = self.arrived()
        Payment.objects.create(
            order_id=twice,
            payer=self.buyer,
            amount=Decimal("10.00"),
            gateway="xendit",
            reference_id=f"fth-order-{twice}-{twice + 1:012x}",
            status=Payment.Status.FAILED,
        )
        response = self.buyer_api.post(f"/api/businesses/v3/orders/{twice}/pay/")
        self.assertEqual(response.status_code, 201, response.data)

    def gone_business(self):
        BulkBuyer.objects.filter(user=self.other_buyer).update(
            date_time_deleted=timezone.now()
        )

    def ratings(self):
        """Three revealed Ratings each, so averages show, with a comment;
        the rival Mover has none."""
        orders = sorted(OrderTerms.objects.values_list("order_id", flat=True))
        now = timezone.now()
        for person, (rater, role, rated, rated_role) in enumerate(
            (
                (self.buyer, "buyer", self.haul.user, "mover"),
                (self.farmer, "farmer", self.buyer, "buyer"),
                (self.farmer, "farmer", self.near_buyer, "buyer"),
            )
        ):
            for number, order_id in enumerate(orders[person * 3 : person * 3 + 3]):
                Rating.objects.create(
                    order_id=order_id,
                    rater=rater,
                    rater_role=role,
                    rated=rated,
                    rated_role=rated_role,
                    stars=3 + number % 3,
                    comment="Good" if number == 0 else "",
                    comment_state="approved" if number == 0 else "",
                    comment_changed_at=now if number == 0 else None,
                    window_closes_at=now - timedelta(days=1),
                    revealed_at=now - timedelta(days=1),
                )

    def notes(self):
        """Notifications about another's Order, and an odd ``order_id``."""
        stranger = self.placed(self.far_listing, self.angeles_api, days=5)
        for user in (self.farmer, self.buyer):
            Notification.objects.create(
                user=user, kind="test.other", title="x", data={"order_id": stranger}
            )
            Notification.objects.create(
                user=user, kind="test.odd", title="y", data={"order_id": True}
            )

    def build_rich(self):
        self.batch()
        self.batch()
        self.notes()
        self.gone_business()
        self.build()  # one Order per state; it leaves the Buyer unpaid, so last
        self.ratings()

    # ---- What the apps get ----

    def get(self, api, url):
        response = api.get(url)
        self.assertEqual(response.status_code, 200, response.content[:300])
        return response

    def answers(self):
        """{route: the JSON text} for every route these tickets touch."""
        found = {}
        for number, api in enumerate(self.farmer_apis):
            for url in (
                "/api/farmers/v3/orders/",
                "/api/farmers/v3/orders/?status=accepted",
                "/api/farmers/v3/orders/?limit=4&offset=2",
                "/api/farmers/notifications/",
                "/api/farmers/notifications/?limit=5",
            ):
                found[f"farmer{number} {url}"] = self.get(api, url).content.decode()
        for number, api in enumerate(self.buyer_apis):
            for url in (
                "/api/businesses/v3/orders/",
                "/api/businesses/v3/orders/?limit=4&offset=2",
                "/api/businesses/notifications/",
                "/api/businesses/notifications/?limit=5",
            ):
                found[f"buyer{number} {url}"] = self.get(api, url).content.decode()
        for name, api in (("haul", self.haul_api), ("rival", self.rival_api)):
            for url in (
                "/api/movers/open-deliveries/",
                "/api/movers/open-deliveries/groups/",
                "/api/movers/v3/deliveries/",
            ):
                found[f"{name} {url}"] = self.get(api, url).content.decode()
        return found

    def detail(self, api, base, order_id):
        return json.loads(self.get(api, f"{base}{order_id}/").content)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OrderListAnswersTests(RichOrdersTestBase):
    def test_each_listed_order_is_its_own_page(self):
        # The detail pages are asked on the same clock as the lists: on the
        # real clock, past 11 AM in Manila on the snapshot's day, a
        # Payment's 1-hour "in progress" window would have ended between
        # the two answers.
        clock = Clock()
        with patch("django.utils.timezone.now", clock):
            self.build_rich()
            answers = self.answers()
        lists = (
            ("farmer", self.farmer_apis, "/api/farmers/v3/orders/"),
            ("buyer", self.buyer_apis, "/api/businesses/v3/orders/"),
        )
        pooled = consolidated = paid = 0
        for side, apis, base in lists:
            notifications = base.replace("v3/orders/", "notifications/")
            for number, api in enumerate(apis):
                listed = json.loads(answers[f"{side}{number} {base}"])
                self.assertTrue(listed)
                for item in listed:
                    with self.subTest(side=side, number=number, order=item["order_id"]):
                        with patch("django.utils.timezone.now", clock):
                            page = self.detail(api, base, item["order_id"])
                        self.assertEqual(item, page)
                    pooled += bool(item.get("pooling"))
                    consolidated += bool(item.get("consolidated_with"))
                    paid += bool(item.get("payment"))
                by_id = {item["order_id"]: item for item in listed}
                inbox = json.loads(answers[f"{side}{number} {notifications}"])
                for note in inbox:
                    order_id = note["data"].get("order_id")
                    with self.subTest(side=side, notification=note["kind"]):
                        # ``True`` is not Order 1, though Python's dict
                        # lookup takes it for 1 (a fresh database has Order 1).
                        listed = by_id.get(order_id) if type(order_id) is int else None
                        self.assertEqual(note["order"], listed)
        # The fixture holds what it says it does.
        self.assertGreater(pooled, 3)
        self.assertGreater(consolidated, 3)
        self.assertGreater(paid, 3)
        if SNAPSHOT:
            numbered = Numbered()
            text = json.dumps(
                {
                    route: numbered.walk(json.loads(answer))
                    for route, answer in answers.items()
                },
                indent=1,
                ensure_ascii=False,
            )
            path = Path(SNAPSHOT)
            if not path.exists():
                path.write_text(text, encoding="utf-8")
            self.assertEqual(text, path.read_text(encoding="utf-8"))

    def count(self, api, url):
        """The queries one call makes, every one of them: with performance
        ticket 03 the Buyers' Business addresses are loaded once too."""
        statements = []

        def record(execute, sql, params, many, context):
            statements.append(sql)
            return execute(sql, params, many, context)

        with connection.execute_wrapper(record):
            self.get(api, url)
        return len(statements)

    def test_queries_do_not_grow_with_the_orders(self):
        self.batch()
        routes = [
            (self.farmer_api, "/api/farmers/v3/orders/"),
            (self.neighbour_api, "/api/farmers/v3/orders/"),
            (self.farmer_api, "/api/farmers/notifications/"),
            (self.buyer_api, "/api/businesses/v3/orders/"),
            (self.near_api, "/api/businesses/v3/orders/"),
            (self.buyer_api, "/api/businesses/notifications/"),
        ]
        before = [self.count(api, url) for api, url in routes]
        self.batch()
        self.batch()
        after = [self.count(api, url) for api, url in routes]
        self.assertEqual(after, before)
