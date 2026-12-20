"""Capstone ticket 31: the Mover app saves its own stop order on a Trip.

PUT /api/movers/v3/trips/{id}/stops/ takes the pickup order and, if sent,
the drop-off order of a Planned Trip of the Mover's. The Trip then says the
stop order is the Mover's; a later "Suggest stop order" replaces it only when
asked. Places and the fake router are those of test_route_optimization.
"""

import os
from unittest import skipUnless

from movers.test_route_optimization import RouteTestBase

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class MoverStopOrderTests(RouteTestBase):
    def planned_trip(self):
        manila, malolos = self.two_deliveries()
        response = self.plan([manila, malolos])
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["trip_id"], manila, malolos

    def save(self, trip_id, api=None, **body):
        return (api or self.haul_api).put(
            f"/api/movers/v3/trips/{trip_id}/stops/", body, format="json"
        )

    def listed(self, trip_id):
        trips = self.haul_api.get("/api/movers/trips/").data
        return next(trip for trip in trips if trip["trip_id"] == trip_id)

    def test_the_mover_saves_their_own_pickup_and_drop_off_order(self):
        trip_id, manila, malolos = self.planned_trip()
        response = self.save(
            trip_id, pickup_order_ids=[manila, malolos], order_ids=[malolos, manila]
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["pickup_order_ids"], [manila, malolos])
        self.assertEqual(response.data["order_ids"], [malolos, manila])
        self.assertEqual(response.data["stop_order_source"], "mover")
        # A Mover's order is not a suggestion: no suggested route or minutes.
        self.assertIsNone(response.data["route"])
        trip = self.listed(trip_id)
        self.assertEqual(trip["stop_order_source"], "mover")
        self.assertEqual(
            [
                (stop["order_id"], stop["pickup_sequence"], stop["dropoff_sequence"])
                for stop in trip["stops"]
            ],
            [(malolos, 2, 1), (manila, 1, 2)],
        )
        self.assertEqual(self.matrix_calls, 0)

    def test_every_order_on_the_trip_must_appear_once(self):
        trip_id, manila, malolos = self.planned_trip()
        other = self.chosen()
        for body in (
            {"pickup_order_ids": [manila]},
            {"pickup_order_ids": [manila, manila]},
            {"pickup_order_ids": [manila, malolos, other]},
            {"pickup_order_ids": [manila, other]},
            {"pickup_order_ids": []},
            {"pickup_order_ids": [manila, malolos], "order_ids": [malolos]},
            {"order_ids": [malolos, manila]},
        ):
            with self.subTest(body=body):
                response = self.save(trip_id, **body)
                self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(
            self.save(trip_id, pickup_order_ids=[manila, manila]).data,
            {"pickup_order_ids": ["List every Order on this Trip once."]},
        )
        trip = self.listed(trip_id)
        self.assertIsNone(trip["pickup_order_ids"])
        self.assertEqual(trip["order_ids"], [manila, malolos])

    def test_left_out_the_drop_off_order_stays(self):
        trip_id, manila, malolos = self.planned_trip()
        response = self.save(trip_id, pickup_order_ids=[malolos, manila])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["pickup_order_ids"], [malolos, manila])
        self.assertEqual(response.data["order_ids"], [manila, malolos])

    def test_only_a_planned_trip_of_the_movers_own_can_be_reordered(self):
        trip_id, manila, malolos = self.planned_trip()
        body = {"pickup_order_ids": [malolos, manila]}
        self.assertEqual(
            self.save(trip_id, api=self.rival_api, **body).status_code, 404
        )
        self.assertEqual(self.save(999999, **body).status_code, 404)
        self.assertEqual(
            self.buyer_api.put(
                f"/api/movers/v3/trips/{trip_id}/stops/", body, format="json"
            ).status_code,
            401,
        )
        self.mover_step(malolos, "picked-up")
        response = self.save(trip_id, **body)
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(
            response.data["detail"], "Only a Planned Trip's stop order can be changed."
        )
        self.assertIsNone(self.listed(trip_id)["pickup_order_ids"])

    def test_suggest_after_saving_replaces_the_movers_order_only_when_asked(self):
        trip_id, manila, malolos = self.planned_trip()
        self.save(trip_id, pickup_order_ids=[manila, malolos])
        # Reading the Trip never asks the router or changes the order.
        self.assertEqual(self.listed(trip_id)["pickup_order_ids"], [manila, malolos])
        self.assertEqual(self.matrix_calls, 0)
        response = self.haul_api.post(f"/api/movers/v3/trips/{trip_id}/optimize/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["optimized"])
        self.assertEqual(response.data["stop_order_source"], "suggested")
        self.assertEqual(response.data["pickup_order_ids"], [malolos, manila])
        self.assertEqual(response.data["route"]["total_minutes"], 70)

    def test_changing_a_suggested_order_makes_it_the_movers(self):
        manila, malolos = self.two_deliveries()
        trip_id = self.plan([manila, malolos], optimize=True).data["trip_id"]
        self.assertEqual(self.listed(trip_id)["stop_order_source"], "suggested")
        response = self.save(trip_id, pickup_order_ids=[manila, malolos])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["stop_order_source"], "mover")
        self.assertEqual(response.data["pickup_order_ids"], [manila, malolos])
        # The suggestion's route and minutes no longer fit the order.
        self.assertIsNone(response.data["route"])

    def test_saving_the_suggested_order_as_it_is_keeps_the_suggestion(self):
        manila, malolos = self.two_deliveries()
        trip_id = self.plan([manila, malolos], optimize=True).data["trip_id"]
        response = self.save(
            trip_id, pickup_order_ids=[malolos, manila], order_ids=[malolos, manila]
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["stop_order_source"], "suggested")
        self.assertEqual(response.data["route"]["total_minutes"], 70)

    def test_a_delivery_leaving_keeps_the_movers_pickup_order(self):
        trip_id, manila, malolos = self.planned_trip()
        self.save(trip_id, pickup_order_ids=[manila, malolos])
        released = self.haul_api.post(f"/api/movers/v3/deliveries/{manila}/release/")
        self.assertEqual(released.status_code, 200, released.data)
        trip = self.listed(trip_id)
        self.assertEqual(trip["order_ids"], [malolos])
        self.assertEqual(trip["pickup_order_ids"], [malolos])
        self.assertEqual(trip["stop_order_source"], "mover")
