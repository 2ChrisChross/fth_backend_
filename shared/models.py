from django.conf import settings
from django.db import models
from django.utils import timezone


class Province(models.Model):
    code = models.CharField(max_length=10, primary_key=True)
    name = models.CharField(max_length=255)

    class Meta:
        db_table = "PROVINCES"


class Municipality(models.Model):
    code = models.CharField(max_length=10, primary_key=True)
    name = models.CharField(max_length=255)
    province = models.ForeignKey(
        Province, on_delete=models.PROTECT, related_name="municipalities"
    )
    independent = models.BooleanField(default=False)

    class Meta:
        db_table = "MUNICIPALITIES"


class Barangay(models.Model):
    code = models.CharField(max_length=10, primary_key=True)
    name = models.CharField(max_length=255)
    municipality = models.ForeignKey(
        Municipality, on_delete=models.PROTECT, related_name="barangays"
    )

    class Meta:
        db_table = "BARANGAYS"


class Address(models.Model):
    address_id = models.AutoField(primary_key=True)
    street_address = models.CharField(max_length=255, null=True, blank=True)
    barangay = models.CharField(max_length=255, null=True, blank=True)
    municipality_city = models.CharField(max_length=255, null=True, blank=True)
    province = models.CharField(max_length=255, null=True, blank=True)
    postal_code = models.CharField(max_length=20, null=True, blank=True)
    country = models.CharField(max_length=255, default="Philippines", blank=True)
    gps_coordinates = models.CharField(max_length=255, null=True, blank=True)
    address_type = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        managed = True
        db_table = "ADDRESSES"


class EnumeratedValue(models.Model):
    enum_id = models.AutoField(primary_key=True)
    enumerated_value_id = models.BigIntegerField(null=True, blank=True)
    type = models.CharField(max_length=100)
    value = models.CharField(max_length=100)
    ordering = models.IntegerField(default=0)

    class Meta:
        managed = True
        db_table = "ENUMERATED_VALUES"
        constraints = [
            models.UniqueConstraint(
                fields=["type", "value"], name="uq_enumerated_value"
            )
        ]


class User(models.Model):
    user_id = models.AutoField(primary_key=True)
    username = models.CharField(max_length=150, null=True, blank=True, unique=True)
    password_hash = models.CharField(max_length=255, null=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    personal_address = models.ForeignKey(
        "Address",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="users",
    )
    preferred_language = models.BigIntegerField(null=True, blank=True)
    role = models.BigIntegerField(null=True, blank=True)
    onboarding_status = models.BigIntegerField(null=True, blank=True)
    is_verified = models.SmallIntegerField(null=True, blank=True)
    verification_rejected_at = models.DateTimeField(null=True, blank=True)
    preferred_area_unit = models.CharField(max_length=20, null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    first_name = models.CharField(max_length=255, null=True, blank=True)
    middle_name = models.CharField(max_length=255, null=True, blank=True)
    last_name = models.CharField(max_length=255, null=True, blank=True)
    average_rating = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )
    preferred_payment_method = models.BigIntegerField(null=True, blank=True)
    total_earnings = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    verification_code = models.CharField(max_length=128, null=True, blank=True)
    verification_code_purpose = models.CharField(max_length=20, null=True, blank=True)
    verification_code_expires_at = models.DateTimeField(null=True, blank=True)
    # The current Verification Code, encrypted (shared/code_vault.py, capstone
    # ticket 45, ADR 0011), so Staff who issue codes can see it again while it
    # works. Empty when no CODE_ENCRYPTION_KEY is set, and wiped with the code.
    verification_code_copy = models.TextField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "USERS"
        constraints = [
            # 0 unverified, 1 verified, 2 rejected.
            models.CheckConstraint(
                condition=models.Q(is_verified__in=[0, 1, 2]),
                name="user_is_verified_state",
            ),
        ]

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    def save(self, *args, **kwargs):
        # The copy of a code never outlives the code: every place that clears
        # the code (redeemed, verified by hand, replaced by a new request)
        # wipes the copy with it (ticket 45).
        if not self.verification_code:
            self.verification_code_copy = None
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "verification_code" in update_fields:
                kwargs["update_fields"] = {*update_fields, "verification_code_copy"}
        super().save(*args, **kwargs)


class AccountCodeRequest(models.Model):
    class Kind(models.TextChoices):
        BUSINESSES = "businesses", "Bulk buyer"
        MOVERS = "movers", "Movers"

    class Status(models.TextChoices):
        PENDING_REVIEW = "pending_review", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CODE_ISSUED = "code_issued", "Code issued"
        MAILED = "mailed", "Mailed"
        COMPLETED = "completed", "Completed"
        EXPIRED = "expired", "Expired"

    request_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="account_code_requests"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING_REVIEW
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_account_code_requests",
    )
    review_reason = models.TextField(blank=True)
    code_issued_at = models.DateTimeField(null=True, blank=True)
    code_expires_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_account_codes",
    )
    mailed_at = models.DateTimeField(null=True, blank=True)
    mailed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mailed_account_codes",
    )

    class Meta:
        db_table = "ACCOUNT_CODE_REQUESTS"
        ordering = ["requested_at", "request_id"]


class FarmerMessage(models.Model):
    class SenderKind(models.TextChoices):
        BUYER = "businesses", "Bulk buyer"
        MOVERS = "movers", "Movers"

    recipient = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="farmer_messages"
    )
    sender = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="sent_farmer_messages"
    )
    sender_kind = models.CharField(max_length=20, choices=SenderKind.choices)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "FARMER_MESSAGES"
        ordering = ["-created_at", "-id"]


class Conversation(models.Model):
    first = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    second = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    first_read_id = models.BigIntegerField(default=0)
    second_read_id = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "CONVERSATIONS"
        constraints = [
            models.UniqueConstraint(
                fields=["first", "second"], name="conversation_pair"
            ),
            models.CheckConstraint(
                condition=models.Q(first_id__lt=models.F("second_id")),
                name="conversation_ordered_pair",
            ),
        ]


class ConversationMessage(models.Model):
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    sender = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    body = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # When the sender unsent it (capstone ticket 36). The text and images are
    # kept for Staff and reports; both people see "Message unsent".
    unsent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "CONVERSATION_MESSAGES"
        ordering = ["id"]
        # One thread in id order: the 5-second ?after= poll and the unread
        # counts (performance ticket 06). Built CONCURRENTLY (api.0033).
        indexes = [
            models.Index(
                fields=["conversation", "id"],
                name="conversation_thread_idx",
            )
        ]


class MockBuyer(models.Model):
    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="mock_buyers"
    )
    buyer = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="mock_buyer"
    )
    deleting = models.BooleanField(default=False)


class MockBuyerReply(models.Model):
    source = models.OneToOneField(
        ConversationMessage, on_delete=models.CASCADE, related_name="mock_reply"
    )
    reply = models.OneToOneField(
        ConversationMessage, on_delete=models.CASCADE, related_name="+"
    )


class MessageImage(models.Model):
    message = models.ForeignKey(
        ConversationMessage, on_delete=models.CASCADE, related_name="images"
    )
    storage_key = models.CharField(max_length=255, unique=True)
    upload_key = models.CharField(max_length=255, unique=True)
    content_type = models.CharField(max_length=100)
    file_size = models.IntegerField()

    class Meta:
        db_table = "MESSAGE_IMAGES"


class MessageBlock(models.Model):
    blocker = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    blocked = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "MESSAGE_BLOCKS"
        constraints = [
            models.UniqueConstraint(
                fields=["blocker", "blocked"], name="message_block_pair"
            ),
            models.CheckConstraint(
                condition=~models.Q(blocker=models.F("blocked")),
                name="message_block_not_self",
            ),
        ]


class MessageBlockHistory(models.Model):
    """A block that has ended (soft deletes ticket 02): unblocking copies the
    ``MessageBlock`` here, in the same transaction, before the live row
    goes. ``MESSAGE_BLOCKS`` keeps meaning "blocked now"; nothing reads this
    yet."""

    blocker = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    blocked = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    blocked_at = models.DateTimeField()
    unblocked_at = models.DateTimeField()

    class Meta:
        db_table = "MESSAGE_BLOCK_HISTORY"


class MessageReport(models.Model):
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="reports"
    )
    reporter = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "MESSAGE_REPORTS"
        ordering = ["-created_at", "-id"]


class PhoneNumber(models.Model):
    phone_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="phone_numbers",
    )
    # New rows are stored as +639XXXXXXXXX (shared/phones.py).
    mobile_number = models.CharField(
        max_length=255, null=True, blank=True, db_index=True
    )
    phone_type = models.CharField(max_length=255, null=True, blank=True)
    contact_status = models.BigIntegerField(null=True, blank=True)
    is_verified = models.BigIntegerField(null=True, blank=True)
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)
    last_tested_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "PHONE_NUMBERS"


class EmailAddress(models.Model):
    email_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="email_addresses",
    )
    email_address = models.CharField(max_length=255, null=True, blank=True)
    email_type = models.BigIntegerField(null=True, blank=True)
    is_verified = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "EMAIL_ADDRESSES"


class ElectronicDocument(models.Model):
    doc_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="electronic_documents",
    )
    vehicle = models.ForeignKey(
        "logistics.Vehicle",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documents",
    )
    doc_title = models.CharField(max_length=255, null=True, blank=True)
    doc_type = models.BigIntegerField(null=True, blank=True)
    file_url = models.CharField(max_length=500, null=True, blank=True)
    storage_key = models.CharField(max_length=500, null=True, blank=True)
    content_type = models.CharField(max_length=100, null=True, blank=True)
    file_size = models.BigIntegerField(null=True, blank=True)
    file_extension = models.CharField(max_length=50, null=True, blank=True)
    verification_status = models.BigIntegerField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    expiration_date = models.DateField(null=True, blank=True)
    date_time_deleted = models.DateTimeField(null=True, blank=True)
    date_time_uploaded = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "ELECTRONIC_DOCUMENTS"


class AuditLog(models.Model):
    log_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    staff_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_audit_logs",
    )
    action_type = models.CharField(max_length=255, null=True, blank=True)
    target_table = models.CharField(max_length=255, null=True, blank=True)
    target_id = models.IntegerField(null=True, blank=True)
    old_values = models.TextField(null=True, blank=True)
    new_values = models.TextField(null=True, blank=True)
    ip_address = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "AUDIT_LOGS"


class Order(models.Model):
    order_id = models.AutoField(primary_key=True)
    buyer = models.ForeignKey(
        "User", on_delete=models.SET_NULL, null=True, blank=True, related_name="orders"
    )
    order_type = models.BigIntegerField(null=True, blank=True)
    total_payment = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    delivery_date = models.DateField(null=True, blank=True)
    order_status = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "ORDERS"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(total_payment__gte=0),
                name="order_total_nonnegative",
            ),
        ]


class OrderItem(models.Model):
    order_item_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        "Order", on_delete=models.SET_NULL, null=True, blank=True, related_name="items"
    )
    calendar = models.ForeignKey(
        "farmers.CropCalendar",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items",
    )
    quantity_ordered_kg = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    price_at_purchase = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )

    class Meta:
        managed = True
        db_table = "ORDER_ITEMS"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity_ordered_kg__gt=0),
                name="order_item_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(price_at_purchase__gte=0),
                name="order_item_price_nonnegative",
            ),
        ]


class OrderStatusHistory(models.Model):
    history_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        "Order",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="status_history",
    )
    status_changed_to = models.BigIntegerField(null=True, blank=True)
    updated_by_role = models.CharField(max_length=255, null=True, blank=True)
    changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "ORDER_STATUS_HISTORY"


class Notification(models.Model):
    """In-app notification for any role. Created by shared.notifications.notify
    in the same transaction as the event; email and other channels are sent
    after commit."""

    notification_id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        "User", on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=50)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, default="")
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "NOTIFICATIONS"
        ordering = ["-created_at", "-notification_id"]
        indexes = [
            models.Index(
                fields=["user", "read_at", "-created_at"],
                name="notification_inbox_idx",
            ),
            # A page of the inbox, newest first, without sorting it
            # (performance ticket 06). Built CONCURRENTLY (api.0033).
            models.Index(
                fields=["user", "-created_at", "-notification_id"],
                name="notification_newest_idx",
            ),
        ]


class PayoutAccount(models.Model):
    """The one GCash number an Account's Payouts go to (ticket 18).

    Farmers and Mover Managers have one; Buyers never do.
    """

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="payout_account",
    )
    gcash_number = models.CharField(max_length=16)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "PAYOUT_ACCOUNTS"


class PayoutNumberChange(models.Model):
    """A request to change a Payout number; Staff approve it before Payouts
    move to the new number."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    change_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="payout_number_changes"
    )
    old_number = models.CharField(max_length=16)
    new_number = models.CharField(max_length=16)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_payout_number_changes",
    )
    review_reason = models.TextField(blank=True)

    class Meta:
        db_table = "PAYOUT_NUMBER_CHANGES"
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status="pending"),
                name="uq_one_pending_payout_number_change",
            )
        ]
        permissions = [
            ("review_payout_number_changes", "Can review Payout number changes"),
        ]


class SmsMessage(models.Model):
    """One text sent or received through the SMS port (shared/sms.py, ADR
    0007). Secret values, such as confirmation codes, are masked in ``text``."""

    class Direction(models.TextChoices):
        OUT = "out", "Sent"
        IN = "in", "Received"

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        RECEIVED = "received", "Received"

    sms_id = models.BigAutoField(primary_key=True)
    direction = models.CharField(max_length=3, choices=Direction.choices)
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sms_messages",
    )
    phone = models.CharField(max_length=32)
    # The catalogue message id of a text sent (shared/sms_catalogue.py).
    message_id = models.CharField(max_length=50, blank=True, default="")
    text = models.TextField()
    provider = models.CharField(max_length=30)
    provider_message_id = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=10, choices=Status.choices)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "SMS_MESSAGES"
        ordering = ["-created_at", "-sms_id"]
        indexes = [
            models.Index(
                fields=["phone", "direction", "-created_at"],
                name="sms_phone_idx",
            )
        ]
        constraints = [
            # Inbound texts are handled once per provider message id
            # (capstone ticket 16).
            models.UniqueConstraint(
                fields=["provider", "provider_message_id"],
                condition=models.Q(direction="in") & ~models.Q(provider_message_id=""),
                name="uq_inbound_sms_provider_message",
            )
        ]
        permissions = [
            # The Staff SMS tester (capstone ticket 29), in no group.
            ("test_sms", "Can text as any phone and read texted codes (fake SMS)"),
        ]


class FakeSmsText(models.Model):
    """The full text of one Text the fake provider "sent" (capstone ticket
    29), Confirmation Codes included, so the Staff SMS tester can show it
    from any worker or cron process. Only the fake provider writes here and
    only the tester (and the DEBUG-only Fake SMS page) reads it; the SMS log
    (``SMS_MESSAGES``) still never keeps a code. Rows older than
    ``shared.fake_sms.KEEP_FOR`` are deleted as new ones come."""

    provider_message_id = models.CharField(max_length=100, unique=True)
    phone = models.CharField(max_length=32)
    text = models.TextField()
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "FAKE_SMS_TEXTS"


class SmsSetting(models.Model):
    """An Account's SMS setting (capstone ticket 15): whether it is texted,
    in which SMS language, and which notification kinds. Without a row SMS is
    off, in English, with the default kinds (shared/sms_notifications.py)."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, primary_key=True, related_name="sms_setting"
    )
    enabled = models.BooleanField(default=False)
    # A language of the SMS message catalogue (shared/sms_catalogue.py).
    language = models.CharField(max_length=10, default="en")
    # Notification kinds texted; null means the defaults for the Account's role.
    kinds = models.JSONField(null=True, blank=True)
    # An SMS-only Account (capstone ticket 19): a Farmer Staff registered for
    # a keypad phone, with no app password shown. SMS is on for these.
    sms_only = models.BooleanField(default=False)
    # The Manila day the Account was last texted about Ratings Due (capstone
    # ticket 41): at most one such Text a day (shared/sms_notifications.py).
    rating_texted_on = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "SMS_SETTINGS"


class PushDevice(models.Model):
    """A phone of an Account that gets push notifications (capstone ticket 35,
    ADR 0010): one row per FCM registration token. A token belongs to the
    last Account that registered it, and is removed when the Account signs
    out on that phone or FCM says it is no longer valid (shared/push.py)."""

    class Platform(models.TextChoices):
        ANDROID = "android", "Android"
        IOS = "ios", "iOS"

    device_id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="push_devices"
    )
    token = models.CharField(max_length=1024, unique=True)
    platform = models.CharField(
        max_length=10, choices=Platform.choices, blank=True, default=""
    )
    created_at = models.DateTimeField(default=timezone.now)
    # Each registration of the same token moves this forward; an Account
    # keeps its most recently seen devices (shared/push.py, MAX_DEVICES).
    last_seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "PUSH_DEVICES"
        indexes = [
            models.Index(fields=["user", "-last_seen_at"], name="push_device_user_idx")
        ]


class PushSetting(models.Model):
    """An Account's push switch (capstone ticket 35). Without a row push is
    on: an Account gets pushes only on phones it registered, and the phone
    itself asked the person first."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, primary_key=True, related_name="push_setting"
    )
    enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "PUSH_SETTINGS"


class SmsConfirmation(models.Model):
    """A change asked for by SMS, waiting for ``YES <code>`` from the same
    phone (capstone ticket 16, ADR 0008; shared/sms_confirmations.py). Only a
    digest of the 4-digit Confirmation Code is kept."""

    confirmation_id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="sms_confirmations"
    )
    phone = models.CharField(max_length=32)
    # What YES carries out: a key of farmers.sms_commands.ACTIONS, and its
    # arguments.
    action = models.CharField(max_length=30)
    params = models.JSONField(default=dict)
    code_digest = models.CharField(max_length=64)
    wrong_codes = models.SmallIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "SMS_CONFIRMATIONS"
        indexes = [
            models.Index(fields=["user", "phone", "expires_at"], name="sms_confirm_idx")
        ]
