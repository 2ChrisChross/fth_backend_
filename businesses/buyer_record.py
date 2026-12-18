"""A Buyer's record (ticket 48): how many Strikes the Buyer has and how many
v3 Orders they have Completed.

Since the Buyer pays on receipt (ADR 0005), the Farmer and the Mover carry the
risk of not being paid, so they see this before committing: the Farmer on
each v3 Order, the Mover on each Open Delivery. Beyond it, the Farmer and
the Mover who chose the Delivery see only the Buyer's Business name (UI
refresh ticket 19); no phone number or address, and an Open Delivery names
nobody.

``with_buyer_record`` annotates a queryset of ``OrderTerms`` in one query;
``buyer_record_data`` reads the annotation.
"""

from django.db.models import Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce

from .models import BuyerStrike, OrderTerms

BUYER = "order__buyer_id"


def count_for_buyer(queryset, buyer_field):
    """The rows of ``queryset`` belonging to the outer row's Buyer, counted."""
    counted = (
        queryset.filter(**{buyer_field: OuterRef(BUYER)})
        .order_by()
        .values(buyer_field)
        .annotate(count=Count("pk"))
        .values("count")
    )
    return Coalesce(Subquery(counted, output_field=IntegerField()), 0)


def with_buyer_record(terms):
    return terms.annotate(
        buyer_strike_count=count_for_buyer(BuyerStrike.objects.counting(), "buyer_id"),
        buyer_completed_count=count_for_buyer(
            OrderTerms.objects.filter(
                status=OrderTerms.Status.COMPLETED, order__deleted_at__isnull=True
            ),
            BUYER,
        ),
    )


def buyer_record_data(terms):
    return {
        "strikes": terms.buyer_strike_count,
        "completed_orders": terms.buyer_completed_count,
    }
