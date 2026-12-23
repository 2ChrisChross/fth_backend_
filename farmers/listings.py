"""The Listing module (architecture ticket 05; see GLOSSARY.md: Listing, Crop,
Crop Type, Preorder, New Commitment).

Every rule for posting a Listing, changing its price, stock or anything else,
taking it down and deleting it lives here; the Farmer API and the SMS
Commands only read their own input format and translate a refusal:

- ``post(user, NewListing, now)``: a Listing on an existing Crop of the
  Farmer's (``ExistingCrop``, which gets a copy of the Crop's latest
  calendar) or on a new Crop on one of their Farms (``NewCrop``, with its
  stock);
- ``change(user, listing_id, ListingChange, now)``: any of title, batch,
  price, stock, visibility and Farmer delivers; ``take_down`` is the change
  that only hides it;
- ``delete(user, listing_id, now)``: take it down and mark it deleted
  (``deleted_at``, mobile-app asks ticket 01), a soft delete that erases
  nothing (soft deletes ticket 01): a deleted Listing is kept, but is no
  longer the Farmer's to choose (``owned_listings``) nor on any marketplace
  feed, and never comes back; its Orders carry on and keep it;
- ``check_post`` / ``check_change``: every rule, nothing written, so an SMS
  Command can refuse before it texts a Confirmation Code.

The rules, in the order they are asked:

1. a price or stock is never negative (``price_negative``,
   ``stock_negative``);
2. posting and every change but taking down (or deleting) are New
   Commitments: the gate
   (``businesses.new_commitments``) refuses while the Farmer may make none,
   raising its own ``NewCommitmentRefused``;
3. only the Farmer's own active Farm, Crop or Listing, and a crop type they
   can see (``farm_not_found``, ``crop_not_found``, ``listing_not_found``,
   ``crop_type_not_found``);
4. a new Listing only of a listable Crop Type (``refuse_unlistable``): the
   Crop has one (``crop_has_no_type``), Staff approved it
   (``crop_type_waiting``, ``crop_type_rejected``), it has a Produce Category
   (``crop_type_not_supported``) and that category takes new Listings
   (``category_retired``). Listings already up stay when Staff retire one;
5. one map-pin rule (capstone ticket 48, Q30): a visible Listing needs a
   pinned Farm, a hidden one may wait (``farm_no_pin``). Posting it visible
   or putting a hidden one up is refused until the Farm is pinned; a Listing
   already up is left alone.

A refusal is ``ListingRefused(code, field, message)``: ``field`` is the
input it is about, named as the Farmer API names it. Adding stock enters it
through the Order lifecycle (``order_flow.enter_stock``, imported at the
top) so accepted Preorders take their share first (ticket 26, Q31).

Lock order: the Listing, then its Crop (and a Farm before a new Crop), as
the Order lifecycle locks a Crop after its Order.
"""

from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from businesses.new_commitments import CHANGE_LISTING, POST_LISTING, gate
from businesses.order_flow import enter_stock
from shared.map_pins import FARM_HOLD, has_pin

from .freshness import record_harvest
from .models import Crop, CropCalendar, CropType, Farm, MarketplaceListing

PRICE_NEGATIVE = "price_negative"
STOCK_NEGATIVE = "stock_negative"
FARM_NOT_FOUND = "farm_not_found"
CROP_NOT_FOUND = "crop_not_found"
CROP_TYPE_NOT_FOUND = "crop_type_not_found"
LISTING_NOT_FOUND = "listing_not_found"
CROP_HAS_NO_TYPE = "crop_has_no_type"
CROP_TYPE_WAITING = "crop_type_waiting"
CROP_TYPE_REJECTED = "crop_type_rejected"
CROP_TYPE_NOT_SUPPORTED = "crop_type_not_supported"
CATEGORY_RETIRED = "category_retired"
FARM_NO_PIN = "farm_no_pin"
# The refusals that say what isn't there (or isn't the Farmer's), as against
# the rules that say no to what is.
NOT_FOUND = (FARM_NOT_FOUND, CROP_NOT_FOUND, CROP_TYPE_NOT_FOUND, LISTING_NOT_FOUND)

# The words the app has always shown for a negative amount.
NOT_NEGATIVE = "Ensure this value is greater than or equal to 0."


class ListingRefused(Exception):
    """A Listing rule says no: ``code`` (above), the ``field`` it is about,
    and a plain English ``message``. ``farm`` is the Farm a ``farm_no_pin``
    is about."""

    def __init__(self, code, field, message, farm=None):
        super().__init__(message)
        self.code = code
        self.field = field
        self.message = message
        self.farm = farm


@dataclass(frozen=True)
class NewCrop:
    """A new Crop on one of the Farmer's Farms, with the stock harvested."""

    farm_id: int
    crop_type_id: int
    available_stock_kg: Decimal
    batch_number: str = ""


@dataclass(frozen=True)
class ExistingCrop:
    """One of the Farmer's Crops; ``batch_number`` None keeps its batch."""

    crop_id: int
    batch_number: str | None = None


@dataclass(frozen=True)
class NewListing:
    crop: NewCrop | ExistingCrop
    title: str
    price_per_kg: Decimal
    is_active: bool
    farmer_delivers: bool = False


@dataclass(frozen=True)
class ListingChange:
    """What changes; None leaves it as it is."""

    title: str | None = None
    batch_number: str | None = None
    available_stock_kg: Decimal | None = None
    price_per_kg: Decimal | None = None
    is_active: bool | None = None
    farmer_delivers: bool | None = None

    def takes_down_only(self):
        """True when the change only takes the Listing down: that starts
        nothing new, so it never waits (architecture ticket 02, Q20)."""
        return self == TAKE_DOWN


TAKE_DOWN = ListingChange(is_active=False)


def owned_listings(user):
    """The Farmer's Listings on their active Farms and Crops, not deleted."""
    return MarketplaceListing.objects.filter(
        deleted_at__isnull=True,
        crop__farm__user=user,
        crop__farm__deleted_at__isnull=True,
        crop__deleted_at__isnull=True,
    )


def copy_calendar(calendar):
    """A new calendar row with the same values (a Listing's or an Order's
    calendar is never changed under it)."""
    values = {
        item.attname: getattr(calendar, item.attname)
        for item in CropCalendar._meta.concrete_fields
        if not item.primary_key
    }
    return CropCalendar.objects.create(**values)


def harvest_on_stock_entry(crop, new_stock, now):
    """Stock entered for a Crop that has none starts (or stocks) its harvest."""
    old = crop.available_stock_kg
    if new_stock > 0 and not (old and old > 0):
        record_harvest(crop, stock_entered=True, now=now)
        crop.save(update_fields=["harvested_at", "expires_at", "stock_entered_at"])


def refuse_negative(price_per_kg=None, available_stock_kg=None):
    if available_stock_kg is not None and available_stock_kg < 0:
        raise ListingRefused(STOCK_NEGATIVE, "available_stock_kg", NOT_NEGATIVE)
    if price_per_kg is not None and price_per_kg < 0:
        raise ListingRefused(PRICE_NEGATIVE, "price_per_kg", NOT_NEGATIVE)


def refuse_unlistable(crop_type, field):
    """A new Listing only of a crop type in an active Produce Category
    (tickets 05 and 25). A Proposed Crop Type is listed only once Staff
    approve it (ticket 43). ``field`` is where the crop type came from."""
    name = crop_type.crop_name or "This crop type"
    if crop_type.proposal_status == CropType.Proposal.WAITING:
        raise ListingRefused(
            CROP_TYPE_WAITING, field, f"{name} can't be listed until Staff approve it."
        )
    if crop_type.proposal_status != CropType.Proposal.APPROVED:
        raise ListingRefused(
            CROP_TYPE_REJECTED,
            field,
            f"{name} can't be listed: Staff did not approve it. Change the "
            "Crop's crop type to list it.",
        )
    if crop_type.category_id is None:
        raise ListingRefused(
            CROP_TYPE_NOT_SUPPORTED,
            field,
            f"{name} can't be listed: Farm to Home sells fresh fruits, "
            "vegetables, grains and legumes only.",
        )
    if crop_type.category.is_retired:
        raise ListingRefused(
            CATEGORY_RETIRED,
            field,
            f"{name} can't be listed: {crop_type.category} takes no new Listings.",
        )


def refuse_unpinned(farm, visible, field):
    """The one map-pin rule: a visible Listing needs a pinned Farm, since no
    Delivery Fee can be worked out without one; a hidden one may wait."""
    if visible and not has_pin(farm.address):
        raise ListingRefused(FARM_NO_PIN, field, FARM_HOLD, farm=farm)


def _checked_post(user, new, now):
    """Ask every rule for ``new`` under the rows' locks: (farm, crop type,
    existing Crop or None)."""
    crop = new.crop
    refuse_negative(new.price_per_kg, getattr(crop, "available_stock_kg", None))
    gate(user, POST_LISTING, now)
    if isinstance(crop, ExistingCrop):
        existing = (
            Crop.objects.select_for_update(of=("self",))
            .select_related("farm__address", "crop_type__category")
            .filter(
                pk=crop.crop_id,
                farm__user=user,
                farm__deleted_at__isnull=True,
                deleted_at__isnull=True,
            )
            .first()
        )
        if existing is None:
            raise ListingRefused(CROP_NOT_FOUND, "crop_id", "You have no such Crop.")
        if existing.crop_type_id is None:
            raise ListingRefused(
                CROP_HAS_NO_TYPE,
                "crop_id",
                "This crop has no crop type and cannot be listed.",
            )
        refuse_unlistable(existing.crop_type, "crop_id")
        refuse_unpinned(existing.farm, new.is_active, "crop_id")
        return existing.farm, existing.crop_type, existing
    farm = (
        Farm.objects.select_for_update()
        .filter(pk=crop.farm_id, user=user, deleted_at__isnull=True)
        .first()
    )
    if farm is None:
        raise ListingRefused(FARM_NOT_FOUND, "farm_id", "You have no such Farm.")
    crop_type = (
        CropType.objects.visible_to(user)
        .select_related("category")
        .filter(pk=crop.crop_type_id)
        .first()
    )
    if crop_type is None:
        raise ListingRefused(
            CROP_TYPE_NOT_FOUND, "crop_type_id", "There is no such crop type."
        )
    refuse_unlistable(crop_type, "crop_type_id")
    refuse_unpinned(farm, new.is_active, "farm_id")
    return farm, crop_type, None


@transaction.atomic
def check_post(user, new, now=None):
    """Raise what ``post`` would refuse; write nothing."""
    _checked_post(user, new, now or timezone.now())


@transaction.atomic
def post(user, new, now=None):
    """Post ``new`` (a NewListing) for the Farmer ``user`` at ``now``; returns
    the Listing. Raises ListingRefused, or NewCommitmentRefused while the
    Farmer may make no New Commitment."""
    now = now or timezone.now()
    farm, crop_type, crop = _checked_post(user, new, now)
    if crop is not None:
        if new.crop.batch_number is not None:
            crop.batch_number = new.crop.batch_number
            crop.save(update_fields=["batch_number"])
        calendar = crop.calendars.order_by("-calendar_id").first()
        if calendar is not None:
            calendar = copy_calendar(calendar)
        else:
            calendar = CropCalendar.objects.create(
                crop=crop, pickup_address=farm.address
            )
    else:
        crop = Crop(
            farm=farm,
            crop_type=crop_type,
            batch_number=new.crop.batch_number,
            available_stock_kg=new.crop.available_stock_kg,
            price_per_kg=new.price_per_kg,
        )
        if crop.available_stock_kg > 0:
            record_harvest(crop, stock_entered=True, now=now)
        crop.save()
        calendar = CropCalendar.objects.create(crop=crop, pickup_address=farm.address)
    return MarketplaceListing.objects.create(
        crop=crop,
        calendar=calendar,
        listing_title=new.title,
        listing_price_per_kg=new.price_per_kg,
        is_active=int(new.is_active),
        farmer_delivers=new.farmer_delivers,
        created_at=now,
    )


def _checked_change(user, listing_id, changes, now):
    """Ask every rule for ``change`` under the Listing's lock: the Listing."""
    refuse_negative(changes.price_per_kg, changes.available_stock_kg)
    if not changes.takes_down_only():
        gate(user, CHANGE_LISTING, now)
    listing = (
        owned_listings(user)
        .select_for_update(of=("self",))
        .select_related("crop__farm__address")
        .filter(pk=listing_id)
        .first()
    )
    if listing is None:
        raise ListingRefused(
            LISTING_NOT_FOUND, "listing_id", "You have no such Listing."
        )
    if changes.is_active and not listing.is_active:
        refuse_unpinned(listing.crop.farm, True, "is_active")
    return listing


@transaction.atomic
def check_change(user, listing_id, changes, now=None):
    """Raise what ``change`` would refuse; write nothing."""
    _checked_change(user, listing_id, changes, now or timezone.now())


@transaction.atomic
def change(user, listing_id, changes, now=None):
    """Make ``changes`` (a ListingChange) to one of the Farmer's Listings at
    ``now``; returns it, with its
    Crop. Raises ListingRefused, or NewCommitmentRefused for anything but
    taking it down while the Farmer may make no New Commitment."""
    now = now or timezone.now()
    listing = _checked_change(user, listing_id, changes, now)
    if changes.available_stock_kg is not None:
        harvest_on_stock_entry(
            Crop.objects.select_for_update(of=("self",))
            .select_related("crop_type")
            .get(pk=listing.crop_id),
            changes.available_stock_kg,
            now,
        )
        crop = enter_stock(listing.crop_id, changes.available_stock_kg)
    else:
        crop = Crop.objects.select_for_update().get(pk=listing.crop_id)
    if changes.batch_number is not None:
        crop.batch_number = changes.batch_number
    if changes.price_per_kg is not None:
        crop.price_per_kg = changes.price_per_kg
        listing.listing_price_per_kg = changes.price_per_kg
    if changes.title is not None:
        listing.listing_title = changes.title
    if changes.is_active is not None:
        listing.is_active = int(changes.is_active)
    if changes.farmer_delivers is not None:
        listing.farmer_delivers = changes.farmer_delivers
    crop.save()
    listing.save()
    listing.crop = crop
    return listing


def take_down(user, listing_id, now=None):
    """Hide one of the Farmer's Listings. Never waits (Q20)."""
    return change(user, listing_id, TAKE_DOWN, now)


@transaction.atomic
def delete(user, listing_id, now=None):
    """Delete one of the Farmer's Listings at ``now``: taken down, as
    ``take_down``, and marked deleted, so nothing chooses it again. Like
    taking down it starts nothing new, so it never waits; its Orders carry
    on. Returns the Listing. Raises ListingRefused ``listing_not_found``,
    also for one already deleted."""
    now = now or timezone.now()
    listing = take_down(user, listing_id, now)
    listing.deleted_at = now
    listing.save(update_fields=["deleted_at"])
    return listing
