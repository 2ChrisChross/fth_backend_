"""The demo world: a Farmer with a Farm, two Buyers, a Mover with Vehicles and
Drivers, and Staff. Every account's password is pages.PASSWORD. The second
Buyer has one Strike, so the Strike screens have something to show."""

import uuid
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.utils import timezone

from businesses.models import BulkBuyer
from businesses.order_flow import BUYER_PICKUP, accept, propose, withdraw
from farmers.models import Crop, CropCalendar, CropType, Farm, MarketplaceListing
from movers.models import Driver, Mover, Vehicle
from shared.models import Address, PayoutAccount, PhoneNumber, User
from shared.registration import resolve_enum_order_id

from .pages import PASSWORD, STAFF_USER


def person(username, role, first, last):
    user, _ = User.objects.update_or_create(
        username=username,
        defaults=dict(
            password_hash=make_password(PASSWORD),
            role=resolve_enum_order_id("role", role),
            is_verified=1,
            first_name=first,
            last_name=last,
        ),
    )
    return user


def place(street, barangay, town, gps):
    """An Address in Pampanga, its area named as in the Region III localities
    list, so pages that show only the area (Open Deliveries) show it."""
    return Address.objects.create(
        street_address=street,
        barangay=barangay,
        municipality_city=town,
        province="Pampanga",
        gps_coordinates=gps,
    )


def seed():
    today = timezone.localdate()
    farmer = person("demo_farmer", "Farmer", "Ana", "Dela Cruz")
    # Registration asks every Farmer for a phone number; Profile shows it.
    PhoneNumber.objects.update_or_create(
        user=farmer,
        defaults=dict(
            mobile_number="+639170000301",
            phone_type="mobile",
            contact_status=1,
            is_verified=1,
        ),
    )
    buyer = person("demo_buyer", "Bulk_Buyer", "Ben", "Santos")
    buyer2 = person("demo_buyer2", "Bulk_Buyer", "Carla", "Reyes")
    mover_user = person("demo_mover", "Mover_Manager", "Juan", "Bautista")

    # Farm in the Angeles area, Pampanga; Buyers in San Fernando and Mabalacat.
    farm_address = place(
        "Sitio Malinis", "Sapangbato", "City of Angeles", "15.1450, 120.5887"
    )
    farm = Farm.objects.create(
        user=farmer, address=farm_address, farm_name="Dela Cruz Farm"
    )
    tomato = CropType.objects.get_or_create(
        crop_name="Tomato", defaults={"category": "vegetable"}
    )[0]
    mango = CropType.objects.get_or_create(
        crop_name="Carabao mango", defaults={"category": "fruit"}
    )[0]

    crop = Crop.objects.create(
        farm=farm, crop_type=tomato, available_stock_kg=Decimal("500")
    )
    calendar = CropCalendar.objects.create(crop=crop, pickup_address=farm_address)
    tomatoes = MarketplaceListing.objects.create(
        crop=crop,
        calendar=calendar,
        listing_title="Fresh tomatoes",
        listing_price_per_kg=Decimal("40.00"),
        is_active=1,
    )
    future = Crop.objects.create(farm=farm, crop_type=mango)
    future_calendar = CropCalendar.objects.create(
        crop=future,
        pickup_address=farm_address,
        expected_quantity_kg=Decimal("300"),
        harvesting_start=today + timedelta(days=14),
        harvesting_end=today + timedelta(days=24),
    )
    MarketplaceListing.objects.create(
        crop=future,
        calendar=future_calendar,
        listing_title="Carabao mangoes (next harvest)",
        listing_price_per_kg=Decimal("80.00"),
        is_active=1,
    )

    for user, name, address in (
        (
            buyer,
            "Santos Fresh Market",
            place(
                "Consunji Street",
                "Santo Rosario",
                "City of San Fernando",
                "15.0286, 120.6898",
            ),
        ),
        (
            buyer2,
            "Reyes Grocery",
            place("MacArthur Highway", "Dau", "Mabalacat City", "15.1790, 120.5940"),
        ),
    ):
        BulkBuyer.objects.create(user=user, business_name=name, address=address)

    mover = Mover.objects.create(
        user=mover_user,
        mover_name="Bautista Hauling",
        contact_phone="+639170000101",
        contact_email="hauling@example.com",
    )
    for plate, kg in (("NBC 1234", "1000"), ("NBC 5678", "1000"), ("TRK 2468", "300")):
        Vehicle.objects.create(
            user=mover_user,
            mover=mover,
            plate_number=plate,
            max_weight_capacity_kg=Decimal(kg),
            max_volume_capacity_m3=Decimal("12"),
            body_type=1,
        )
    drivers = ("Pedro Garcia", "Rico Mendoza", "Lito Ramos")
    for number, name in enumerate(drivers, start=2):
        Driver.objects.create(
            mover=mover,
            full_name=name,
            phone_number=f"+63917000010{number}",
            licence_number=f"N01-23-45678{number}",
        )

    PayoutAccount.objects.create(user=farmer, gcash_number="+639170000201")
    PayoutAccount.objects.create(user=mover_user, gcash_number="+639170000202")

    give_a_strike(buyer2, farmer, tomatoes, today)

    Staff = get_user_model()
    if not Staff.objects.filter(username=STAFF_USER).exists():
        Staff.objects.create_superuser(STAFF_USER, "staff@example.com", PASSWORD)
    print("Demo world ready. Password for every account:", PASSWORD)


def give_a_strike(buyer, farmer, listing, today):
    """The Buyer withdraws an Accepted Buyer Pickup on its Pickup Date: a
    late withdrawal, so one Strike (UI refresh ticket 20). The stock goes
    back to the Crop."""
    terms, _ = propose(
        buyer,
        listing.pk,
        Decimal("10.00"),
        Decimal("40.00"),
        str(uuid.uuid4()),
        delivery_choice=BUYER_PICKUP,
    )
    accept(farmer, terms.order_id, today)
    withdraw(buyer, terms.order_id)
