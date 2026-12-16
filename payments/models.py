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
    # Staff must look at this Payment by hand (ticket 47, ADR 0005): it
    # cleared on an Order that was already closed, or the Order was cancelled
    # with it cleared. Nothing is refunded automatically; Staff clear the flag
    # once they have sorted it out.
    needs_attention = models.BooleanField(default=False)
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
        NO_NUMBER = "no_number", "No Payout number"
        PENDING = "pending", "Ready to send"
        SENDING = "sending", "Sending"
        SENT = "sent", "Sent, awaiting confirmation"
        SUCCEEDED = "succeeded", "Paid out"
        FAILED = "failed", "Failed"
        # Old rows only: ticket 24 cancelled a Payout when its Order was
        # cancelled. Nothing sets it since tickets 46-47.
        CANCELLED = "cancelled", "Cancelled"

    payout_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        "api.Order", on_delete=models.PROTECT, related_name="payouts"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    recipient = models.ForeignKey(
        "api.User", on_delete=models.PROTECT, related_name="payouts"
    )
    # What is sent: the share earned, never reduced (ticket 47).
    amount = models.DecimalField(max_digits=14, decimal_places=2)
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
