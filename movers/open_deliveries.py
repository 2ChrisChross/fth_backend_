"""Open Deliveries (ticket 20).

An Accepted v3 Order that neither the Buyer (Buyer Pickup) nor the Farmer
carries is an Open Delivery at once: the Buyer pays only once it has arrived
(ticket 40, ADR 0005). It stays open until a Mover chooses it, or until its
Buyer is offered cancelling or Buyer Pickup on the Pickup Date (ticket 45).
Movers see where and when, without full addresses, and choose one; it
then belongs to that Mover alone. Each Open Delivery carries the Buyer's
record (ticket 48), since the Mover is paid only if the Buyer pays. The
v1/v2 flow, where the Buyer picks a delivery company, is unchanged.
"""

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone
from rest_framework.response import Response

from businesses.buyer_record import buyer_record_data, with_buyer_record
from businesses.delivery_fees import (
    business_address,
    pickup_address,
    with_business_addresses,
)
from businesses.eta import order_eta
from businesses.models import OrderTerms
from businesses.new_commitments import CHOOSE_DELIVERY, gate
from businesses.order_core import OrderFlowError, crop_label, locked_terms
from businesses.order_flow import order_freshness
from businesses.order_notices import OrderEvent, tell
from businesses.order_policy import (
    MOVER,
    NOT_AN_OPEN_DELIVERY,
    Facts,
    Viewer,
    actions_data,
    facts_for,
    mover_viewer,
    require,
)
from businesses.orders_v3 import flow_error_response
from businesses.party_names import (
    OrderNames,
    annotated_buyer_name,
    business_name,
    first_name,
    person_name,
    with_buyer_name,
)
from businesses.ratings import summaries
from shared.blocks import block_pairs, without_blocked
from shared.pagination import paginated_response
from shared.routing import ATTRIBUTION

from .models import Delivery, Mover
from .open_delivery_filters import arranged, clean, save_filters, saved_filters
from .operations import MoverView, address_data, company_for
from .vehicle_fit import fits_vehicles, mover_vehicles

TAKEN = "Another Mover has already chosen this Delivery."
# Statuses in which a chosen Delivery is still the Mover's to carry.
ACTIVE_STATUSES = (
    OrderTerms.Status.ACCEPTED,
    OrderTerms.Status.PICKED_UP,
    OrderTerms.Status.ARRIVED,
)


def active_deliveries():
    return Delivery.objects.active().filter(order_id=OuterRef("order_id"))


def open_deliveries():
    """Open Deliveries, with what open_delivery_data reads: each Buyer's
    Business address comes with them (performance ticket 03)."""
    return with_business_addresses(
        OrderTerms.objects.filter(
            status=OrderTerms.Status.ACCEPTED,
            fulfilment=OrderTerms.Fulfilment.MOVER,
            order__deleted_at__isnull=True,
            # Once the Buyer is offered cancelling or Buyer Pickup (ticket
            # 45), it is theirs to decide; Movers no longer see it.
            unchosen_offered_at__isnull=True,
        )
        .annotate(chosen=Exists(active_deliveries()))
        .filter(chosen=False)
        .select_related(
            "order__buyer",
            "listing__calendar__pickup_address",
            "crop__farm__address",
            "crop__crop_type",
        )
    )


# The Order's people a Mover does business with: its Farmer and its Buyer.
PARTY_FIELDS = ("farmer_id", "order__buyer_id")


def open_deliveries_for(mover):
    """The Open Deliveries this Mover may see and choose: open_deliveries()
    less those whose Farmer or Buyer has a live block, either way, with the
    Mover's Manager (business blocks ticket 02). Read from the live blocks
    each time, in the same query. open_deliveries() itself, which releases,
    unchosen offers and shared pickup use, is every Open Delivery."""
    return without_blocked(open_deliveries(), mover.user_id, *PARTY_FIELDS)


def parties(terms):
    """The Farmer's and the Buyer's user ids of the Order ``terms``."""
    return (terms.farmer_id, terms.order.buyer_id)


def area(address):
    """Town and province only: full addresses are shown once a Mover chooses."""
    if address is None:
        return None
    return {
        "barangay": address.barangay,
        "municipality_city": address.municipality_city,
        "province": address.province,
    }


def open_delivery_data(terms):
    return {
        "order_id": terms.order_id,
        "pickup_date": terms.pickup_date,
        "pickup_area": area(pickup_address(terms.listing)),
        "dropoff_area": area(business_address(terms.order.buyer)),
        "crop_name": crop_label(terms),
        "weight_kg": terms.quantity_kg,
        "distance_km": terms.distance_km,
        "travel_minutes": terms.travel_minutes,
        # When it should reach the Business: an estimate, or None (ticket 02).
        "eta": order_eta(terms),
        "delivery_fee": terms.delivery_fee,
        "route_attribution": ATTRIBUTION if terms.distance_km is not None else None,
        # An estimate, not proof of quality (capstone ticket 01).
        "freshness": order_freshness(terms),
    }


def delivery_facts(delivery):
    """The policy Facts a Mover's own Delivery gives: who holds it and its
    Trip (a Mover's rules ask nothing else)."""
    return Facts(delivery_mover_id=delivery.mover_id, delivery_trip_id=delivery.trip_id)


def chosen_delivery_data(delivery, viewer=None, now=None):
    """A Delivery the Mover chose: they are now a party of the Order, so it
    names the Buyer and the Farmer (UI refresh ticket 19), with the Mover's
    Available Actions (``actions``, architecture ticket 01). ``viewer`` is
    ``mover_viewer`` of the Mover, when a list works it out once."""
    terms = delivery.order.terms
    now = now or timezone.now()
    viewer = viewer or mover_viewer(delivery.mover, now=now)
    return open_delivery_data(terms) | {
        "actions": actions_data(terms, viewer, now, delivery_facts(delivery)),
        "farm_name": OrderNames(terms).farm_name,
        "farmer_name": person_name(terms.farmer),
        "farmer_first_name": first_name(terms.farmer),
        "buyer_name": annotated_buyer_name(delivery)
        if hasattr(delivery, "buyer_business_name")
        else business_name(terms.order.buyer),
        "delivery_id": delivery.pk,
        "status": terms.status,
        "trip_id": delivery.trip_id,
        "chosen_at": delivery.chosen_at,
        "pickup_address": address_data(pickup_address(terms.listing)),
        "dropoff_address": address_data(business_address(terms.order.buyer)),
        "buyer_id": terms.order.buyer_id,
        "farmer_id": terms.farmer_id,
    }


@transaction.atomic
def choose(mover, user, order_id, chosen_group=None, now=None):
    """Give the Open Delivery to this Mover. Raises OrderFlowError if it isn't
    open (any more). ``chosen_group`` marks the Deliveries of one
    Consolidation Group chosen together (capstone ticket 10). Choosing is a
    New Commitment: NewCommitmentRefused while the Mover's Manager may make
    none (architecture ticket 02). Every choice comes here, so an Order
    whose Farmer or Buyer is blocked with the Mover's Manager, either way,
    is refused here as one that isn't open (business blocks ticket 02)."""
    now = now or timezone.now()
    gate(user, CHOOSE_DELIVERY, now)
    terms = locked_terms(order_id)
    # Open: Accepted, for a Mover, not offered to the Buyer, not deleted by
    # Staff, and nobody holds it (``order_policy.mover_choose``).
    require(
        terms,
        Viewer(MOVER, mover_id=mover.pk),
        "choose",
        now,
        facts_for(terms),
    )
    if block_pairs([mover.user_id], parties(terms)):
        raise OrderFlowError(NOT_AN_OPEN_DELIVERY, 404)
    try:
        with transaction.atomic():
            delivery = Delivery.objects.create(
                order_id=order_id,
                mover=mover,
                chosen_by=user,
                chosen_group=chosen_group,
            )
    except IntegrityError:
        raise OrderFlowError(TAKEN) from None
    tell(
        OrderEvent.DELIVERY_CHOSEN,
        terms,
        buyer=terms.order.buyer,
        farmer=terms.farmer,
        mover_company=mover,
    )
    return delivery


DELIVERY_RELATED = (
    "order__terms__listing__calendar__pickup_address",
    "order__terms__crop__farm__address",
    "order__terms__crop__crop_type",
    "order__terms__farmer",
    "order__buyer",
)


def deliveries_of(mover):
    """Every Delivery the Mover carries or carried, whatever its Order's
    status, with what chosen_delivery_data reads."""
    return with_buyer_name(
        with_business_addresses(
            Delivery.objects.active()
            .filter(mover=mover)
            .select_related(*DELIVERY_RELATED)
        )
    )


def deliveries_chosen_by(mover):
    return (
        deliveries_of(mover)
        .filter(order__terms__status__in=ACTIVE_STATUSES)
        .order_by("order__terms__pickup_date", "delivery_id")
    )


def mover_orders_by_id(user, order_ids):
    """The Deliveries among ``order_ids`` that the user's Mover still carries
    or carried (not given back), as chosen_delivery_data, for their
    notifications (UI refresh ticket 19)."""
    mover = Mover.objects.filter(user=user, date_time_deleted__isnull=True).first()
    if mover is None:
        return {}
    deliveries = deliveries_of(mover).filter(order_id__in=order_ids)
    viewer = mover_viewer(mover, user)
    return {item.order_id: chosen_delivery_data(item, viewer) for item in deliveries}


class OpenDeliveriesView(MoverView):
    def get(self, request):
        mover = company_for(request.user)
        filters = clean(request.query_params, mover)
        terms = arranged(open_deliveries_for(mover), filters, mover)
        vehicles = list(mover_vehicles(mover))
        viewer = mover_viewer(mover, request.user)
        return paginated_response(
            request,
            with_buyer_record(terms),
            lambda page: open_deliveries_data(page, vehicles, viewer),
        )


def open_deliveries_data(page, vehicles, viewer, now=None):
    """Open Deliveries with the Mover's Available Actions (``actions``:
    choose it, or wait while Ratings are Due; architecture ticket 01), the
    Buyer's record, which of the Mover's Vehicles each fits (capstone ticket
    34), and the Buyer's and the Farmer's averages from 3 revealed Ratings
    (capstone ticket 37). Nobody holds an Open Delivery, so its Facts are
    empty."""
    ratings = summaries(
        [terms.order.buyer_id for terms in page] + [terms.farmer_id for terms in page]
    )
    now = now or timezone.now()
    return [
        open_delivery_data(terms)
        | {
            "actions": actions_data(terms, viewer, now, Facts()),
            "buyer_record": buyer_record_data(terms),
            "buyer_rating": ratings.get(terms.order.buyer_id),
            "farmer_rating": ratings.get(terms.farmer_id),
            "fits_vehicles": fits_vehicles(terms.quantity_kg, vehicles),
        }
        for terms in page
    ]


class OpenDeliveryFiltersView(MoverView):
    """The Mover's saved default Open Delivery filters (capstone ticket 09)."""

    def get(self, request):
        return Response(saved_filters(company_for(request.user)))

    def put(self, request):
        return Response(save_filters(company_for(request.user), request.data))


class ChooseDeliveryView(MoverView):
    def post(self, request, order_id):
        mover = company_for(request.user)
        try:
            delivery = choose(mover, request.user, order_id)
        except OrderFlowError as error:
            return flow_error_response(error)
        delivery = deliveries_chosen_by(mover).get(pk=delivery.pk)
        return Response(
            chosen_delivery_data(delivery, mover_viewer(mover, request.user)),
            status=201,
        )


class ChosenDeliveriesView(MoverView):
    def get(self, request):
        mover = company_for(request.user)
        viewer = mover_viewer(mover, request.user)
        return paginated_response(
            request,
            deliveries_chosen_by(mover),
            lambda page: [chosen_delivery_data(delivery, viewer) for delivery in page],
        )
