from django.conf import settings
from django.db import models
from django.utils import timezone

MOVER_MANAGER_ROLE = "Mover_Manager"
# Registration still accepts the pre-rename role value from older clients.
LEGACY_MOVER_ROLE = "Logistics_Manager"
MOVER_ADDRESS_TYPE = "mover"


class Mover(models.Model):
    """A company that carries Orders (glossary: Mover), run by a Mover Manager."""

    mover_id = models.AutoField(primary_key=True)
    user = models.OneToOneField(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mover",
    )
    address = models.ForeignKey(
        "api.Address",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movers",
    )
    mover_name = models.CharField(max_length=255)
    contact_phone = models.CharField(max_length=255)
    contact_email = models.CharField(max_length=255)
    date_time_created = models.DateTimeField(null=True, blank=True)
    date_time_deleted = models.DateTimeField(null=True, blank=True)
    # The Open Delivery filters the Mover saved as their defaults (capstone
    # ticket 09), as checked by movers.open_delivery_filters; {} for none.
    open_delivery_filters = models.JSONField(default=dict, blank=True)

    class Meta:
        managed = True
        db_table = "MOVERS"
        verbose_name = "mover"
        verbose_name_plural = "movers"


class Vehicle(models.Model):
    vehicle_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vehicles",
    )
    mover = models.ForeignKey(
        "Mover",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vehicles",
    )
    truck_model = models.CharField(max_length=255, null=True, blank=True)
    plate_number = models.CharField(max_length=255, null=True, blank=True)
    max_weight_capacity_kg = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    max_volume_capacity_m3 = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    body_type = models.BigIntegerField(null=True, blank=True)
    is_refrigerated = models.SmallIntegerField(default=0)
    is_air_conditioned = models.SmallIntegerField(null=True, blank=True)
    fuel_consumption_liters_per_100km = models.SmallIntegerField(null=True, blank=True)
    total_distance_meters = models.BigIntegerField(null=True, blank=True)
    current_health_status = models.BigIntegerField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "VEHICLES"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(max_weight_capacity_kg__gt=0),
                name="vehicle_weight_capacity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(max_volume_capacity_m3__gt=0),
                name="vehicle_volume_capacity_positive",
            ),
        ]


class Driver(models.Model):
    """Someone who drives for a Mover (ticket 08). Drivers are records kept by
    the Mover Manager, not Accounts: they cannot sign in."""

    driver_id = models.AutoField(primary_key=True)
    mover = models.ForeignKey("Mover", on_delete=models.PROTECT, related_name="drivers")
    full_name = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=32)
    licence_number = models.CharField(max_length=64)
    licence_expiry = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "DRIVERS"
        constraints = [
            models.UniqueConstraint(
                fields=["mover", "licence_number"],
                condition=models.Q(deleted_at__isnull=True),
                name="uq_driver_licence_per_mover",
            ),
            models.CheckConstraint(
                condition=~models.Q(full_name=""), name="driver_name_present"
            ),
        ]


# A Trip's trip_status.
TRIP_PLANNED, TRIP_IN_TRANSIT, TRIP_COMPLETED = 1, 2, 3
TRIP_IN_PROGRESS = (TRIP_PLANNED, TRIP_IN_TRANSIT)


class TripQuerySet(models.QuerySet):
    def in_progress(self):
        """Planned or In transit, and not removed: the Carrier is busy."""
        return self.filter(trip_status__in=TRIP_IN_PROGRESS, deleted_at__isnull=True)


class DeliveryTrip(models.Model):
    """A Trip: one Carrier (a Driver with a Vehicle) carrying Deliveries.

    A Planned Trip left with nothing on it is removed: ``deleted_at`` is set
    and the row is kept (ticket 31). Removed Trips stay out of lists and no
    longer hold their Carrier.
    """

    objects = TripQuerySet.as_manager()

    trip_id = models.AutoField(primary_key=True)
    # The Mover Manager who planned the Trip. Before ticket 08 this column was
    # the Trip's "driver"; Trips from then have planned_by set and no Driver.
    planned_by = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="planned_trips",
    )
    driver = models.ForeignKey(
        "Driver",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="trips",
    )
    vehicle = models.ForeignKey(
        "Vehicle",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="delivery_trips",
    )
    weight_utilization_pct = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )
    volume_utilization_pct = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )
    eta = models.DateTimeField(null=True, blank=True)
    current_delivery_target = models.CharField(max_length=255, null=True, blank=True)
    trip_status = models.BigIntegerField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    # The Suggested Stop Order's road length and driving time (capstone
    # ticket 13), and when it was suggested; empty when the Trip has none.
    route_km = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    route_minutes = models.PositiveIntegerField(null=True, blank=True)
    route_suggested_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "DELIVERY_TRIPS"
        constraints = [
            # A Driver is on at most one Trip in progress (ticket 08); a
            # removed Trip doesn't count (ticket 31).
            models.UniqueConstraint(
                fields=["driver"],
                condition=models.Q(
                    trip_status__in=TRIP_IN_PROGRESS, deleted_at__isnull=True
                ),
                name="uq_driver_one_trip_in_progress",
            ),
        ]


class TripManifest(models.Model):
    manifest_id = models.AutoField(primary_key=True)
    trip = models.ForeignKey(
        "DeliveryTrip",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="manifests",
    )
    order = models.ForeignKey(
        "api.Order",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trip_manifests",
    )
    dropoff_sequence = models.SmallIntegerField(null=True, blank=True)
    # The Suggested Stop Order (capstone ticket 13): where this Order's pickup
    # comes among the Trip's pickups, and the minutes from the first pickup to
    # its pickup and to its drop-off along the suggested route. All empty
    # until a stop order is suggested, and cleared when the Trip changes.
    pickup_sequence = models.SmallIntegerField(null=True, blank=True)
    pickup_minutes = models.PositiveIntegerField(null=True, blank=True)
    dropoff_minutes = models.PositiveIntegerField(null=True, blank=True)
    # When the Delivery went on the Trip (soft deletes ticket 02); empty for
    # rows from before then.
    added_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "TRIP_MANIFESTS"


class TripManifestHistory(models.Model):
    """A Delivery that left its Trip before pickup (soft deletes ticket 02):
    ``trips.leave_trip`` copies the ``TripManifest`` row here, in the same
    transaction, before the live row goes. ``TRIP_MANIFESTS`` keeps meaning
    "on the Trip now"; nothing reads this yet."""

    class Why(models.TextChoices):
        GIVEN_BACK = "given_back", "The Mover gave the Delivery back"
        NO_SHOW = "no_show", "Staff recorded that the Mover did not show up"
        ORDER_ENDED = "order_ended", "Its Order ended (withdrawn, cancelled...)"

    history_id = models.AutoField(primary_key=True)
    manifest_id = models.IntegerField()
    trip = models.ForeignKey(
        "DeliveryTrip",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    order = models.ForeignKey(
        "api.Order",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    dropoff_sequence = models.SmallIntegerField(null=True, blank=True)
    pickup_sequence = models.SmallIntegerField(null=True, blank=True)
    pickup_minutes = models.PositiveIntegerField(null=True, blank=True)
    dropoff_minutes = models.PositiveIntegerField(null=True, blank=True)
    added_at = models.DateTimeField(null=True, blank=True)
    left_at = models.DateTimeField()
    why = models.CharField(max_length=20, choices=Why.choices, blank=True)

    class Meta:
        db_table = "TRIP_MANIFEST_HISTORY"


class DeliveryAssignment(models.Model):
    order = models.OneToOneField(
        "api.Order", on_delete=models.CASCADE, related_name="delivery_assignment"
    )
    mover = models.ForeignKey(
        "Mover", on_delete=models.PROTECT, related_name="assignments"
    )
    trip = models.ForeignKey(
        "DeliveryTrip",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assignments",
    )


class VehicleStatusHistory(models.Model):
    history_id = models.AutoField(primary_key=True)
    vehicle = models.ForeignKey(
        "Vehicle",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="status_history",
    )
    trip = models.ForeignKey(
        "DeliveryTrip",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="vehicle_status_history",
    )
    status_changed_to = models.BigIntegerField(null=True, blank=True)
    issue_type = models.CharField(max_length=255, null=True, blank=True)
    component_location = models.CharField(max_length=255, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    photo_url = models.CharField(max_length=500, null=True, blank=True)
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "VEHICLE_STATUS_HISTORY"


class MoverDocumentUpload(models.Model):
    """Records each pending R2 upload claimed by a Mover registration.

    The unique upload_key stops one upload token being used twice.
    """

    upload_key = models.CharField(max_length=255, unique=True)
    document = models.OneToOneField(
        "api.ElectronicDocument", on_delete=models.SET_NULL, null=True
    )


class DeliveryQuerySet(models.QuerySet):
    def active(self):
        """Not released: the Mover who chose it still carries it."""
        return self.filter(released_at__isnull=True)


class Delivery(models.Model):
    """An Open Delivery a Mover chose (ticket 20): an Accepted v3 Order
    (ticket 40) that neither the Buyer nor the Farmer carries. One active
    Delivery per Order; a released one (ticket 23) keeps its row for the
    record."""

    delivery_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        "api.Order", on_delete=models.PROTECT, related_name="deliveries"
    )
    mover = models.ForeignKey(
        "Mover", on_delete=models.PROTECT, related_name="deliveries"
    )
    chosen_by = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="chosen_deliveries",
    )
    chosen_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, blank=True)
    trip = models.ForeignKey(
        "DeliveryTrip",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deliveries",
    )
    # Shared by the Deliveries a Mover chose together as one Consolidation
    # Group (capstone ticket 10); empty for one chosen on its own.
    chosen_group = models.UUIDField(null=True, blank=True, db_index=True)

    objects = DeliveryQuerySet.as_manager()

    class Meta:
        db_table = "DELIVERIES"
        constraints = [
            models.UniqueConstraint(
                fields=["order"],
                condition=models.Q(released_at__isnull=True),
                name="uq_one_active_delivery_per_order",
            )
        ]


class StrikeQuerySet(models.QuerySet):
    def counting(self):
        """The Strikes that count against their Mover: not removed after a
        Strike Review (architecture ticket 07). Every count of a Mover's
        Strikes uses it (through ``businesses.strikes``)."""
        return self.filter(removed_at__isnull=True)


class Strike(models.Model):
    """A mark against a Mover (ticket 23): releasing a Delivery less than 24
    hours before its Pickup Date, or not showing up at the Farm. Staff use
    Strikes to judge which Movers to trust. Buyer Strikes are
    ``businesses.BuyerStrike``; ``businesses.strikes`` gives, counts, removes
    and reviews both (architecture ticket 07).
    """

    class Reason(models.TextChoices):
        LATE_RELEASE = "late_release", "Released within 24 hours of the Pickup Date"
        NO_SHOW = "no_show", "Did not show up at the Farm"

    strike_id = models.AutoField(primary_key=True)
    mover = models.ForeignKey(Mover, on_delete=models.PROTECT, related_name="strikes")
    order = models.ForeignKey(
        "api.Order",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="strikes",
    )
    reason = models.CharField(max_length=20, choices=Reason.choices)
    note = models.CharField(max_length=255, blank=True)
    # The Staff member who recorded a no-show; empty for automatic Strikes.
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_strikes",
    )
    # When it was given: the time of the release that gave it (architecture
    # ticket 03 passes the action's ``now``).
    created_at = models.DateTimeField(default=timezone.now)
    # Architecture ticket 07: Staff removed it after a Strike Review. A
    # removed Strike no longer counts against the Mover
    # (``Strike.objects.counting()``) but Staff still see it in the history.
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="removed_mover_strikes",
    )

    objects = StrikeQuerySet.as_manager()

    class Meta:
        db_table = "STRIKES"
        ordering = ("-created_at", "-strike_id")


class WeightThreshold(models.Model):
    """The kg at which a Consolidation Group going to a province is worth
    dispatching: a Ready Load (capstone ticket 11). Staff set one per
    destination province; the row with a blank province is the default for
    every other province."""

    threshold_id = models.AutoField(primary_key=True)
    # A Region III province name as on addresses; "" for the default.
    province = models.CharField(max_length=255, blank=True, unique=True)
    threshold_kg = models.DecimalField(max_digits=10, decimal_places=2)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="weight_thresholds",
    )

    class Meta:
        db_table = "WEIGHT_THRESHOLDS"
        ordering = ("province",)
        permissions = [
            (
                "manage_weight_thresholds",
                "Can set the weight thresholds of Ready Loads",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(threshold_kg__gt=0),
                name="weight_threshold_above_zero",
            )
        ]


class ReadyLoadNotice(models.Model):
    """A Ready Load announced to a Mover (capstone ticket 11): the group's
    Orders, so the same group is never announced to them twice."""

    notice_id = models.AutoField(primary_key=True)
    mover = models.ForeignKey(
        Mover, on_delete=models.CASCADE, related_name="ready_load_notices"
    )
    # The group's Order numbers, ascending, comma-separated.
    order_ids = models.CharField(max_length=1000)
    notified_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "READY_LOAD_NOTICES"
        constraints = [
            models.UniqueConstraint(
                fields=["mover", "order_ids"], name="uq_ready_load_notice"
            )
        ]
