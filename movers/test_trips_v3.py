"""Ticket 21: Trips for v3 Deliveries, Picked Up, and Arrived with a photo."""

import os
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import make_password

from businesses.models import OrderTerms
from businesses.test_orders_v3 import PASSWORD, OrderFlowTestBase
from farmers import r2
from farmers.models import MarketplaceListing
from movers.models import Delivery, DeliveryTrip, Driver, Mover, Vehicle
from shared.models import Notification, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


class FakeStorage:
    """Stands in for private photo storage (R2)."""

    def __init__(self, test):
        self.tokens = {}
        self.copied = []
        self.deleted = []
        # Runs after each copy, to simulate something happening meanwhile.
        self.after_copy = None
        for name in (
            "create_image_slot",
            "read_upload_token",
            "verify_upload",
            "copy_object",
            "delete_object",
            "safe_view_url",
        ):
            patcher = patch.object(r2, name, getattr(self, name))
            patcher.start()
            test.addCleanup(patcher.stop)

    def create_image_slot(self, purpose, user_id, content_type, size, **kwargs):
        token = f"token-{len(self.tokens) + 1}"
        self.tokens[token] = {
            "doc_type": purpose,
            "user_id": user_id,
            "content_type": content_type,
            "key": f"pending/{token}.jpg",
        }
        return {
            "upload_url": "https://storage.test/upload",
            "upload_headers": {"Content-Type": content_type},
            "upload_token": token,
        }

    def read_upload_token(self, token):
        if token not in self.tokens:
            raise r2.UploadError("Upload token is invalid or expired.")
        return self.tokens[token]

    def verify_upload(self, item, require_stable=False):
        return "etag"

    def copy_object(self, source, destination, **kwargs):
        self.copied.append(destination)
        if self.after_copy:
            self.after_copy()

    def delete_object(self, key):
        self.deleted.append(key)

    def safe_view_url(self, key):
        return f"https://storage.test/view/{key}"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class TripsV3TestBase(OrderFlowTestBase):
    """Two Movers, a Driver and a 25 kg truck, and fake photo storage."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        role = resolve_enum_order_id("role", "Mover_Manager")

        def mover(username, name):
            user = User.objects.create(
                username=username,
                password_hash=make_password(PASSWORD),
                role=role,
                is_verified=1,
            )
            return Mover.objects.create(user=user, mover_name=name)

        cls.haul = mover("trip_haul", "Haul Co")
        cls.rival = mover("trip_rival", "Rival Co")
        cls.truck = Vehicle.objects.create(
            user=cls.haul.user,
            mover=cls.haul,
            plate_number="TRK 321",
            max_weight_capacity_kg=Decimal("25"),
            max_volume_capacity_m3=Decimal("10"),
            body_type=1,
        )
        cls.driver = Driver.objects.create(
            mover=cls.haul, full_name="Dan", phone_number="1", licence_number="L"
        )

    def setUp(self):
        super().setUp()
        self.haul_api = self.login("movers", self.haul.user)
        self.rival_api = self.login("movers", self.rival.user)
        self.storage = FakeStorage(self)

    def accepted_order(self, quantity="10.00", days=3, **propose):
        """An Accepted Order: nothing is paid until it arrives (ticket 40)."""
        response = self.propose(quantity=quantity, **propose)
        self.assertEqual(response.status_code, 201, response.data)
        order_id = response.data["order_id"]
        self.assertEqual(self.accept(order_id, days=days).status_code, 200)
        return order_id

    def chosen_order(self, quantity="10.00"):
        order_id = self.accepted_order(quantity)
        response = self.haul_api.post(f"/api/movers/open-deliveries/{order_id}/choose/")
        self.assertEqual(response.status_code, 201, response.data)
        return order_id

    def plan(self, order_ids, api=None):
        return (api or self.haul_api).post(
            "/api/movers/v3/trips/",
            {
                "driver_id": self.driver.pk,
                "vehicle_id": self.truck.pk,
                "order_ids": order_ids,
            },
            format="json",
        )

    def photo_token(self, api, base, order_id):
        response = api.post(
            f"{base}/{order_id}/photo-slot/",
            {"content_type": "image/jpeg", "size": 1000},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["upload_token"]

    def mover_step(self, order_id, step, api=None, **data):
        return (api or self.haul_api).post(
            f"/api/movers/v3/deliveries/{order_id}/{step}/", data, format="json"
        )

    def arrive(self, order_id, api=None):
        api = api or self.haul_api
        token = self.photo_token(api, "/api/movers/v3/deliveries", order_id)
        return self.mover_step(order_id, "arrived", api=api, photo=token)

    def status(self, order_id):
        return OrderTerms.objects.get(order_id=order_id).status

    def arrive_elsewhere_during_the_copy(self, order_id):
        """Another request marks the Order Arrived while the photo is copied."""
        self.storage.after_copy = lambda: OrderTerms.objects.filter(
            order_id=order_id
        ).update(status=OrderTerms.Status.ARRIVED)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class TripsV3Tests(TripsV3TestBase):
    def test_chosen_deliveries_from_different_orders_share_a_trip(self):
        first, second = self.chosen_order(), self.chosen_order()
        response = self.plan([second, first])
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["flow"], "v3")
        self.assertEqual(
            response.data["route_attribution"], "© OpenStreetMap contributors"
        )
        self.assertEqual(response.data["order_ids"], [second, first])
        self.assertEqual(response.data["driver_name"], "Dan")
        self.assertEqual(response.data["weight_utilization_pct"], Decimal("80.00"))
        trip = DeliveryTrip.objects.get(pk=response.data["trip_id"])
        self.assertEqual(trip.planned_by_id, self.haul.user_id)
        self.assertEqual(
            set(Delivery.objects.filter(trip=trip).values_list("order_id", flat=True)),
            {first, second},
        )
        listed = self.haul_api.get("/api/movers/trips/").data
        self.assertEqual([item["trip_id"] for item in listed], [trip.pk])

    def test_trip_checks_weight_ownership_and_carrier(self):
        heavy = self.chosen_order("20.00")
        light = self.chosen_order("10.00")
        self.assertEqual(self.plan([heavy, light]).status_code, 400)
        # Orders the Mover didn't choose can't go on.
        other = self.accepted_order()
        self.assertEqual(self.plan([other]).status_code, 400)
        self.assertEqual(self.plan([heavy], api=self.rival_api).status_code, 404)
        self.assertEqual(self.plan([heavy]).status_code, 201)
        # Already on a Trip, and the Carrier is busy until that Trip ends.
        self.assertEqual(self.plan([heavy]).status_code, 409)
        self.assertEqual(self.plan([light]).status_code, 409)

    def test_pickup_then_arrival_moves_each_order_and_the_trip(self):
        first, second = self.chosen_order(), self.chosen_order()
        self.assertEqual(self.mover_step(first, "picked-up").status_code, 409)
        trip_id = self.plan([first, second]).data["trip_id"]
        # Arriving before pickup is refused.
        self.assertEqual(self.arrive(first).status_code, 409)

        response = self.mover_step(first, "picked-up")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "picked_up")
        self.assertEqual(DeliveryTrip.objects.get(pk=trip_id).trip_status, 2)
        self.assertTrue(
            Notification.objects.filter(
                user=self.buyer, kind="order.picked_up"
            ).exists()
        )
        self.assertEqual(self.mover_step(first, "picked-up").status_code, 409)

        # Arrived needs a photo.
        self.assertEqual(self.mover_step(first, "arrived").status_code, 400)
        response = self.arrive(first)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.status(first), OrderTerms.Status.ARRIVED)
        terms = OrderTerms.objects.get(order_id=first)
        self.assertTrue(terms.arrival_photo_key.startswith(f"deliveries/{first}/"))
        self.assertIsNotNone(terms.picked_up_at)
        self.assertIsNotNone(terms.arrived_at)
        # Arrived asks the Buyer to pay (ticket 40).
        self.assertTrue(
            Notification.objects.filter(
                user=self.buyer, kind="order.payment_requested"
            ).exists()
        )
        # One Delivery is still out, so the Trip is still In transit.
        self.assertEqual(DeliveryTrip.objects.get(pk=trip_id).trip_status, 2)

        self.mover_step(second, "picked-up")
        self.arrive(second)
        self.assertEqual(DeliveryTrip.objects.get(pk=trip_id).trip_status, 3)
        # The Carrier is free again.
        self.assertEqual(self.plan([self.chosen_order()]).status_code, 201)

    def test_a_failed_arrived_deletes_the_copied_photo(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive_elsewhere_during_the_copy(order_id)

        response = self.arrive(order_id)

        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(len(self.storage.copied), 1)
        self.assertIn(self.storage.copied[0], self.storage.deleted)
        # The upload itself is kept, so the token can be sent again.
        self.assertNotIn("pending/token-1.jpg", self.storage.deleted)
        self.assertEqual(
            OrderTerms.objects.get(order_id=order_id).arrival_photo_key, ""
        )

    def test_a_successful_arrived_keeps_the_photo(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")

        self.assertEqual(self.arrive(order_id).status_code, 200)

        key = OrderTerms.objects.get(order_id=order_id).arrival_photo_key
        self.assertEqual(self.storage.copied, [key])
        self.assertNotIn(key, self.storage.deleted)
        self.assertEqual(self.storage.deleted, ["pending/token-1.jpg"])

    def test_everyone_on_the_order_can_view_the_photo(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        buyer_url = f"/api/businesses/v3/orders/{order_id}/arrival-photo/"
        self.assertEqual(self.buyer_api.get(buyer_url).status_code, 404)
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        key = OrderTerms.objects.get(order_id=order_id).arrival_photo_key
        for response in (
            self.buyer_api.get(buyer_url),
            self.farmer_api.get(f"/api/farmers/v3/orders/{order_id}/photo/"),
            self.haul_api.get(f"/api/movers/v3/deliveries/{order_id}/photo/"),
        ):
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data["url"], f"https://storage.test/view/{key}")
        self.assertEqual(
            self.rival_api.get(
                f"/api/movers/v3/deliveries/{order_id}/photo/"
            ).status_code,
            404,
        )
        detail = self.buyer_api.get(f"/api/businesses/v3/orders/{order_id}/").data
        self.assertTrue(detail["has_arrival_photo"])
        self.assertNotIn("arrival_photo_key", detail)

    def test_other_movers_and_foreign_photos_are_refused(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.assertEqual(
            self.mover_step(order_id, "picked-up", api=self.rival_api).status_code,
            404,
        )
        self.mover_step(order_id, "picked-up")
        # A photo uploaded for another Order can't be used.
        other = self.chosen_order()
        token = self.photo_token(self.haul_api, "/api/movers/v3/deliveries", other)
        response = self.mover_step(order_id, "arrived", photo=token)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.status(order_id), OrderTerms.Status.PICKED_UP)

    def test_the_farmer_carries_farmer_delivered_orders(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(
            farmer_delivers=True
        )
        order_id = self.accepted_order()
        base = "/api/farmers/v3/orders"
        response = self.farmer_api.post(f"{base}/{order_id}/picked-up/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "picked_up")
        token = self.photo_token(self.farmer_api, base, order_id)
        response = self.farmer_api.post(
            f"{base}/{order_id}/arrived/", {"photo": token}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "arrived")
        change = OrderTerms.objects.get(order_id=order_id).order.status_changes.last()
        self.assertEqual(change.changed_by_role, "farmer")

    def farmer_picked_up_order(self):
        MarketplaceListing.objects.filter(pk=self.listing.pk).update(
            farmer_delivers=True
        )
        order_id = self.accepted_order()
        self.farmer_api.post(f"/api/farmers/v3/orders/{order_id}/picked-up/")
        return order_id

    def farmer_arrive(self, order_id):
        base = "/api/farmers/v3/orders"
        token = self.photo_token(self.farmer_api, base, order_id)
        return self.farmer_api.post(
            f"{base}/{order_id}/arrived/", {"photo": token}, format="json"
        )

    def test_a_failed_farmer_arrived_deletes_the_copied_photo(self):
        order_id = self.farmer_picked_up_order()
        self.arrive_elsewhere_during_the_copy(order_id)

        response = self.farmer_arrive(order_id)

        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(len(self.storage.copied), 1)
        self.assertIn(self.storage.copied[0], self.storage.deleted)
        # The upload itself is kept, so the token can be sent again.
        self.assertNotIn("pending/token-1.jpg", self.storage.deleted)
        self.assertEqual(
            OrderTerms.objects.get(order_id=order_id).arrival_photo_key, ""
        )

    def test_a_successful_farmer_arrived_keeps_the_photo(self):
        order_id = self.farmer_picked_up_order()

        self.assertEqual(self.farmer_arrive(order_id).status_code, 200)

        key = OrderTerms.objects.get(order_id=order_id).arrival_photo_key
        self.assertEqual(self.storage.copied, [key])
        self.assertNotIn(key, self.storage.deleted)
        self.assertEqual(self.storage.deleted, ["pending/token-1.jpg"])

    def test_the_farmer_cannot_mark_mover_orders(self):
        order_id = self.chosen_order()
        response = self.farmer_api.post(f"/api/farmers/v3/orders/{order_id}/picked-up/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.status(order_id), OrderTerms.Status.ACCEPTED)
