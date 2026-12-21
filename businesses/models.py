from django.conf import settings
from django.db import models
from django.utils import timezone


class BulkBuyer(models.Model):
    business_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="businesses",
    )
    address = models.ForeignKey(
        "api.Address",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="businesses",
    )
    business_name = models.CharField(max_length=255, null=True, blank=True)
    business_type = models.BigIntegerField(null=True, blank=True)
    registration_number = models.CharField(max_length=255, null=True, blank=True)
    date_time_created = models.DateTimeField(null=True, blank=True)
    date_time_deleted = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "BULK_BUYERS"
        verbose_name = "bulk buyer"
        verbose_name_plural = "bulk buyers"


class OrderReservation(models.Model):
    class Status(models.TextChoices):
        RESERVED = "reserved", "Reserved"
        CANCELLED = "cancelled", "Cancelled"
        DELIVERED = "delivered", "Delivered"

    order = models.OneToOneField(
        "api.Order", on_delete=models.CASCADE, related_name="reservation"
    )
    crop = models.ForeignKey("farmers.Crop", on_delete=models.PROTECT)
    pickup_address = models.ForeignKey(
        "api.Address", on_delete=models.PROTECT, null=True, related_name="+"
    )
    destination_address = models.ForeignKey(
        "api.Address", on_delete=models.PROTECT, null=True, related_name="+"
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.RESERVED
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["reserved", "cancelled", "delivered"]),
                name="reservation_status_valid",
            ),
        ]


class OrderRequest(models.Model):
    buyer = models.ForeignKey("api.User", on_delete=models.CASCADE)
    key = models.UUIDField()
    fingerprint = models.CharField(max_length=64)
    order = models.OneToOneField("api.Order", on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["buyer", "key"], name="buyer_order_request_key"
            )
        ]


class BuyerDocumentUpload(models.Model):
    upload_key = models.CharField(max_length=255, unique=True)
    document = models.OneToOneField(
        "api.ElectronicDocument", on_delete=models.SET_NULL, null=True
    )


class OrderTerms(models.Model):
    """The v3 terms of an Order (see GLOSSARY.md: Order, Agreed Price,
    Order Status, Pickup Date).

    A Buyer proposes a quantity from a Listing at an Agreed Price. Nothing is
    held until the Farmer accepts and sets the Pickup Date; stock is then held
    until the Order is withdrawn, lapses or is cancelled. v1/v2 Orders have no
    OrderTerms and keep working through OrderReservation.
    """

    class Status(models.TextChoices):
        PROPOSED = "proposed", "Proposed"
        ACCEPTED = "accepted", "Accepted"
        PICKED_UP = "picked_up", "Picked Up"
        ARRIVED = "arrived", "Arrived"
        COMPLETED = "completed", "Completed"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"
        LAPSED = "lapsed", "Lapsed"
        CANCELLED = "cancelled", "Cancelled"
        # Closed by Staff when the Buyer never paid (ticket 43).
        UNPAID = "unpaid", "Unpaid"

    order = models.OneToOneField(
        "api.Order", on_delete=models.CASCADE, related_name="terms"
    )
    listing = models.ForeignKey(
        "farmers.MarketplaceListing",
        on_delete=models.PROTECT,
        related_name="order_terms",
    )
    crop = models.ForeignKey(
        "farmers.Crop", on_delete=models.PROTECT, related_name="order_terms"
    )
    farmer = models.ForeignKey(
        "api.User", on_delete=models.PROTECT, related_name="farmer_order_terms"
    )
    quantity_kg = models.DecimalField(max_digits=12, decimal_places=2)
    agreed_price_per_kg = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PROPOSED
    )
    pickup_date = models.DateField(null=True, blank=True)
    stock_held = models.BooleanField(default=False)
    # An Order on a Crop not yet harvested, taken against the expected harvest.
    is_preorder = models.BooleanField(default=False)
    # How much of an accepted Preorder was taken from the Crop's stock once the
    # harvest was entered (ticket 26); less than quantity_kg while it is short.
    preorder_taken_kg = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, db_default=0
    )
    # The Freshness of the harvest its stock was held from (capstone ticket
    # 01): the Crop's harvested_at and expires_at at that moment, so a later
    # harvest of the same Crop does not change it. Empty until stock is held.
    harvested_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    # The Farmer is open to a shared pickup with nearby Farms (capstone
    # ticket 12): Consolidation Groups with such an Order are listed first.
    open_to_shared_pickup = models.BooleanField(default=False, db_default=False)

    class Fulfilment(models.TextChoices):
        BUYER_PICKUP = "buyer_pickup", "Buyer Pickup"
        FARMER_DELIVERS = "farmer_delivers", "The Farmer delivers"
        MOVER = "mover", "A Mover delivers"

        # Each Fulfilment's rules (ticket 49): ask these, don't compare with
        # Buyer Pickup.
        @property
        def delivered(self):
            """Carried to the Buyer, by the Farmer or a Mover, so it has a
            Delivery Fee. A Buyer Pickup is collected at the Farm: no fee."""
            return self is not type(self).BUYER_PICKUP

        @property
        def paid_at(self):
            """The Order Status in which the Buyer is asked to pay (ADR 0005):
            Arrived when delivered, Picked Up (collected) for a Buyer Pickup."""
            status = OrderTerms.Status
            return status.ARRIVED if self.delivered else status.PICKED_UP

    # Who carries the Order, fixed when it is proposed (ticket 12).
    fulfilment = models.CharField(
        max_length=16, choices=Fulfilment.choices, default=Fulfilment.MOVER
    )
    # Road distance (km) and Delivery Fee, quoted at proposal and fixed when
    # the Farmer accepts (ticket 15). Both empty for a Buyer Pickup.
    distance_km = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    # The road travel time (whole minutes) quoted with the distance and fixed
    # with it, for the ETA (capstone ticket 02). Empty for a Buyer Pickup, for
    # Orders quoted before it, and when the router gave no time.
    travel_minutes = models.PositiveIntegerField(null=True, blank=True)
    delivery_fee = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, db_default=0
    )
    proposed_at = models.DateTimeField(default=timezone.now)
    accepted_at = models.DateTimeField(null=True, blank=True)
    decline_reason = models.CharField(max_length=255, blank=True, default="")
    # Delivery progress (ticket 21): set by whoever carries the Order.
    picked_up_at = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    arrival_photo_key = models.CharField(max_length=255, blank=True)
    # When the Buyer was asked to pay, once the produce reached them (ADR
    # 0005): a Buyer Pickup at Picked Up (ticket 39), any other at Arrived
    # (ticket 40).
    payment_requested_at = models.DateTimeField(null=True, blank=True)
    # The 24-hour payment window (ticket 43): when the Buyer was reminded
    # before it ran out, and when it ran out (Strike given, Staff alerted).
    payment_reminded_at = models.DateTimeField(null=True, blank=True)
    payment_overdue_at = models.DateTimeField(null=True, blank=True)
    # Completion (ticket 22): the Buyer's Payment completes the Order; instead
    # of paying they may report a problem while asked to pay (ticket 44).
    completed_at = models.DateTimeField(null=True, blank=True)

    class Problem(models.TextChoices):
        SHORT = "short", "Short"
        DAMAGED = "damaged", "Damaged"
        WRONG = "wrong", "Wrong produce"

    problem_kind = models.CharField(max_length=16, choices=Problem.choices, blank=True)
    problem_reported_at = models.DateTimeField(null=True, blank=True)
    problem_note = models.CharField(max_length=1000, blank=True)
    # Staff settle a reported problem (ticket 44): what the Buyer owes now,
    # and how much less the Farmer's Payout and the Delivery Fee Payout are.
    # The two shortfalls add up to the full amount less what the Buyer owes.
    problem_settled_at = models.DateTimeField(null=True, blank=True)
    settled_amount = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    farmer_shortfall = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, db_default=0
    )
    delivery_fee_shortfall = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, db_default=0
    )
    # Open Deliveries no Mover chose (ticket 23): when Staff were last alerted
    # that nobody chose it for 48 hours, and when the Buyer was offered a
    # cancelling or Buyer Pickup on the Pickup Date.
    unchosen_alerted_at = models.DateTimeField(null=True, blank=True)
    unchosen_offered_at = models.DateTimeField(null=True, blank=True)
    # When the Buyer took the offer and switched to Buyer Pickup: their 3
    # days to collect count from then, not from the Pickup Date.
    switched_to_pickup_at = models.DateTimeField(null=True, blank=True)
    # An Order closed as Unpaid keeps its Buyer from proposing new Orders
    # until Staff lift the block (decision of 2026-12-17).
    unpaid_block_lifted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ORDER_TERMS"
        permissions = [
            (
                "manage_orders",
                "Can review reported Order problems and complete or cancel v3 Orders",
            ),
            (
                "lift_unpaid_block",
                "Can let a Buyer whose Order was closed as Unpaid propose again",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity_kg__gt=0),
                name="order_terms_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(agreed_price_per_kg__gte=0),
                name="order_terms_price_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(preorder_taken_kg__gte=0)
                & models.Q(preorder_taken_kg__lte=models.F("quantity_kg")),
                name="order_terms_preorder_taken_within_quantity",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status__in=[
                        "proposed",
                        "accepted",
                        "picked_up",
                        "arrived",
                        "completed",
                        "declined",
                        "withdrawn",
                        "lapsed",
                        "cancelled",
                        "unpaid",
                    ]
                ),
                name="order_terms_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(accepted_at__isnull=True)
                | models.Q(pickup_date__isnull=False),
                name="order_terms_accepted_has_pickup_date",
            ),
            models.CheckConstraint(
                condition=models.Q(farmer_shortfall__gte=0)
                & models.Q(delivery_fee_shortfall__gte=0)
                & models.Q(delivery_fee_shortfall__lte=models.F("delivery_fee"))
                & (
                    models.Q(settled_amount__isnull=True)
                    | models.Q(settled_amount__gte=0)
                ),
                name="order_terms_problem_settled_within_amounts",
            ),
        ]
        indexes = [
            models.Index(fields=["farmer", "status"], name="order_terms_farmer_idx"),
            models.Index(fields=["status", "accepted_at"], name="order_terms_due_idx"),
        ]

    @property
    def fulfilment_rules(self):
        """The Order's Fulfilment as a choice, to ask its rules (``delivered``,
        ``paid_at``); a loaded ``fulfilment`` is a plain string."""
        return self.Fulfilment(self.fulfilment)


class OrderStatusChange(models.Model):
    """One entry in an Order's history, and who made it: a change of Order
    Status, or the switch to Buyer Pickup (architecture ticket 03), which
    keeps the Order Status it was made in. Only the Order lifecycle
    (``order_flow``) writes them."""

    class Role(models.TextChoices):
        BUYER = "buyer", "Buyer"
        FARMER = "farmer", "Farmer"
        MOVER = "mover", "Mover"
        STAFF = "staff", "Staff"
        SYSTEM = "system", "System"

    class Kind(models.TextChoices):
        STATUS = "status", "Order Status"
        SWITCHED_TO_BUYER_PICKUP = (
            "switched_to_buyer_pickup",
            "Switched to Buyer Pickup",
        )

    order = models.ForeignKey(
        "api.Order", on_delete=models.CASCADE, related_name="status_changes"
    )
    # What the entry records (API ``type``): an Order Status change, or the
    # switch to Buyer Pickup, whose ``status`` is the one it was made in.
    kind = models.CharField(max_length=32, choices=Kind.choices, default=Kind.STATUS)
    status = models.CharField(max_length=16, choices=OrderTerms.Status.choices)
    changed_by = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    changed_by_role = models.CharField(max_length=16, choices=Role.choices)
    note = models.CharField(max_length=255, blank=True, default="")
    changed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "ORDER_STATUS_CHANGES"
        ordering = ("changed_at", "id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__in=["status", "switched_to_buyer_pickup"]),
                name="order_status_change_kind_valid",
            ),
        ]


class RateCardBand(models.Model):
    """One weight band of the Rate Card (ADR 0004): an Order up to
    ``max_weight_kg`` costs ``base_fee + per_km_rate x road distance`` to carry.

    Staff edit the bands on the dashboard; Movers never set their own rates.
    """

    max_weight_kg = models.DecimalField(max_digits=10, decimal_places=2, unique=True)
    base_fee = models.DecimalField(max_digits=10, decimal_places=2)
    per_km_rate = models.DecimalField(max_digits=10, decimal_places=2)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "RATE_CARD_BANDS"
        ordering = ("max_weight_kg",)
        permissions = [("manage_rate_card", "Can edit the Delivery Fee Rate Card")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(max_weight_kg__gt=0),
                name="rate_band_weight_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(base_fee__gte=0, per_km_rate__gte=0),
                name="rate_band_fees_nonnegative",
            ),
        ]


class BuyerStrikeQuerySet(models.QuerySet):
    def counting(self):
        """The Strikes that count against their Buyer: not removed after a
        Strike Review (ticket 20). Every count of a Buyer's Strikes uses it."""
        return self.filter(removed_at__isnull=True)


class BuyerStrike(models.Model):
    """A Strike against a Buyer (ticket 42; see GLOSSARY.md: Strike). Staff
    use them to judge which Buyers to trust and when to suspend an Account.
    Mover Strikes are ``movers.Strike``.

    Each rule that gives one adds a Reason here and calls
    ``businesses.strikes.strike_buyer``. A Buyer gets at most one Strike per
    Order for each Reason, so a rule that runs twice records it once.
    """

    class Reason(models.TextChoices):
        LATE_WITHDRAWAL = (
            "late_withdrawal",
            "Withdrew within 24 hours of the Pickup Date",
        )
        LATE_PAYMENT = (
            "late_payment",
            "Did not pay within 24 hours of the Payment request",
        )
        # Ticket 46: Staff cancelled the Order and chose to give a Strike.
        STAFF_CANCELLATION = "staff_cancellation", "Cancelled by Staff with a Strike"
        # Ticket 45: a Buyer Pickup not collected 3 days after its Pickup Date.
        UNCOLLECTED_PICKUP = (
            "uncollected_pickup",
            "Did not collect a Buyer Pickup",
        )

    strike_id = models.AutoField(primary_key=True)
    buyer = models.ForeignKey(
        "api.User", on_delete=models.PROTECT, related_name="buyer_strikes"
    )
    order = models.ForeignKey(
        "api.Order", on_delete=models.PROTECT, related_name="buyer_strikes"
    )
    reason = models.CharField(max_length=32, choices=Reason.choices)
    note = models.CharField(max_length=255, blank=True, default="")
    # The Staff member who decided on it; empty for automatic Strikes.
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_buyer_strikes",
    )
    # When it was given: the time of the action that gave it (the Order
    # lifecycle passes its ``now``, architecture ticket 03).
    created_at = models.DateTimeField(default=timezone.now)
    # Ticket 20: Staff removed it after a Strike Review. A removed Strike no
    # longer counts against the Buyer (``BuyerStrike.objects.counting()``)
    # but Staff still see it in the history.
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="removed_buyer_strikes",
    )

    objects = BuyerStrikeQuerySet.as_manager()

    class Meta:
        db_table = "BUYER_STRIKES"
        ordering = ("-created_at", "-strike_id")
        permissions = [
            (
                "review_strikes",
                "Can remove or keep a Buyer's Strike after a Strike Review",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "reason"], name="uq_buyer_strike_per_order_reason"
            )
        ]


class StrikeReview(models.Model):
    """A Buyer's or Mover's request that Staff look again at one of their
    Strikes (ticket 20; see GLOSSARY.md: Strike Review). One per Strike; open
    until Staff decide to remove the Strike or keep it with a reply.

    It points at exactly one Strike: a Buyer's (``strike``, the column it
    always had) or, since architecture ticket 07, a Mover's
    (``mover_strike``). ``struck`` is whichever it is.
    """

    class Decision(models.TextChoices):
        REMOVED = "removed", "Removed"
        KEPT = "kept", "Kept"

    review_id = models.AutoField(primary_key=True)
    strike = models.OneToOneField(
        BuyerStrike,
        on_delete=models.PROTECT,
        related_name="review",
        null=True,
        blank=True,
    )
    mover_strike = models.OneToOneField(
        "logistics.Strike",
        on_delete=models.PROTECT,
        related_name="review",
        null=True,
        blank=True,
    )
    reason = models.CharField(max_length=500)
    asked_at = models.DateTimeField(auto_now_add=True)
    decision = models.CharField(
        max_length=16, choices=Decision.choices, blank=True, default=""
    )
    reply = models.CharField(max_length=500, blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="decided_strike_reviews",
    )

    class Meta:
        db_table = "STRIKE_REVIEWS"
        ordering = ("asked_at", "review_id")
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(strike__isnull=False, mover_strike__isnull=True)
                    | models.Q(strike__isnull=True, mover_strike__isnull=False)
                ),
                name="ck_strike_review_one_strike",
            )
        ]

    @property
    def struck(self):
        """The Strike under review: the Buyer's or the Mover's."""
        return self.strike if self.strike_id else self.mover_strike

    @property
    def party_label(self):
        """ "Buyer" or "Mover": whose Strike it is."""
        return "Mover" if self.mover_strike_id else "Buyer"


class RatingQuerySet(models.QuerySet):
    def revealed(self, now=None):
        """Ratings the person rated may see: both people answered each other,
        or the 7 days to rate ended (capstone ticket 37)."""
        return self.filter(
            models.Q(revealed_at__isnull=False)
            | models.Q(window_closes_at__lte=now or timezone.now())
        )

    def scored(self):
        """Ratings with stars: "No opinion" never counts in an average, nor
        do stars Staff removed after a Rating Review (capstone ticket 39)."""
        return self.filter(stars__isnull=False, stars_removed_at__isnull=True)


class Rating(models.Model):
    """One party's Rating of another party on a Completed Order (capstone
    ticket 37; see GLOSSARY.md: Rating). One row per rater and person rated
    per Order, made when the rater answers; ``businesses.ratings`` holds the
    rules. ``stars`` is empty for "No opinion".

    Hidden until both people have answered each other (``revealed_at``) or
    the 7 days end (``window_closes_at``, the start of the Manila day after
    the last day to rate); changeable until then, fixed after. A comment
    waits for Staff approval (``comment_state``, driven by ticket 39) before
    anyone but its writer sees it. ``about`` is a copy of what the Order was
    about, for the person rated and Staff only.

    Ticket 39 (``businesses.rating_moderation``): Staff approve or reject
    each comment (a rejected one keeps its ``comment_reject_reason``), and
    after a Rating Review may remove the stars (``stars_removed_at``; the
    stars are kept for Staff) or the comment (state ``removed``).
    """

    class Party(models.TextChoices):
        BUYER = "buyer", "Buyer"
        FARMER = "farmer", "Farmer"
        MOVER = "mover", "Mover"

    class CommentState(models.TextChoices):
        # No comment: ``comment`` is empty.
        NONE = "", "No comment"
        PENDING = "pending", "Waiting for Staff approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Not shown"
        # Ticket 39: Staff removed it after a Rating Review.
        REMOVED = "removed", "Removed after a Rating Review"

    class RejectReason(models.TextChoices):
        # Why Staff did not show a comment (ticket 39); its writer reads it.
        NONE = "", "None"
        ABUSIVE = "abusive", "Abusive or insulting"
        PERSONAL_DETAILS = "personal_details", "Gives personal details"
        NOT_ABOUT_ORDER = "not_about_order", "Not about this Order"
        OTHER = "other", "Other"

    rating_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        "api.Order", on_delete=models.PROTECT, related_name="ratings"
    )
    # A deleted Account's stars stay; its comments show as from "a former
    # user". The rater is emptied only if the user row itself goes.
    rater = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ratings_given",
    )
    rater_role = models.CharField(max_length=16, choices=Party.choices)
    rated = models.ForeignKey(
        "api.User", on_delete=models.PROTECT, related_name="ratings_received"
    )
    rated_role = models.CharField(max_length=16, choices=Party.choices)
    stars = models.PositiveSmallIntegerField(null=True, blank=True)
    comment = models.CharField(max_length=500, blank=True, default="")
    comment_state = models.CharField(
        max_length=16, choices=CommentState.choices, blank=True, default=""
    )
    comment_changed_at = models.DateTimeField(null=True, blank=True)
    # Ticket 39: Staff's decision on the comment as it now reads. Emptied
    # when the writer changes the comment, which waits again.
    comment_reject_reason = models.CharField(
        max_length=32, choices=RejectReason.choices, blank=True, default=""
    )
    comment_reject_note = models.CharField(max_length=300, blank=True, default="")
    comment_decided_at = models.DateTimeField(null=True, blank=True)
    comment_decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="decided_rating_comments",
    )
    # Ticket 39: Staff removed the stars after a Rating Review. They no
    # longer count in any average; Staff still see them.
    stars_removed_at = models.DateTimeField(null=True, blank=True)
    about = models.JSONField(default=dict, blank=True)
    given_at = models.DateTimeField(default=timezone.now)
    changed_at = models.DateTimeField(null=True, blank=True)
    window_closes_at = models.DateTimeField()
    revealed_at = models.DateTimeField(null=True, blank=True)

    objects = RatingQuerySet.as_manager()

    class Meta:
        db_table = "RATINGS"
        ordering = ("-given_at", "-rating_id")
        permissions = [
            (
                "moderate_ratings",
                "Can approve or reject Rating comments and decide Rating Reviews",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "rater_role", "rated_role"],
                name="uq_rating_per_order_rater_rated",
            ),
            models.CheckConstraint(
                condition=models.Q(stars__isnull=True)
                | models.Q(stars__gte=1, stars__lte=5),
                name="rating_stars_one_to_five",
            ),
            models.CheckConstraint(
                condition=~models.Q(rater_role=models.F("rated_role")),
                name="rating_not_of_own_party",
            ),
            models.CheckConstraint(
                condition=models.Q(rater_role__in=["buyer", "farmer", "mover"])
                & models.Q(rated_role__in=["buyer", "farmer", "mover"]),
                name="rating_roles_valid",
            ),
            # "No opinion" carries no comment; a comment always has a state.
            models.CheckConstraint(
                condition=(
                    models.Q(comment="", comment_state="")
                    | (
                        models.Q(stars__isnull=False)
                        & ~models.Q(comment="")
                        & models.Q(
                            comment_state__in=[
                                "pending",
                                "approved",
                                "rejected",
                                "removed",
                            ]
                        )
                    )
                ),
                name="rating_comment_has_stars_and_state",
            ),
            # Ticket 39: a reason only on a rejected comment, and always there.
            models.CheckConstraint(
                condition=(
                    models.Q(comment_state="rejected")
                    & ~models.Q(comment_reject_reason="")
                )
                | (
                    ~models.Q(comment_state="rejected")
                    & models.Q(comment_reject_reason="", comment_reject_note="")
                ),
                name="rating_reject_reason_iff_rejected",
            ),
        ]
        indexes = [
            models.Index(fields=["rated", "revealed_at"], name="rating_rated_idx"),
        ]


class RatingReview(models.Model):
    """A rated person's request that Staff look again at one Rating they
    believe is unfair (capstone ticket 39; see GLOSSARY.md: Rating Review).
    One per Rating; open until Staff remove its stars, its comment or both,
    or keep it with a note. ``businesses.rating_moderation`` holds the
    rules."""

    class Decision(models.TextChoices):
        REMOVED_STARS = "removed_stars", "Stars removed"
        REMOVED_COMMENT = "removed_comment", "Comment removed"
        REMOVED_BOTH = "removed_both", "Stars and comment removed"
        KEPT = "kept", "Kept"

    review_id = models.AutoField(primary_key=True)
    rating = models.OneToOneField(
        Rating, on_delete=models.PROTECT, related_name="review"
    )
    reason = models.CharField(max_length=500)
    asked_at = models.DateTimeField(default=timezone.now)
    decision = models.CharField(
        max_length=16, choices=Decision.choices, blank=True, default=""
    )
    note = models.CharField(max_length=500, blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="decided_rating_reviews",
    )

    class Meta:
        db_table = "RATING_REVIEWS"
        ordering = ("asked_at", "review_id")
