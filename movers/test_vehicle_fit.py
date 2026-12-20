"""Capstone ticket 34: Movers see which of their Vehicles an Open Delivery or
a Consolidation Group fits, from the weight cap their Mover Manager set."""

import os
from decimal import Decimal
from unittest import skipUnless

from django.test import SimpleTestCase
from django.utils import timezone

from movers.models import Vehicle, WeightThreshold
from movers.open_delivery_filters import NO_VEHICLES
from movers.test_consolidation_groups import ConsolidationTestBase
from movers.vehicle_fit import fits_vehicles
from shared.models import Notification

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
OPEN = "/api/movers/open-deliveries/"
SAVED = "/api/movers/open-deliveries/filters/"


def vehicle(vehicle_id, cap, model="Isuzu Elf", plate="NBC 1234"):
    return Vehicle(
        vehicle_id=vehicle_id,
        truck_model=model,
        plate_number=plate,
        max_weight_capacity_kg=None if cap is None else Decimal(cap),
    )


class FitsVehiclesRuleTests(SimpleTestCase):
    def test_a_load_fits_each_vehicle_whose_cap_holds_it_snuggest_first(self):
        elf = vehicle(1, "1000.00")
        van = vehicle(2, "500.00", model="L300", plate="NBC 5678")
        tricycle = vehicle(3, "150.00", model="Tricycle", plate="AB 12")
        self.assertEqual(
            fits_vehicles(Decimal("420.00"), [elf, van, tricycle]),
            [
                {
                    "vehicle_id": 2,
                    "name": "L300",
                    "plate_number": "NBC 5678",
                    "max_weight_capacity_kg": Decimal("500.00"),
                    "load_kg": Decimal("420.00"),
                },
                {
                    "vehicle_id": 1,
                    "name": "Isuzu Elf",
                    "plate_number": "NBC 1234",
                    "max_weight_capacity_kg": Decimal("1000.00"),
                    "load_kg": Decimal("420.00"),
                },
            ],
        )

    def test_a_load_over_every_cap_fits_none(self):
        self.assertEqual(fits_vehicles(Decimal("1000.01"), [vehicle(1, "1000")]), [])
        self.assertEqual(fits_vehicles(Decimal("5"), []), [])

    def test_a_load_exactly_at_the_cap_fits(self):
        [fit] = fits_vehicles(Decimal("1000.00"), [vehicle(1, "1000.00")])
        self.assertEqual(fit["vehicle_id"], 1)

    def test_a_deleted_vehicle_or_one_without_a_cap_is_left_out(self):
        gone = vehicle(1, "1000")
        gone.deleted_at = timezone.now()
        self.assertEqual(fits_vehicles(Decimal("5"), [gone, vehicle(2, None)]), [])

    def test_a_vehicle_without_a_model_is_named_by_its_plate(self):
        [fit] = fits_vehicles(Decimal("5"), [vehicle(1, "10", model="")])
        self.assertEqual(fit["name"], "NBC 1234")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FitsVehiclesApiTests(ConsolidationTestBase):
    """Haul Co runs an L300 (30 kg cap here, the Listing has 100 kg) and an
    Elf (50 kg); Rival Co has no Vehicles."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.l300 = Vehicle.objects.create(
            mover=cls.haul,
            truck_model="L300",
            plate_number="NBC 5678",
            max_weight_capacity_kg=Decimal("30.00"),
            max_volume_capacity_m3=Decimal("6.00"),
        )
        cls.elf = Vehicle.objects.create(
            mover=cls.haul,
            truck_model="Isuzu Elf",
            plate_number="NBC 1234",
            max_weight_capacity_kg=Decimal("50.00"),
            max_volume_capacity_m3=Decimal("12.00"),
        )

    def open_list(self, api=None, **params):
        response = (api or self.haul_api).get(OPEN, params)
        self.assertEqual(response.status_code, 200, response.data)
        return {item["order_id"]: item for item in response.data}

    def fit_ids(self, item):
        return [fit["vehicle_id"] for fit in item["fits_vehicles"]]

    def test_each_open_delivery_lists_the_vehicles_it_fits(self):
        light = self.order(kg="20.00", days=1)
        at_cap = self.order(kg="30.00", days=9)
        heavy = self.order(kg="40.00", days=20)
        listed = self.open_list()
        self.assertEqual(self.fit_ids(listed[light]), [self.l300.pk, self.elf.pk])
        self.assertEqual(self.fit_ids(listed[at_cap]), [self.l300.pk, self.elf.pk])
        self.assertEqual(self.fit_ids(listed[heavy]), [self.elf.pk])
        self.assertEqual(
            listed[heavy]["fits_vehicles"][0],
            {
                "vehicle_id": self.elf.pk,
                "name": "Isuzu Elf",
                "plate_number": "NBC 1234",
                "max_weight_capacity_kg": Decimal("50.00"),
                "load_kg": Decimal("40.00"),
            },
        )
        # A Mover with no Vehicles: nothing fits.
        self.assertEqual(self.open_list(self.rival_api)[light]["fits_vehicles"], [])

    def test_a_deleted_vehicle_is_left_out(self):
        order_id = self.order(kg="40.00")
        Vehicle.objects.filter(pk=self.elf.pk).update(deleted_at=timezone.now())
        self.assertEqual(self.open_list()[order_id]["fits_vehicles"], [])

    def test_a_consolidation_group_lists_the_vehicles_its_total_fits(self):
        self.order(kg="20.00", days=1)
        self.order(kg="20.00", days=2)
        [group] = self.groups()
        self.assertEqual(self.fit_ids(group), [self.elf.pk])
        self.assertEqual(group["fits_vehicles"][0]["load_kg"], Decimal("40.00"))
        # Each Delivery in it shows its own fit, as in the single list.
        for item in group["deliveries"]:
            self.assertEqual(self.fit_ids(item), [self.l300.pk, self.elf.pk])
        self.assertEqual(self.groups(self.rival_api)[0]["fits_vehicles"], [])

    def test_a_group_heavier_than_every_vehicle_fits_none(self):
        self.order(kg="30.00", days=1)
        self.order(kg="30.00", days=2)
        [group] = self.groups()
        self.assertEqual(group["fits_vehicles"], [])

    def test_the_filter_keeps_open_deliveries_that_fit_one_of_my_vehicles(self):
        Vehicle.objects.filter(pk=self.elf.pk).update(max_weight_capacity_kg=40)
        light = self.order(kg="10.00", days=1)
        at_cap = self.order(kg="40.00", days=9)
        self.order(kg="45.00", days=20)
        # At or under the largest cap (the Elf's 40 kg) fits one.
        self.assertEqual(list(self.open_list(fits_my_vehicles="true")), [light, at_cap])
        # "false" or empty is no filter.
        self.assertEqual(len(self.open_list(fits_my_vehicles="false")), 3)
        self.assertEqual(len(self.open_list(fits_my_vehicles="")), 3)
        # Without the Elf, only the L300's 30 kg counts.
        Vehicle.objects.filter(pk=self.elf.pk).update(deleted_at=timezone.now())
        self.assertEqual(list(self.open_list(fits_my_vehicles="true")), [light])
        refused = self.haul_api.get(OPEN, {"fits_my_vehicles": "maybe"})
        self.assertEqual(refused.status_code, 400)
        self.assertIn("fits_my_vehicles", refused.data)

    def test_a_mover_without_vehicles_is_told_why_the_filter_fails(self):
        self.order()
        response = self.rival_api.get(OPEN, {"fits_my_vehicles": "true"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["fits_my_vehicles"], [NO_VEHICLES])
        saved = self.rival_api.put(SAVED, {"fits_my_vehicles": True}, format="json")
        self.assertEqual(saved.status_code, 400)
        self.assertEqual(saved.data["fits_my_vehicles"], [NO_VEHICLES])

    def test_the_filter_is_saved_like_the_others(self):
        self.assertIsNone(self.haul_api.get(SAVED).data["fits_my_vehicles"])
        response = self.haul_api.put(
            SAVED, {"fits_my_vehicles": True, "max_km": "40"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIs(response.data["fits_my_vehicles"], True)
        self.assertIs(self.haul_api.get(SAVED).data["fits_my_vehicles"], True)
        # Saving it off clears it.
        self.haul_api.put(SAVED, {"fits_my_vehicles": False}, format="json")
        self.assertIsNone(self.haul_api.get(SAVED).data["fits_my_vehicles"])

    def test_a_saved_fit_filter_hears_of_ready_loads_that_fit_as_one_load(self):
        WeightThreshold.objects.create(province="Pampanga", threshold_kg="30.00")
        self.haul.open_delivery_filters = {"fits_my_vehicles": True}
        self.haul.save(update_fields=["open_delivery_filters"])

        def accepted(kg, days):
            with self.captureOnCommitCallbacks(execute=True):
                return self.order(kg=kg, days=days)

        def heard(mover):
            return Notification.objects.filter(user=mover.user, kind="load.ready")

        # 30 + 30 kg: each Delivery fits the Elf, the Ready Load does not.
        accepted("30.00", 1)
        accepted("30.00", 2)
        self.assertEqual(heard(self.haul).count(), 0)
        self.assertEqual(heard(self.rival).count(), 1)
        # With a bigger truck the same Ready Load fits; a new group is heard.
        Vehicle.objects.create(
            mover=self.haul,
            truck_model="Forward",
            plate_number="NBC 9012",
            max_weight_capacity_kg=Decimal("80.00"),
            max_volume_capacity_m3=Decimal("20.00"),
        )
        accepted("10.00", 3)
        self.assertEqual(heard(self.haul).count(), 1)
