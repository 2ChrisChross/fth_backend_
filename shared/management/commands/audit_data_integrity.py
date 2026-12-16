"""Count rows that break the data rules, and optionally validate the checks.

Only counts and IDs are printed, never personal data. Safe to run on
production: it reads, and --validate only runs ALTER TABLE ... VALIDATE
CONSTRAINT for checks that have zero violations.

Usage:
    python manage.py audit_data_integrity            # report
    python manage.py audit_data_integrity --validate # also mark clean checks VALID
"""

from django.core.management.base import BaseCommand
from django.db import connection
from django.db.models import Count
from django.db.models.functions import Lower

from businesses.models import OrderReservation
from farmers.models import Crop, MarketplaceListing
from movers.models import Vehicle
from shared.models import EnumeratedValue, Order, OrderItem, PhoneNumber, User
from shared.phones import normalize_phone

# (constraint name, table, rows that break it)
CHECKS = [
    (
        "crop_stock_nonnegative",
        "CROPS",
        lambda: Crop.objects.filter(available_stock_kg__lt=0),
    ),
    (
        "crop_price_nonnegative",
        "CROPS",
        lambda: Crop.objects.filter(price_per_kg__lt=0),
    ),
    (
        "listing_price_nonnegative",
        "MARKETPLACE_LISTINGS",
        lambda: MarketplaceListing.objects.filter(listing_price_per_kg__lt=0),
    ),
    (
        "listing_is_active_flag",
        "MARKETPLACE_LISTINGS",
        lambda: MarketplaceListing.objects.exclude(is_active__in=[0, 1]).exclude(
            is_active=None
        ),
    ),
    (
        "user_is_verified_state",
        "USERS",
        lambda: User.objects.exclude(is_verified__in=[0, 1, 2]).exclude(
            is_verified=None
        ),
    ),
    (
        "order_total_nonnegative",
        "ORDERS",
        lambda: Order.objects.filter(total_payment__lt=0),
    ),
    (
        "order_item_quantity_positive",
        "ORDER_ITEMS",
        lambda: OrderItem.objects.filter(quantity_ordered_kg__lte=0),
    ),
    (
        "order_item_price_nonnegative",
        "ORDER_ITEMS",
        lambda: OrderItem.objects.filter(price_at_purchase__lt=0),
    ),
    (
        "reservation_status_valid",
        "businesses_orderreservation",
        lambda: OrderReservation.objects.exclude(
            status__in=["reserved", "cancelled", "delivered"]
        ),
    ),
    (
        "vehicle_weight_capacity_positive",
        "VEHICLES",
        lambda: Vehicle.objects.filter(max_weight_capacity_kg__lte=0),
    ),
    (
        "vehicle_volume_capacity_positive",
        "VEHICLES",
        lambda: Vehicle.objects.filter(max_volume_capacity_m3__lte=0),
    ),
]


def constraint_is_validated(name):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT convalidated FROM pg_constraint WHERE conname = %s", [name]
        )
        row = cursor.fetchone()
    return None if row is None else row[0]


def shared_phone_numbers():
    """Account ids that share one number, as sorted lists; numbers never printed.

    Every Account must have a phone number no other Account uses. Registration
    enforces it for new Accounts; this finds older ones that break it.
    """
    owners = {}
    rows = (
        PhoneNumber.objects.filter(user__isnull=False, user__deleted_at__isnull=True)
        .exclude(mobile_number=None)
        .values_list("mobile_number", "user_id")
        .iterator()
    )
    for number, user_id in rows:
        owners.setdefault(normalize_phone(number), set()).add(user_id)
    return sorted(sorted(ids) for ids in owners.values() if len(ids) > 1)


class Command(BaseCommand):
    help = "Report rows that break data rules; --validate marks clean checks VALID."

    def add_arguments(self, parser):
        parser.add_argument(
            "--validate",
            action="store_true",
            help="Run VALIDATE CONSTRAINT for every check with zero violations.",
        )

    def handle(self, *args, **options):
        problems = 0
        self.stdout.write("Database checks:")
        for name, table, rows in CHECKS:
            queryset = rows()
            count = queryset.count()
            state = constraint_is_validated(name)
            label = {None: "missing", True: "valid", False: "not yet validated"}[state]
            line = f"  {name}: {count} violating rows ({label})"
            if count:
                problems += count
                ids = list(queryset.values_list("pk", flat=True)[:20])
                line += f"; first ids: {ids}"
            elif options["validate"] and state is False:
                with connection.cursor() as cursor:
                    cursor.execute(
                        f'ALTER TABLE "{table}" VALIDATE CONSTRAINT "{name}"'
                    )
                line += " -> validated"
            self.stdout.write(line)

        self.stdout.write("Report only (no database rule yet):")
        duplicates = (
            EnumeratedValue.objects.annotate(t=Lower("type"), v=Lower("value"))
            .values("t", "v")
            .annotate(n=Count("enum_id"))
            .filter(n__gt=1)
            .count()
        )
        self.stdout.write(
            f"  enum values duplicated ignoring case (type, value): {duplicates}"
        )
        non_canonical = sum(
            1
            for number in PhoneNumber.objects.exclude(mobile_number=None)
            .values_list("mobile_number", flat=True)
            .iterator()
            if normalize_phone(number) != number
        )
        self.stdout.write(
            f"  phone numbers not in canonical form: {non_canonical} "
            "(fix with: manage.py normalize_phone_numbers --apply)"
        )
        problems += duplicates
        shared = shared_phone_numbers()
        line = f"  phone numbers shared by more than one active account: {len(shared)}"
        if shared:
            line += f"; first account ids per number: {shared[:20]}"
        self.stdout.write(line)
        problems += len(shared)

        if problems:
            self.stdout.write(self.style.WARNING("Problems found; see above."))
        else:
            self.stdout.write(self.style.SUCCESS("No rule violations."))
