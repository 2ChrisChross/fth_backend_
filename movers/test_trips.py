"""Architecture ticket 04: the Trip module plans a Trip and follows its
Deliveries; both Trip routes are thin fronts to it.

The module is tested without HTTP: planning, each coded refusal, and the
weight rule at the cap (``vehicle_fit``). One HTTP test per route shows it
answers as before, with the refusal's ``code`` added.
"""

import os
from decimal import Decimal
from unittest import skipUnless

from django.utils import timezone

from movers.models import (
    TRIP_PLANNED,
    Delivery,
    DeliveryAssignment,
    DeliveryTrip,
    Driver,
    TripManifest,
    Vehicle,
)
from movers.test_trips_v3 import TripsV3TestBase
from movers.trips import (
    ALREADY_ON_TRIP,
    CARRIER_BUSY,
    CARRIER_NOT_YOURS,
    NOT_YOUR_DELIVERY,
    OVER_WEIGHT,
    TripPlan,
    TripRefused,
    plan_trip,
    plan_v1_trip,
)

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"

V3_OVER_WEIGHT = "These Deliveries exceed the vehicle's weight cap."
V3_NOT_FOR_A_TRIP = (
    "Each order must be a Delivery you chose that is not picked up or on a Trip yet."
)
V1_OVER_WEIGHT = "Orders exceed vehicle weight capacity."
V1_NOT_AVAILABLE = "Orders are not available to this company."


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class TripModuleTestBase(TripsV3TestBase):
    """Haul Co's 25 kg truck and Driver Dan (TripsV3TestBase), a second
    Carrier, and a Driver and Vehicle of the rival Mover's."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.van = Vehicle.objects.create(
            user=cls.haul.user,
            mover=cls.haul,
            plate_number="VAN 1",
            max_weight_capacity_kg=Decimal("25"),
            max_volume_capacity_m3=Decimal("5"),
            body_type=1,
        )
        cls.eve = Driver.objects.create(
            mover=cls.haul, full_name="Eve", phone_number="2", licence_number="E"
        )
        cls.rival_driver = Driver.objects.create(
            mover=cls.rival, full_name="Rae", phone_number="3", licence_number="R"
        )
        cls.rival_truck = Vehicle.objects.create(
            user=cls.rival.user,
            mover=cls.rival,
            plate_number="RIV 1",
            max_weight_capacity_kg=Decimal("100"),
            max_volume_capacity_m3=Decimal("10"),
            body_type=1,
        )

    def trip_plan(self, order_ids, driver=None, vehicle=None, **extra):
        return TripPlan(
            driver_id=(driver or self.driver).pk,
            vehicle_id=(vehicle or self.truck).pk,
            order_ids=order_ids,
            **extra,
        )

    def plan_v3(self, order_ids, mover=None, **carrier):
        mover = mover or self.haul
        return plan_trip(
            mover.user, mover, self.trip_plan(order_ids, **carrier), timezone.now()
        )

    def refused(self, plan, *args, **kwargs):
        with self.assertRaises(TripRefused) as caught:
            plan(*args, **kwargs)
        return caught.exception

    def v1_order(self, quantity="5"):
        """A v1 Order the Buyer gave Haul Co (a DeliveryAssignment)."""
        response = self.buyer_api.post(
            "/api/businesses/orders/",
            {
                "listing_id": self.listing.pk,
                "quantity_kg": quantity,
                "delivery_company_id": self.haul.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["order_id"]

    def plan_v1(self, order_ids, mover=None, **carrier):
        mover = mover or self.haul
        return plan_v1_trip(
            mover.user, mover, self.trip_plan(order_ids, **carrier), timezone.now()
        )


class TripModuleV3Tests(TripModuleTestBase):
    def test_plans_a_trip_in_the_movers_order(self):
        first, second = self.chosen_order("10.00"), self.chosen_order("10.00")

        planned = self.plan_v3([second, first])

        trip = planned.trip
        self.assertEqual(trip.trip_status, TRIP_PLANNED)
        self.assertEqual(trip.driver, self.driver)
        self.assertEqual(trip.vehicle, self.truck)
        self.assertEqual(trip.planned_by, self.haul.user)
        self.assertEqual(trip.weight_utilization_pct, Decimal("80.00"))
        self.assertEqual(
            list(
                TripManifest.objects.filter(trip=trip)
                .order_by("dropoff_sequence")
                .values_list("order_id", "dropoff_sequence")
            ),
            [(second, 1), (first, 2)],
        )
        self.assertEqual(
            set(Delivery.objects.filter(trip=trip).values_list("order_id", flat=True)),
            {first, second},
        )
        # No suggestion was asked for (ADR 0007): the Mover's order stands.
        self.assertFalse(planned.suggestion.optimized)

    def test_a_load_exactly_at_the_cap_fits(self):
        orders = [self.chosen_order("15.00"), self.chosen_order("10.00")]

        trip = self.plan_v3(orders).trip

        self.assertEqual(trip.weight_utilization_pct, Decimal("100.00"))

    def test_one_kg_over_the_cap_is_refused(self):
        orders = [self.chosen_order("16.00"), self.chosen_order("10.00")]

        refusal = self.refused(self.plan_v3, orders)

        self.assertEqual(refusal.code, OVER_WEIGHT)
        self.assertEqual(refusal.message, V3_OVER_WEIGHT)
        self.assertEqual((refusal.status_code, refusal.field), (400, "order_ids"))
        self.assertFalse(DeliveryTrip.objects.exists())
        self.assertFalse(Delivery.objects.filter(trip__isnull=False).exists())

    def test_a_delivery_the_mover_did_not_choose_is_refused(self):
        unchosen = self.accepted_order()
        rivals = self.accepted_order()
        self.rival_api.post(f"/api/movers/open-deliveries/{rivals}/choose/")

        for order_id in (unchosen, rivals, 999999):
            with self.subTest(order_id=order_id):
                refusal = self.refused(self.plan_v3, [order_id])
                self.assertEqual(refusal.code, NOT_YOUR_DELIVERY)
                self.assertEqual(refusal.message, V3_NOT_FOR_A_TRIP)
                self.assertEqual(refusal.status_code, 400)
                self.assertEqual(refusal.field, "order_ids")

    def test_a_delivery_already_on_a_trip_is_refused(self):
        order_id = self.chosen_order()
        self.plan_v3([order_id])

        refusal = self.refused(
            self.plan_v3, [order_id], driver=self.eve, vehicle=self.van
        )

        self.assertEqual(refusal.code, ALREADY_ON_TRIP)
        self.assertEqual(refusal.message, V3_NOT_FOR_A_TRIP)
        self.assertEqual((refusal.status_code, refusal.field), (400, "order_ids"))

    def test_a_picked_up_delivery_is_already_on_a_trip(self):
        order_id = self.chosen_order()
        self.plan_v3([order_id])
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)

        refusal = self.refused(
            self.plan_v3, [order_id], driver=self.eve, vehicle=self.van
        )

        self.assertEqual(refusal.code, ALREADY_ON_TRIP)

    def test_a_driver_or_vehicle_of_another_mover_is_refused(self):
        order_id = self.chosen_order()
        for carrier, message in (
            ({"driver": self.rival_driver}, "No Driver matches the given query."),
            ({"vehicle": self.rival_truck}, "No Vehicle matches the given query."),
        ):
            with self.subTest(**carrier):
                refusal = self.refused(self.plan_v3, [order_id], **carrier)
                self.assertEqual(refusal.code, CARRIER_NOT_YOURS)
                self.assertEqual(refusal.message, message)
                # Today's status: the Carrier is not found among the Mover's.
                self.assertEqual((refusal.status_code, refusal.field), (404, None))

    def test_a_removed_vehicle_is_not_the_movers_carrier(self):
        order_id = self.chosen_order()
        Vehicle.objects.filter(pk=self.van.pk).update(deleted_at=timezone.now())

        refusal = self.refused(self.plan_v3, [order_id], vehicle=self.van)

        self.assertEqual(refusal.code, CARRIER_NOT_YOURS)

    def test_a_busy_carrier_is_refused(self):
        self.plan_v3([self.chosen_order()])
        order_id = self.chosen_order()

        for carrier, message in (
            ({"vehicle": self.van}, "Driver has an active trip."),
            ({"driver": self.eve}, "Vehicle has an active trip."),
        ):
            with self.subTest(message=message):
                refusal = self.refused(self.plan_v3, [order_id], **carrier)
                self.assertEqual(refusal.code, CARRIER_BUSY)
                self.assertEqual(refusal.message, message)
                self.assertEqual((refusal.status_code, refusal.field), (409, None))


class TripModuleV1Tests(TripModuleTestBase):
    def test_plans_a_v1_trip(self):
        first, second = self.v1_order("5"), self.v1_order("10")

        trip = self.plan_v1([second, first])

        self.assertEqual(trip.weight_utilization_pct, Decimal("60.00"))
        self.assertEqual(
            list(
                TripManifest.objects.filter(trip=trip)
                .order_by("dropoff_sequence")
                .values_list("order_id", flat=True)
            ),
            [second, first],
        )
        self.assertEqual(
            set(
                DeliveryAssignment.objects.filter(trip=trip).values_list(
                    "order_id", flat=True
                )
            ),
            {first, second},
        )

    def test_a_v1_load_exactly_at_the_cap_fits_and_one_kg_over_does_not(self):
        at_cap = [self.v1_order("15"), self.v1_order("10")]
        self.assertEqual(self.plan_v1(at_cap).weight_utilization_pct, Decimal("100.00"))

        over = [self.v1_order("16"), self.v1_order("10")]
        refusal = self.refused(self.plan_v1, over, driver=self.eve, vehicle=self.van)
        self.assertEqual(refusal.code, OVER_WEIGHT)
        self.assertEqual(refusal.message, V1_OVER_WEIGHT)
        self.assertEqual((refusal.status_code, refusal.field), (400, "order_ids"))

    def test_v1_refusals_name_their_code_with_todays_message(self):
        on_trip = self.v1_order()
        self.plan_v1([on_trip])

        refusal = self.refused(
            self.plan_v1, [on_trip], driver=self.eve, vehicle=self.van
        )
        self.assertEqual(refusal.code, ALREADY_ON_TRIP)
        self.assertEqual(refusal.message, V1_NOT_AVAILABLE)

        refusal = self.refused(
            self.plan_v1, [999999], driver=self.eve, vehicle=self.van
        )
        self.assertEqual(refusal.code, NOT_YOUR_DELIVERY)
        self.assertEqual(refusal.message, V1_NOT_AVAILABLE)

        refusal = self.refused(
            self.plan_v1, [self.v1_order()], driver=self.rival_driver
        )
        self.assertEqual(refusal.code, CARRIER_NOT_YOURS)


class TripRoutesAnswerAsTodayTests(TripModuleTestBase):
    """Each route renders the module's answers: today's status and body,
    with the refusal's ``code`` added."""

    def post(self, url, order_ids, **carrier):
        return self.haul_api.post(
            url,
            {
                "driver_id": carrier.get("driver", self.driver).pk,
                "vehicle_id": carrier.get("vehicle", self.truck).pk,
                "order_ids": order_ids,
            },
            format="json",
        )

    def test_the_v3_route(self):
        url = "/api/movers/v3/trips/"
        over = self.post(url, [self.chosen_order("16.00"), self.chosen_order("10.00")])
        self.assertEqual(over.status_code, 400)
        self.assertEqual(
            over.json(), {"order_ids": [V3_OVER_WEIGHT], "code": OVER_WEIGHT}
        )
        foreign = self.post(url, [self.accepted_order()])
        self.assertEqual(foreign.status_code, 400)
        self.assertEqual(
            foreign.json(),
            {"order_ids": [V3_NOT_FOR_A_TRIP], "code": NOT_YOUR_DELIVERY},
        )
        not_yours = self.post(url, [self.chosen_order()], driver=self.rival_driver)
        self.assertEqual(not_yours.status_code, 404)
        self.assertEqual(
            not_yours.json(),
            {"detail": "No Driver matches the given query.", "code": CARRIER_NOT_YOURS},
        )

        order_id = self.chosen_order()
        planned = self.post(url, [order_id])
        self.assertEqual(planned.status_code, 201, planned.data)
        self.assertEqual(planned.data["flow"], "v3")
        self.assertEqual(planned.data["order_ids"], [order_id])
        self.assertEqual(planned.data["weight_utilization_pct"], Decimal("40.00"))
        self.assertIs(planned.data["optimized"], False)

        again = self.post(url, [order_id], driver=self.eve, vehicle=self.van)
        self.assertEqual(again.status_code, 400)
        self.assertEqual(
            again.json(), {"order_ids": [V3_NOT_FOR_A_TRIP], "code": ALREADY_ON_TRIP}
        )
        busy = self.post(url, [self.chosen_order()])
        self.assertEqual(busy.status_code, 409)
        self.assertEqual(
            busy.json(), {"detail": "Driver has an active trip.", "code": CARRIER_BUSY}
        )

    def test_the_v1_route(self):
        url = "/api/movers/trips/"
        over = self.post(url, [self.v1_order("16"), self.v1_order("10")])
        self.assertEqual(over.status_code, 400)
        self.assertEqual(
            over.json(), {"order_ids": [V1_OVER_WEIGHT], "code": OVER_WEIGHT}
        )

        order_id = self.v1_order()
        planned = self.post(url, [order_id])
        self.assertEqual(planned.status_code, 201, planned.data)
        self.assertEqual(planned.data["flow"], "v1")
        self.assertEqual(planned.data["order_ids"], [order_id])
        self.assertEqual(planned.data["weight_utilization_pct"], Decimal("20.00"))
        self.assertNotIn("optimized", planned.data)

        again = self.post(url, [order_id], driver=self.eve, vehicle=self.van)
        self.assertEqual(again.status_code, 400)
        self.assertEqual(
            again.json(), {"order_ids": [V1_NOT_AVAILABLE], "code": ALREADY_ON_TRIP}
        )
        listed = self.haul_api.get("/api/movers/trips/").data
        self.assertEqual(
            [trip["trip_id"] for trip in listed], [planned.data["trip_id"]]
        )
