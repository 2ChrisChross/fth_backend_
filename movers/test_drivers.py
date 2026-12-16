"""Ticket 08: a Mover Manager keeps Driver records, and every Trip has one
Carrier (one Driver with one Vehicle) that can't be double-booked."""

import os
from decimal import Decimal
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from businesses.models import BulkBuyer
from farmers.models import Crop, CropCalendar, Farm, MarketplaceListing
from movers.models import DeliveryTrip, Driver, Mover, Vehicle
from shared.models import Address, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "TestPassword!482"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DriversAndCarriersTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        mover_role = resolve_enum_order_id("role", "Mover_Manager")
        buyer_role = resolve_enum_order_id("role", "Bulk_Buyer")

        def account(username, role):
            return User.objects.create(
                username=username,
                password_hash=make_password(PASSWORD),
                role=role,
                is_verified=1,
            )

        cls.manager = account("carrier_manager", mover_role)
        cls.rival = account("carrier_rival", mover_role)
        cls.buyer = account("carrier_buyer", buyer_role)
        cls.mover = Mover.objects.create(user=cls.manager, mover_name="Haul")
        cls.rival_mover = Mover.objects.create(user=cls.rival, mover_name="Rival")
        pickup = Address.objects.create(street_address="Farm")
        BulkBuyer.objects.create(
            user=cls.buyer,
            address=Address.objects.create(street_address="Market"),
            business_name="Market",
        )
        crop = Crop.objects.create(
            farm=Farm.objects.create(user=cls.buyer, address=pickup),
            available_stock_kg=Decimal("100"),
        )
        cls.listing = MarketplaceListing.objects.create(
            crop=crop,
            calendar=CropCalendar.objects.create(crop=crop, pickup_address=pickup),
            listing_title="Mango",
            listing_price_per_kg=Decimal("4.25"),
            is_active=1,
        )

        def vehicle(mover, plate):
            return Vehicle.objects.create(
                user=mover.user,
                mover=mover,
                plate_number=plate,
                max_weight_capacity_kg=Decimal("50"),
                max_volume_capacity_m3=Decimal("10"),
                body_type=1,
            )

        cls.truck = vehicle(cls.mover, "TRK-1")
        cls.second_truck = vehicle(cls.mover, "TRK-2")
        cls.rival_truck = vehicle(cls.rival_mover, "RIV-1")

    def login(self, role, username):
        client = APIClient()
        response = client.post(
            f"/api/{role}/login/",
            {"username": username, "password": PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return client

    def setUp(self):
        self.api = self.login("movers", "carrier_manager")
        self.rival_api = self.login("movers", "carrier_rival")

    def add_driver(self, api=None, **fields):
        payload = {
            "full_name": "Dan Driver",
            "phone_number": "0917 000 0555",
            "licence_number": "n01-23-456789",
        } | fields
        return (api or self.api).post("/api/movers/drivers/", payload, format="json")

    def assigned_order(self):
        buyer = self.login("businesses", "carrier_buyer")
        response = buyer.post(
            "/api/businesses/orders/",
            {
                "listing_id": self.listing.pk,
                "quantity_kg": "5",
                "delivery_company_id": self.mover.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["order_id"]

    def start_trip(self, driver_id, vehicle_id, order_id=None):
        return self.api.post(
            "/api/movers/trips/",
            {
                "driver_id": driver_id,
                "vehicle_id": vehicle_id,
                "order_ids": [order_id or self.assigned_order()],
            },
            format="json",
        )

    def test_manager_adds_edits_and_removes_their_drivers(self):
        created = self.add_driver()
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["phone_number"], "+639170000555")
        self.assertEqual(created.data["licence_number"], "N01-23-456789")
        url = f"/api/movers/drivers/{created.data['driver_id']}/"
        edited = self.api.patch(url, {"full_name": "Daniel Driver"}, format="json")
        self.assertEqual(edited.status_code, 200, edited.data)
        self.assertEqual(
            [d["full_name"] for d in self.api.get("/api/movers/drivers/").data],
            ["Daniel Driver"],
        )
        self.assertEqual(self.api.delete(url).status_code, 204)
        self.assertEqual(self.api.get("/api/movers/drivers/").data, [])
        # A removed Driver's licence can be added again.
        self.assertEqual(self.add_driver().status_code, 201)

    def test_drivers_are_private_to_their_mover(self):
        driver_id = self.add_driver().data["driver_id"]
        url = f"/api/movers/drivers/{driver_id}/"
        self.assertEqual(self.rival_api.get("/api/movers/drivers/").data, [])
        self.assertEqual(self.rival_api.get(url).status_code, 404)
        self.assertEqual(
            self.rival_api.patch(url, {"full_name": "X"}, format="json").status_code,
            404,
        )
        self.assertEqual(self.rival_api.delete(url).status_code, 404)
        # Another Mover may employ someone with the same licence.
        self.assertEqual(self.add_driver(api=self.rival_api).status_code, 201)

    def test_driver_fields_are_validated(self):
        self.add_driver()
        duplicate = self.add_driver(licence_number="N01-23-456789 ")
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("licence_number", duplicate.data)
        blank = self.add_driver(full_name="  ", licence_number="OTHER")
        self.assertEqual(blank.status_code, 400)
        self.assertIn("full_name", blank.data)

    def test_trip_needs_one_of_the_movers_drivers_and_vehicles(self):
        order_id = self.assigned_order()
        missing = self.api.post(
            "/api/movers/trips/",
            {"vehicle_id": self.truck.pk, "order_ids": [order_id]},
            format="json",
        )
        self.assertEqual(missing.status_code, 400)
        self.assertIn("driver_id", missing.data)
        rival_driver = self.add_driver(api=self.rival_api).data["driver_id"]
        self.assertEqual(
            self.start_trip(rival_driver, self.truck.pk, order_id).status_code, 404
        )
        driver_id = self.add_driver().data["driver_id"]
        self.assertEqual(
            self.start_trip(driver_id, self.rival_truck.pk, order_id).status_code, 404
        )
        trip = self.start_trip(driver_id, self.truck.pk, order_id)
        self.assertEqual(trip.status_code, 201, trip.data)
        self.assertEqual(trip.data["driver_id"], driver_id)
        self.assertEqual(trip.data["driver_name"], "Dan Driver")
        self.assertEqual(trip.data["vehicle_id"], self.truck.pk)
        self.assertEqual(trip.data["planned_by"], self.manager.pk)

    def test_a_driver_or_vehicle_is_on_one_trip_in_progress_at_a_time(self):
        driver_id = self.add_driver().data["driver_id"]
        other_driver = self.add_driver(full_name="Eve", licence_number="E-1").data[
            "driver_id"
        ]
        first = self.start_trip(driver_id, self.truck.pk)
        self.assertEqual(first.status_code, 201, first.data)
        same_driver = self.start_trip(driver_id, self.second_truck.pk)
        self.assertEqual(same_driver.status_code, 409)
        self.assertEqual(same_driver.data["detail"], "Driver has an active trip.")
        same_vehicle = self.start_trip(other_driver, self.truck.pk)
        self.assertEqual(same_vehicle.status_code, 409)
        self.assertEqual(same_vehicle.data["detail"], "Vehicle has an active trip.")
        self.assertEqual(
            self.api.delete(f"/api/movers/drivers/{driver_id}/").status_code, 409
        )
        trip_url = f"/api/movers/trips/{first.data['trip_id']}/"
        for status in (2, 3):
            self.api.patch(trip_url, {"trip_status": status}, format="json")
        # Once the Trip is completed, the Carrier is free again.
        self.assertEqual(
            self.start_trip(driver_id, self.second_truck.pk).status_code, 201
        )

    def test_the_database_refuses_a_double_booked_driver(self):
        driver = Driver.objects.create(
            mover=self.mover, full_name="Dan", phone_number="1", licence_number="L"
        )
        DeliveryTrip.objects.create(driver=driver, vehicle=self.truck, trip_status=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            DeliveryTrip.objects.create(
                driver=driver, vehicle=self.second_truck, trip_status=2
            )
        # Completed Trips don't count.
        DeliveryTrip.objects.create(driver=driver, vehicle=self.truck, trip_status=3)

    def test_trips_from_before_drivers_still_list(self):
        order_id = self.assigned_order()
        trip = DeliveryTrip.objects.create(
            planned_by=self.manager, vehicle=self.truck, trip_status=1
        )
        from movers.models import DeliveryAssignment, TripManifest

        DeliveryAssignment.objects.filter(order_id=order_id).update(trip=trip)
        TripManifest.objects.create(trip=trip, order_id=order_id, dropoff_sequence=1)
        listed = self.api.get("/api/movers/trips/").data[0]
        self.assertEqual(listed["trip_id"], trip.pk)
        self.assertIsNone(listed["driver_id"])
        self.assertIsNone(listed["driver_name"])
        self.assertEqual(listed["planned_by"], self.manager.pk)
