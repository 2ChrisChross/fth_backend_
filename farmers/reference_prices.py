"""Reference Prices (capstone ticket 03): what a crop type sold for at a market,
as Staff recorded it by hand from the Department of Agriculture's price
monitoring (Bantay Presyo; there is no DA API).

A reference, not a set price: Farm to Home does not set or enforce prices
(Price Act, paper Chapter II). The Farmer's pricing shows the latest one for
the Crop's type: not retired, the latest ``observed_on`` (then the latest
recorded). One observed more than ``REFERENCE_PRICE_OLD_AFTER_DAYS``
(default 14) days ago is shown as old. Before a Listing exists, the price
screen reads the same object for a crop type (capstone ticket 33).
"""

from django.conf import settings
from django.utils import timezone

from .models import ReferencePrice


def in_use():
    """Reference Prices not retired, the newest first."""
    return ReferencePrice.objects.filter(retired_at__isnull=True).order_by(
        "-observed_on", "-reference_price_id"
    )


def latest_for(crop_type_id):
    if crop_type_id is None:
        return None
    return in_use().filter(crop_type_id=crop_type_id).first()


def latest_by_crop_type(crop_type_ids):
    """{crop type id: its latest Reference Price} for those that have one, in
    one query (capstone ticket 33: ``reference_price`` on each crop type)."""
    latest = (
        in_use()
        .filter(crop_type_id__in=crop_type_ids)
        .order_by("crop_type_id", "-observed_on", "-reference_price_id")
        .distinct("crop_type_id")
    )
    return {price.crop_type_id: price for price in latest}


def is_old(price, today=None):
    today = today or timezone.localdate()
    return (today - price.observed_on).days > settings.REFERENCE_PRICE_OLD_AFTER_DAYS


def reference_price_data(price):
    """The ``reference_price`` of a Listing's pricing and of a crop type, or
    None."""
    if price is None:
        return None
    return {
        "low": format(price.low_price_per_kg, ".2f"),
        "high": format(price.high_price_per_kg, ".2f"),
        "market": price.market,
        "observed_on": price.observed_on.isoformat(),
        "source": price.source,
        "is_old": is_old(price),
    }
