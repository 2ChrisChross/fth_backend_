from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.fields.related_descriptors import ForwardManyToOneDescriptor
from django.db.models.functions import Lower


class Farm(models.Model):
    farm_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="farms",
    )
    address = models.ForeignKey(
        "api.Address",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="farms",
    )
    farm_size_hectares = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    farm_name = models.CharField(max_length=100, null=True, blank=True)
    photo_storage_key = models.CharField(max_length=255, null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "FARMS"


class ProduceCategory(models.Model):
    """A group of Crop Types Farm to Home sells (GLOSSARY: Produce Category;
    capstone ticket 25). Fruit, vegetable, grain and legume are seeded (paper
    Delimitation 3); Staff may add more, rename one or retire it. A retired
    category takes no new Listings, and one in use is never deleted.

    The key (``slug``) never changes, so apps and filters can keep it; a
    rename changes only the name shown. Crop Types point at the key."""

    produce_category_id = models.AutoField(primary_key=True)
    slug = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=60)
    created_at = models.DateTimeField(auto_now_add=True)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "PRODUCE_CATEGORIES"
        ordering = ["name", "slug"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="produce_category_name_unique"),
        ]

    def __str__(self):
        return self.name

    @property
    def is_retired(self):
        return self.retired_at is not None


class CategoryByKey(ForwardManyToOneDescriptor):
    """Lets a Crop Type's category be set by its key as well as by a
    ProduceCategory (``CropType(category="vegetable")``), as it was before
    ticket 25 made the categories a table. Reading it gives the
    ProduceCategory; ``category_id`` is the key."""

    def __set__(self, instance, value):
        if isinstance(value, str):
            setattr(instance, self.field.attname, value)
            return
        super().__set__(instance, value)


class ProduceCategoryKey(models.ForeignKey):
    forward_related_accessor_class = CategoryByKey


class CropTypeQuerySet(models.QuerySet):
    def approved(self):
        """The ordinary Crop Types every Farmer, Buyer and Staff page sees."""
        return self.filter(proposal_status=CropType.Proposal.APPROVED)

    def visible_to(self, farmer):
        """The approved ones, and ``farmer``'s own Proposed Crop Types that
        wait for Staff or were rejected (capstone ticket 43): nobody else
        sees those."""
        return self.filter(
            models.Q(proposal_status=CropType.Proposal.APPROVED)
            | models.Q(
                proposed_by=farmer,
                proposal_status__in=(
                    CropType.Proposal.WAITING,
                    CropType.Proposal.REJECTED,
                ),
            )
        )


class CropType(models.Model):
    """A kind of produce Farmers may grow and list (GLOSSARY: Crop Type).

    A Farmer may propose one (GLOSSARY: Proposed Crop Type, capstone ticket
    43): it waits for Staff, who approve it, reject it with a reason, or
    match it to an existing Crop Type. Only an approved one is shown to
    anyone but its proposer; query with ``CropType.objects.approved()`` or
    ``.visible_to(farmer)``."""

    class Proposal(models.TextChoices):
        APPROVED = "approved", "Approved"
        WAITING = "waiting", "Waiting for Staff"
        REJECTED = "rejected", "Rejected"
        MATCHED = "matched", "Matched to another crop type"

    crop_type_id = models.AutoField(primary_key=True)
    crop_name = models.CharField(max_length=255, null=True, blank=True)
    # No category: Farmers cannot list it until Staff choose one. The column
    # keeps the category's key, as it did when it was text (ticket 05).
    category = ProduceCategoryKey(
        ProduceCategory,
        to_field="slug",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="category",
        related_name="crop_types",
    )
    # The free-text category farmers.0016 could not map, kept for Staff.
    unmapped_category = models.CharField(
        max_length=255, blank=True, default="", db_default=""
    )
    base_shelf_life_days = models.SmallIntegerField(null=True, blank=True)
    # A Farmer's proposal (ticket 43); every Crop Type Staff add is approved.
    proposal_status = models.CharField(
        max_length=10,
        choices=Proposal.choices,
        default=Proposal.APPROVED,
        db_default=Proposal.APPROVED,
    )
    proposed_by = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="proposed_crop_types",
    )
    # The name as the Farmer typed it; ``crop_name`` is what Staff approved.
    proposed_name = models.CharField(
        max_length=60, blank=True, default="", db_default=""
    )
    proposed_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="decided_crop_types",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default="", db_default="")
    matched_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="matched_proposals",
    )

    objects = CropTypeQuerySet.as_manager()

    class Meta:
        managed = True
        db_table = "CROP_TYPES"
        permissions = [
            ("manage_crop_types", "Can edit crop types and their categories"),
        ]


def month_in_range(field):
    return models.Q(**{f"{field}__gte": 1, f"{field}__lte": 12}) | models.Q(
        **{f"{field}__isnull": True}
    )


def both_or_neither(first, last):
    return models.Q(**{f"{first}__isnull": True, f"{last}__isnull": True}) | models.Q(
        **{f"{first}__isnull": False, f"{last}__isnull": False}
    )


class RegionalSeason(models.Model):
    """One season of a crop type's regional crop calendar (capstone ticket
    08; GLOSSARY: Regional Crop Calendar): the months it is usually planted,
    harvested and available in an area of Central Luzon. Months are 1-12 and
    a range may run across the new year. Informational only."""

    season_id = models.AutoField(primary_key=True)
    crop_type = models.ForeignKey(
        CropType, on_delete=models.CASCADE, related_name="regional_seasons"
    )
    area = models.CharField(max_length=255)
    planting_from_month = models.PositiveSmallIntegerField(null=True, blank=True)
    planting_to_month = models.PositiveSmallIntegerField(null=True, blank=True)
    harvest_from_month = models.PositiveSmallIntegerField()
    harvest_to_month = models.PositiveSmallIntegerField()
    # Blank: available in the harvest months.
    available_from_month = models.PositiveSmallIntegerField(null=True, blank=True)
    available_to_month = models.PositiveSmallIntegerField(null=True, blank=True)
    note = models.TextField(blank=True, default="", db_default="")
    source = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "REGIONAL_CROP_SEASONS"
        constraints = [
            models.CheckConstraint(
                condition=month_in_range("planting_from_month")
                & month_in_range("planting_to_month")
                & models.Q(harvest_from_month__gte=1, harvest_from_month__lte=12)
                & models.Q(harvest_to_month__gte=1, harvest_to_month__lte=12)
                & month_in_range("available_from_month")
                & month_in_range("available_to_month"),
                name="regional_season_months_valid",
            ),
            models.CheckConstraint(
                condition=both_or_neither("planting_from_month", "planting_to_month")
                & both_or_neither("available_from_month", "available_to_month"),
                name="regional_season_ranges_whole",
            ),
        ]


class ReferencePrice(models.Model):
    """What a crop type sold for at a market on a day, as Staff recorded it
    by hand (capstone ticket 03; GLOSSARY: Reference Price). A reference,
    not a set price. Retired, never deleted, so the history stays."""

    reference_price_id = models.AutoField(primary_key=True)
    crop_type = models.ForeignKey(
        CropType, on_delete=models.PROTECT, related_name="reference_prices"
    )
    low_price_per_kg = models.DecimalField(max_digits=12, decimal_places=2)
    high_price_per_kg = models.DecimalField(max_digits=12, decimal_places=2)
    market = models.CharField(max_length=255)
    observed_on = models.DateField()
    source = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_reference_prices",
    )
    retired_at = models.DateTimeField(null=True, blank=True)
    retired_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="retired_reference_prices",
    )

    class Meta:
        db_table = "REFERENCE_PRICES"
        permissions = [
            ("manage_reference_prices", "Can record and retire Reference Prices"),
        ]
        indexes = [
            models.Index(
                fields=["crop_type", "-observed_on"], name="reference_price_latest"
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(low_price_per_kg__gte=0)
                & models.Q(high_price_per_kg__gte=models.F("low_price_per_kg")),
                name="reference_price_range_valid",
            ),
        ]


class Crop(models.Model):
    crop_id = models.AutoField(primary_key=True)
    farm = models.ForeignKey(
        "Farm", on_delete=models.SET_NULL, null=True, blank=True, related_name="crops"
    )
    crop_type = models.ForeignKey(
        "CropType",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="crops",
    )
    batch_number = models.CharField(max_length=255, null=True, blank=True)
    available_stock_kg = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    price_per_kg = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    crop_image_url = models.CharField(max_length=500, null=True, blank=True)
    image_storage_key = models.CharField(max_length=255, null=True, blank=True)
    # The current harvest's Freshness (capstone tickets 01 and 23,
    # farmers/freshness.py): when it was harvested, and 00:00 in Manila on
    # the day after its last good day.
    harvested_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    # When the Farmer first entered stock for the current harvest; once that
    # stock has run out, the next stock entry starts a new harvest.
    stock_entered_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "CROPS"
        # Added NOT VALID (farmers.0014): enforced for new and updated rows;
        # `manage.py audit_data_integrity --validate` checks existing rows.
        constraints = [
            models.CheckConstraint(
                condition=models.Q(available_stock_kg__gte=0),
                name="crop_stock_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(price_per_kg__gte=0),
                name="crop_price_nonnegative",
            ),
        ]


class NotDeletedQuerySet(models.QuerySet):
    """Rows a person deleted are kept and marked (``deleted_at``; soft
    deletes ticket 01, the owner's rule that nothing they gave us is erased).
    ``not_deleted()`` is every row still shown."""

    def not_deleted(self):
        return self.filter(deleted_at__isnull=True)


class CropStagePhoto(models.Model):
    class Stage(models.TextChoices):
        LAND_PREPARATION = "land_preparation", "Land preparation"
        PLANTING = "planting", "Planting"
        GROWING = "growing", "Growing"
        HARVESTING = "harvesting", "Harvesting"
        PACKING = "packing", "Packing"

    photo_id = models.AutoField(primary_key=True)
    crop = models.ForeignKey(
        Crop, on_delete=models.CASCADE, related_name="stage_photos"
    )
    stage = models.CharField(max_length=20, choices=Stage.choices)
    taken_on = models.DateField()
    caption = models.CharField(max_length=255, blank=True, default="")
    storage_key = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    file_size = models.IntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)
    # When the Farmer deleted it (soft deletes ticket 01): the row and its
    # file are kept; a deleted photo is shown nowhere.
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = NotDeletedQuerySet.as_manager()

    class Meta:
        db_table = "CROP_STAGE_PHOTOS"
        ordering = ("taken_on", "photo_id")
        indexes = [
            models.Index(fields=["crop", "stage"], name="stage_photo_crop_stage")
        ]


class CropOperatingExpense(models.Model):
    expense_id = models.AutoField(primary_key=True)
    crop = models.ForeignKey(
        Crop, on_delete=models.CASCADE, related_name="operating_expenses"
    )
    tag = models.CharField(max_length=255)
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )

    class Meta:
        db_table = "CROP_OPERATING_EXPENSES"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="crop_expense_amount_nonnegative",
            )
        ]


class CropCalendar(models.Model):
    calendar_id = models.AutoField(primary_key=True)
    crop = models.ForeignKey(
        "Crop",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calendars",
    )
    pickup_address = models.ForeignKey(
        "api.Address",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="crop_calendars",
    )
    calendar_status = models.BigIntegerField(null=True, blank=True)
    land_preparation_start = models.DateField(null=True, blank=True)
    land_preparation_end = models.DateField(null=True, blank=True)
    planting_start = models.DateField(null=True, blank=True)
    planting_end = models.DateField(null=True, blank=True)
    harvesting_start = models.DateField(null=True, blank=True)
    harvesting_end = models.DateField(null=True, blank=True)
    packing_duration_days = models.SmallIntegerField(null=True, blank=True)
    expected_quantity_kg = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    actual_harvested_kg = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    preorder_lead_time_days = models.SmallIntegerField(null=True, blank=True)
    delivery_date = models.DateField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "CROP_CALENDARS"


class MarketplaceListing(models.Model):
    listing_id = models.AutoField(primary_key=True)
    crop = models.ForeignKey(
        "Crop",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="marketplace_listings",
    )
    calendar = models.ForeignKey(
        "CropCalendar",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="marketplace_listings",
    )
    listing_title = models.CharField(max_length=255, null=True, blank=True)
    listing_type = models.BigIntegerField(null=True, blank=True)
    listing_price_per_kg = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    markup_per_kg = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        db_default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    is_active = models.SmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)
    # The Farmer carries Orders on this Listing to the Buyer (ticket 12).
    farmer_delivers = models.BooleanField(default=False, db_default=False)
    # When the Farmer deleted it (mobile-app asks ticket 01): taken down for
    # good and left out wherever a Listing is chosen; its Orders keep it.
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = True
        db_table = "MARKETPLACE_LISTINGS"
        permissions = [
            # Staff monitoring pages, read-only (capstone ticket 14).
            (
                "view_marketplace_monitoring",
                "Can view every Listing and the Consolidation Groups",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(markup_per_kg__gte=0),
                name="listing_markup_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(listing_price_per_kg__gte=0),
                name="listing_price_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(is_active__in=[0, 1]),
                name="listing_is_active_flag",
            ),
            models.CheckConstraint(
                condition=models.Q(deleted_at__isnull=True) | models.Q(is_active=0),
                name="listing_deleted_is_inactive",
            ),
        ]


class ListingOperatingExpense(models.Model):
    expense_id = models.AutoField(primary_key=True)
    listing = models.ForeignKey(
        MarketplaceListing, on_delete=models.CASCADE, related_name="operating_expenses"
    )
    tag = models.CharField(max_length=255)
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    expense_date = models.DateField(null=True, blank=True)
    # When the Farmer deleted the line (soft deletes ticket 01): it is kept,
    # but leaves the expenses list and every figure made from it.
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = NotDeletedQuerySet.as_manager()

    class Meta:
        db_table = "LISTING_OPERATING_EXPENSES"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="listing_expense_amount_nonnegative",
            )
        ]


class PastPhoto(models.Model):
    """A Crop's or a Farm's main photo that the Farmer replaced or removed
    (soft deletes ticket 01): its file is kept in storage and this row says
    whose it was, where it was and when it stopped being shown, so nothing
    a Farmer gave us is erased or left without an owner."""

    class Reason(models.TextChoices):
        REPLACED = "replaced", "Replaced"
        REMOVED = "removed", "Removed"

    past_photo_id = models.AutoField(primary_key=True)
    owner = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="past_photos",
    )
    farm = models.ForeignKey(
        Farm,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="past_photos",
    )
    crop = models.ForeignKey(
        Crop,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="past_photos",
    )
    storage_key = models.CharField(max_length=255)
    reason = models.CharField(max_length=10, choices=Reason.choices)
    ended_at = models.DateTimeField()

    class Meta:
        db_table = "PAST_PHOTOS"
        ordering = ("ended_at", "past_photo_id")


class FarmerCodeRequest(models.Model):
    class Purpose(models.TextChoices):
        VERIFICATION = "verification", "Account verification"
        RECOVERY = "recovery", "Account recovery"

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
        "api.User",
        on_delete=models.CASCADE,
        related_name="farmer_code_requests",
    )
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING_REVIEW,
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_farmer_code_requests",
    )
    review_reason = models.TextField(blank=True)
    code_issued_at = models.DateTimeField(null=True, blank=True)
    code_expires_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_farmer_codes",
    )
    mailed_at = models.DateTimeField(null=True, blank=True)
    mailed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mailed_farmer_codes",
    )

    class Meta:
        managed = True
        db_table = "FARMER_CODE_REQUESTS"
        ordering = ["requested_at"]
        permissions = [
            (
                "view_farmer_applications",
                "Can view farmer applications and documents",
            ),
            ("view_farmer_code_requests", "Can view farmer code requests"),
            (
                "review_farmer_code_requests",
                "Can approve or reject farmer code requests",
            ),
            (
                "issue_farmer_codes",
                "Can issue farmer verification or recovery codes",
            ),
            ("manually_verify_farmer", "Can manually verify farmer accounts"),
            ("view_dashboard_reports", "Can view dashboard reports"),
            ("view_dashboard_audit_logs", "Can view dashboard audit logs"),
            ("manage_dashboard_records", "Can create and edit dashboard records"),
            (
                "request_farmer_documents",
                "Can request additional documents from farmers",
            ),
            # Capstone ticket 19; no group includes it.
            ("register_farmers", "Can register SMS-only Farmers for them"),
        ]


class FarmerDocumentRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUBMITTED = "submitted", "Submitted"
        REVOKED = "revoked", "Revoked"

    request_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "api.User",
        on_delete=models.CASCADE,
        related_name="document_requests",
    )
    doc_type = models.BigIntegerField()
    message = models.TextField()
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="requested_farmer_documents",
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    document = models.ForeignKey(
        "api.ElectronicDocument",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="document_requests",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="revoked_farmer_document_requests",
    )
    revoke_reason = models.TextField(blank=True)

    class Meta:
        managed = True
        db_table = "FARMER_DOCUMENT_REQUESTS"
        ordering = ["-requested_at", "-request_id"]


class FarmerRevokedRefreshToken(models.Model):
    token_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "api.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="revoked_refresh_tokens",
    )
    jti = models.CharField(max_length=255, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = True
        db_table = "FARMER_REVOKED_REFRESH_TOKENS"


class FarmerAdminAuditEvent(models.Model):
    class Action(models.TextChoices):
        APPROVED = "approved", "Approved request"
        REJECTED = "rejected", "Rejected request"
        CODE_ISSUED = "code_issued", "Code issued"
        CODE_MAILED = "code_mailed", "Code mailed"
        CODE_REISSUED = "code_reissued", "Code reissued"
        MANUALLY_VERIFIED = "manually_verified", "Manually verified"

    event_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        "api.User",
        on_delete=models.CASCADE,
        related_name="farmer_admin_events",
    )
    code_request = models.ForeignKey(
        FarmerCodeRequest,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="admin_events",
    )
    staff_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="farmer_admin_events",
    )
    action = models.CharField(max_length=30, choices=Action.choices)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = True
        db_table = "FARMER_ADMIN_AUDIT_EVENTS"
        ordering = ["-created_at"]


class CropAlias(models.Model):
    """Another name for a crop type that Farmers may text (capstone ticket
    17), such as "kamatis" for Tomato. Staff keep the list on the dashboard's
    Crop names page; names are matched without regard to case."""

    alias = models.CharField(max_length=60, unique=True)
    crop_type = models.ForeignKey(
        CropType, on_delete=models.CASCADE, related_name="aliases"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "CROP_ALIASES"
        ordering = ["alias"]
        permissions = [("manage_crop_aliases", "Can edit the crop names Farmers text")]
