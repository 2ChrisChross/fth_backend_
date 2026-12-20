"""Editing a Farm's address keeps its crop calendars' pickup address
(capstone ticket 30): the Farm's crop calendars follow it to the new address,
so Buyers can still order; and a repair command fixes calendars left behind
on an old address."""

import io
import json
import os
import uuid
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth.hashers import make_password
from django.core.management import CommandError, call_command
from django.test import TestCase
from rest_framework.test import APIClient

from businesses.models import BulkBuyer, OrderReservation
from farmers.models import Crop, CropCalendar, CropType, Farm, MarketplaceListing
from shared.models import Address, AuditLog, Order, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "TestPassword!482"
PIN = "15.1450, 120.5887"


def account(username, role):
    return User.objects.create(
        username=username,
        password_hash=make_password(PASSWORD),
        role=resolve_enum_order_id("role", role),
        is_verified=1,
    )


def signed_in(section, user):
    client = APIClient()
    response = client.post(
        f"/api/{section}/login/",
        {"username": user.username, "password": PASSWORD},
        format="json",
    )
    assert response.status_code == 200, response.data
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    return client


def farm_address(**fields):
    values = {
        "street_address": "Purok 2",
        "barangay": "San Jose",
        "municipality_city": "San Fernando",
        "province": "Pampanga",
        "postal_code": "2000",
        "country": "Philippines",
        "gps_coordinates": None,
        "address_type": "farm",
    }
    values.update(fields)
    return Address.objects.create(**values)


class FarmAddressTestBase(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        self.farmer = account("address_farmer", "Farmer")
        self.farmer_api = signed_in("farmers", self.farmer)
        # The address the Farm was registered with has no map pin.
        self.address = farm_address()
        self.farm = Farm.objects.create(
            user=self.farmer, address=self.address, farm_size_hectares=Decimal("2")
        )
        self.crop_type = CropType.objects.create(
            crop_name="Address tomato", category="vegetable"
        )
        self.crop = Crop.objects.create(
            farm=self.farm, crop_type=self.crop_type, available_stock_kg=Decimal("100")
        )
        self.calendar = CropCalendar.objects.create(
            crop=self.crop, pickup_address=self.address
        )
        self.listing = MarketplaceListing.objects.create(
            crop=self.crop,
            calendar=self.calendar,
            listing_title="Tomatoes",
            listing_price_per_kg=Decimal("40.00"),
            is_active=1,
        )

    def edit_address(self, **address):
        response = self.farmer_api.patch(
            f"/api/farmers/farms/{self.farm.pk}/", {"address": address}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.farm.refresh_from_db()
        self.calendar.refresh_from_db()
        return response


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class FarmAddressEditTests(FarmAddressTestBase):
    def test_after_the_farmer_pins_the_farm_buyers_can_order_from_it(self):
        buyer = account("address_buyer", "Bulk_Buyer")
        BulkBuyer.objects.create(
            user=buyer,
            business_name="Address Buyer",
            address=Address.objects.create(
                street_address="Market", gps_coordinates="14.5995, 120.9842"
            ),
        )
        buyer_api = signed_in("businesses", buyer)

        def propose():
            return buyer_api.post(
                "/api/businesses/v3/orders/",
                {
                    "listing_id": self.listing.pk,
                    "quantity_kg": "10.00",
                    "agreed_price_per_kg": "35.00",
                    "idempotency_key": str(uuid.uuid4()),
                },
                format="json",
            )

        # Only the road router is faked: the map pins are read as in use.
        with patch(
            "shared.routing._request_route", return_value=(30000, 2700)
        ) as router:
            refused = propose()
            self.assertEqual(refused.status_code, 400)
            self.assertIn("no map pin", str(refused.data))
            router.assert_not_called()

            self.edit_address(gps_coordinates=PIN)
            ordered = propose()

        self.assertEqual(ordered.status_code, 201, ordered.data)
        self.assertEqual(router.call_args.args[0], (15.145, 120.5887))

    def test_an_address_only_this_farm_uses_is_changed_where_it_is(self):
        response = self.edit_address(street_address="Purok 5", gps_coordinates=PIN)
        self.assertEqual(self.farm.address_id, self.address.pk)
        self.assertEqual(self.calendar.pickup_address_id, self.address.pk)
        self.address.refresh_from_db()
        self.assertEqual(self.address.street_address, "Purok 5")
        self.assertEqual(self.address.gps_coordinates, PIN)
        # Sub-fields not sent keep their old values.
        self.assertEqual(self.address.barangay, "San Jose")
        self.assertEqual(response.data["address"]["street_address"], "Purok 5")

    def test_the_street_can_be_cleared(self):
        # Capstone ticket 46: the street is optional; blank is stored as "".
        # An edit that leaves it out keeps it.
        self.edit_address(gps_coordinates=PIN)
        self.address.refresh_from_db()
        self.assertEqual(self.address.street_address, "Purok 2")
        for street in ("", "   "):
            with self.subTest(street=street):
                response = self.edit_address(street_address=street)
                self.address.refresh_from_db()
                self.assertEqual(self.address.street_address, "")
                self.assertEqual(response.data["address"]["street_address"], "")
                self.assertEqual(self.address.barangay, "San Jose")

    def test_a_farm_can_be_added_without_a_street(self):
        response = self.farmer_api.post(
            "/api/farmers/farms/",
            {
                "farm_size_hectares": "1.25",
                "address": {
                    "barangay": "San Jose",
                    "municipality_city": "San Fernando",
                    "province": "Pampanga",
                    "postal_code": "2000",
                },
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        farm = Farm.objects.get(pk=response.data["farm_id"])
        self.assertEqual(farm.address.street_address, "")
        for field in ("barangay", "municipality_city", "province"):
            with self.subTest(field=field):
                address = {
                    "barangay": "San Jose",
                    "municipality_city": "San Fernando",
                    "province": "Pampanga",
                    "postal_code": "2000",
                }
                del address[field]
                refused = self.farmer_api.post(
                    "/api/farmers/farms/",
                    {"farm_size_hectares": "1", "address": address},
                    format="json",
                )
                self.assertEqual(refused.status_code, 400)

    def test_an_address_an_order_keeps_is_not_rewritten(self):
        order = Order.objects.create(buyer=account("old_buyer", "Bulk_Buyer"))
        OrderReservation.objects.create(
            order=order, crop=self.crop, pickup_address=self.address
        )
        self.edit_address(street_address="Purok 5", gps_coordinates=PIN)

        self.assertNotEqual(self.farm.address_id, self.address.pk)
        self.assertEqual(self.farm.address.street_address, "Purok 5")
        self.assertEqual(self.farm.address.barangay, "San Jose")
        self.assertEqual(self.farm.address.address_type, "farm")
        self.assertEqual(self.calendar.pickup_address_id, self.farm.address_id)
        self.address.refresh_from_db()
        self.assertEqual(self.address.street_address, "Purok 2")
        self.assertIsNone(self.address.gps_coordinates)

    def test_an_address_another_farm_shares_stays_with_that_farm(self):
        other_farmer = account("neighbour_farmer", "Farmer")
        other_farm = Farm.objects.create(user=other_farmer, address=self.address)
        other_calendar = CropCalendar.objects.create(
            crop=Crop.objects.create(farm=other_farm, crop_type=self.crop_type),
            pickup_address=self.address,
        )
        self.edit_address(gps_coordinates=PIN)

        self.assertNotEqual(self.farm.address_id, self.address.pk)
        self.assertEqual(self.calendar.pickup_address_id, self.farm.address_id)
        other_farm.refresh_from_db()
        other_calendar.refresh_from_db()
        self.assertEqual(other_farm.address_id, self.address.pk)
        self.assertEqual(other_calendar.pickup_address_id, self.address.pk)

    def test_every_crop_calendar_of_the_farm_follows_it(self):
        later_crop = Crop.objects.create(farm=self.farm, crop_type=self.crop_type)
        later = CropCalendar.objects.create(
            crop=later_crop, pickup_address=self.address
        )
        OrderReservation.objects.create(
            order=Order.objects.create(buyer=account("old_buyer", "Bulk_Buyer")),
            crop=self.crop,
            pickup_address=self.address,
        )
        self.edit_address(gps_coordinates=PIN)

        later.refresh_from_db()
        self.assertEqual(self.calendar.pickup_address_id, self.farm.address_id)
        self.assertEqual(later.pickup_address_id, self.farm.address_id)

    def test_a_calendar_with_its_own_pickup_address_is_left_alone(self):
        own = farm_address(street_address="Packing shed", address_type="pickup")
        shed = CropCalendar.objects.create(
            crop=Crop.objects.create(farm=self.farm, crop_type=self.crop_type),
            pickup_address=own,
        )
        self.edit_address(gps_coordinates=PIN)

        shed.refresh_from_db()
        self.assertEqual(shed.pickup_address_id, own.pk)

    def test_editing_only_the_farm_size_leaves_the_address_alone(self):
        response = self.farmer_api.patch(
            f"/api/farmers/farms/{self.farm.pk}/",
            {"farm_size_hectares": "3.5"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.farm.refresh_from_db()
        self.assertEqual(self.farm.address_id, self.address.pk)
        self.assertEqual(self.farm.farm_size_hectares, Decimal("3.50"))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RepairCalendarPickupAddressesTests(FarmAddressTestBase):
    """Calendars left on an old address by the edit before this fix."""

    def setUp(self):
        super().setUp()
        # What the old edit did: a new address for the Farm, the calendar left
        # on the old one.
        self.new_address = farm_address(gps_coordinates=PIN)
        self.farm.address = self.new_address
        self.farm.save(update_fields=["address"])

    def repair(self, *flags):
        out = io.StringIO()
        call_command("repair_calendar_pickup_addresses", *flags, stdout=out)
        self.calendar.refresh_from_db()
        return out.getvalue()

    def test_a_dry_run_counts_them_and_changes_nothing(self):
        out = self.repair("--dry-run")
        self.assertIn("1 crop calendar on 1 Farm", out)
        self.assertIn("Dry run", out)
        self.assertEqual(self.calendar.pickup_address_id, self.address.pk)
        self.assertFalse(
            AuditLog.objects.filter(
                action_type="CALENDAR_PICKUP_ADDRESS_REPAIRED"
            ).exists()
        )

    def test_without_a_flag_it_is_a_dry_run(self):
        self.assertIn("Dry run", self.repair())
        self.assertEqual(self.calendar.pickup_address_id, self.address.pk)

    def test_apply_moves_them_to_the_farm_address_and_audits_it(self):
        out = self.repair("--apply")
        self.assertIn("Moved 1 crop calendar on 1 Farm", out)
        self.assertEqual(self.calendar.pickup_address_id, self.new_address.pk)
        log = AuditLog.objects.get(action_type="CALENDAR_PICKUP_ADDRESS_REPAIRED")
        self.assertEqual(log.user_id, self.farmer.pk)
        self.assertEqual(log.target_table, "CROP_CALENDARS")
        self.assertEqual(log.target_id, self.calendar.pk)
        self.assertEqual(
            json.loads(log.old_values), {"pickup_address_id": self.address.pk}
        )
        self.assertEqual(
            json.loads(log.new_values), {"pickup_address_id": self.new_address.pk}
        )
        self.assertIn("0 crop calendars", self.repair("--dry-run"))

    def test_the_output_has_counts_and_no_names(self):
        self.farmer.first_name = "Ana"
        self.farmer.save(update_fields=["first_name"])
        for flags in (("--dry-run",), ("--apply",)):
            out = self.repair(*flags)
            for private in ("Ana", "address_farmer", "Purok", "San Jose"):
                self.assertNotIn(private, out)

    def test_calendars_with_their_own_pickup_address_are_left_alone(self):
        own = farm_address(street_address="Packing shed", address_type="pickup")
        shed = CropCalendar.objects.create(
            crop=Crop.objects.create(farm=self.farm, crop_type=self.crop_type),
            pickup_address=own,
        )
        current = CropCalendar.objects.create(
            crop=Crop.objects.create(farm=self.farm, crop_type=self.crop_type),
            pickup_address=self.new_address,
        )
        unset = CropCalendar.objects.create(
            crop=Crop.objects.create(farm=self.farm, crop_type=self.crop_type)
        )
        out = self.repair("--apply")
        self.assertIn("Moved 1 crop calendar", out)
        for calendar, address_id in (
            (shed, own.pk),
            (current, self.new_address.pk),
            (unset, None),
        ):
            calendar.refresh_from_db()
            self.assertEqual(calendar.pickup_address_id, address_id)

    def test_calendars_of_a_deleted_farm_or_a_farm_with_no_address_are_left_alone(
        self,
    ):
        from django.utils import timezone

        self.farm.deleted_at = timezone.now()
        self.farm.save(update_fields=["deleted_at"])
        self.assertIn("0 crop calendars", self.repair("--apply"))
        self.assertEqual(self.calendar.pickup_address_id, self.address.pk)
        self.farm.deleted_at = None
        self.farm.address = None
        self.farm.save(update_fields=["deleted_at", "address"])
        self.assertIn("0 crop calendars", self.repair("--apply"))
        self.assertEqual(self.calendar.pickup_address_id, self.address.pk)

    def test_dry_run_and_apply_together_are_refused(self):
        with self.assertRaises(CommandError):
            self.repair("--dry-run", "--apply")
