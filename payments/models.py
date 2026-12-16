from django.conf import settings
from django.db import models


class Payment(models.Model):
    """One Buyer Payment for a v3 Order: produce at the Agreed Price plus the
    Delivery Fee (ticket 17)."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    payment_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        "api.Order", on_delete=models.PROTECT, related_name="payments"
    )
    payer = models.ForeignKey(
        "api.User", on_delete=models.PROTECT, related_name="payments"
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="PHP")
    method = models.CharField(max_length=20, default="gcash")
    gateway = models.CharField(max_length=20)
    # Our id for the charge, sent to the gateway as its reference.
    reference_id = models.CharField(max_length=64, unique=True)
    # The gateway's id for the charge.
    gateway_reference = models.CharField(
        max_length=100, unique=True, null=True, blank=True
    )
    checkout_url = models.URLField(max_length=1000, blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    failure_reason = models.CharField(max_length=255, blank=True)
    # Money arrived for an Order that could no longer be paid (it lapsed or
    # was withdrawn first). Staff refund it (ticket 24).
    needs_refund = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "PAYMENTS"
        constraints = [
            # At most one live Payment per Order.
            models.UniqueConstraint(
                fields=["order"],
                condition=models.Q(status__in=("pending", "succeeded")),
                name="uq_one_live_payment_per_order",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="payment_amount_positive"
            ),
        ]


class GatewayEvent(models.Model):
    """Each gateway confirmation we accepted, so a repeat is ignored."""

    gateway = models.CharField(max_length=20)
    event_id = models.CharField(max_length=200)
    event_type = models.CharField(max_length=100, blank=True)
    payload = models.JSONField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "PAYMENT_GATEWAY_EVENTS"
        constraints = [
            models.UniqueConstraint(
                fields=["gateway", "event_id"], name="uq_gateway_event"
            )
        ]


class Payout(models.Model):
    """Money Farm to Home sends out of a Payment (ticket 19): the Farmer's
    produce money now, the Delivery Fee to whoever carried the Order later."""

    class Kind(models.TextChoices):
        FARMER = "farmer", "Farmer Payout"
        DELIVERY_FEE = "delivery_fee", "Delivery Fee Payout"

    class Status(models.TextChoices):
        WAITING = "waiting", "Waiting for the harvest"  # Preorder, not yet ready
        NO_NUMBER = "no_number", "No Payout number"
        PENDING = "pending", "Ready to send"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent, awaiting confirmation"
        SUCCEEDED = "succeeded", "Paid out"
        FAILED = "failed", "Failed"
        # The Order was cancelled before this Payout went out (ticket 24).
        CANCELLED = "cancelled", "Cancelled"

    payout_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        "api.Order", on_delete=models.PROTECT, related_name="payouts"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    recipient = models.ForeignKey(
        "api.User", on_delete=models.PROTECT, related_name="payouts"
    )
    # What is sent: the share earned, less any amount owed (ticket 24).
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    # The amount owed that was taken out of this Payout.
    deducted = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="PHP")
    status = models.CharField(max_length=10, choices=Status.choices)
    # The number used for the latest attempt (Payout numbers can change).
    gcash_number = models.CharField(max_length=16, blank=True)
    # Our id for the latest attempt; also its idempotency key at the gateway.
    reference_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    gateway_reference = models.CharField(max_length=100, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    failure_reason = models.CharField(max_length=255, blank=True)
    missing_number_notified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    sending_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "PAYOUTS"
        constraints = [
            models.UniqueConstraint(
                fields=["order", "kind"], name="uq_one_payout_per_order_and_kind"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="payout_amount_not_negative"
            ),
        ]
        permissions = [("manage_payouts", "Can see and retry Payouts")]


class Refund(models.Model):
    """Money sent back to a Buyer through the payment layer (tickets 23-24).

    Life: pending -> sending -> sent -> succeeded, or failed (Staff retry).
    Like Payouts, each attempt has its own reference, also its idempotency
    key at the gateway, and the gateway is called only after commit.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Ready to send"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent, awaiting confirmation"
        SUCCEEDED = "succeeded", "Refunded"
        FAILED = "failed", "Failed"

    refund_id = models.AutoField(primary_key=True)
    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, related_name="refunds"
    )
    order = models.ForeignKey(
        "api.Order", on_delete=models.PROTECT, related_name="refunds"
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.CharField(max_length=255)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    reference_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    gateway_reference = models.CharField(max_length=100, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    failure_reason = models.CharField(max_length=255, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="requested_refunds",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    sending_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "REFUNDS"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="refund_amount_positive"
            ),
        ]


class OwedAmount(models.Model):
    """Money a Farmer must give back, for an Order cancelled after their
    Payout went out (ticket 24). It is taken out of their next Payouts until
    settled."""

    owed_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "api.User", on_delete=models.PROTECT, related_name="owed_amounts"
    )
    order = models.ForeignKey(
        "api.Order", on_delete=models.PROTECT, related_name="owed_amounts"
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    settled = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "OWED_AMOUNTS"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="owed_amount_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(settled__gte=0, settled__lte=models.F("amount")),
                name="owed_settled_within_amount",
            ),
        ]

    @property
    def remaining(self):
        return self.amount - self.settled
