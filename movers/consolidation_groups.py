"""Consolidation Groups of Open Deliveries (capstone ticket 10, ADR 0009).

The system suggests groups; Movers choose. Groups are worked out from the
current Open Deliveries each time they are asked for, never stored, so they
always match what is open. The rule itself is ``movers.consolidation``.
"""

import uuid
from datetime import timedelta
from decimal import Decimal
from functools import cached_property

from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from businesses.buyer_record import buyer_record_data, with_buyer_record
from businesses.delivery_fees import (
    business_address,
    pickup_address,
    with_business_addresses,
)
from businesses.models import OrderTerms
from businesses.new_commitments import CHOOSE_GROUP, gate
from businesses.order_core import OrderFlowError
from businesses.order_policy import Facts, actions_data, mover_viewer

from .consolidation import (
    WINDOW_DAYS,
    Candidate,
    consolidation_groups,
    name_key,
    one_group,
    pooling_partners,
    readiness,
    threshold_for,
)
from .models import Delivery, WeightThreshold
from .open_deliveries import (
    choose,
    chosen_delivery_data,
    deliveries_chosen_by,
    open_deliveries,
    open_deliveries_for,
    open_delivery_data,
)
from .operations import MoverView, company_for
from .vehicle_fit import fits_vehicles, mover_vehicles

MAX_GROUP_SIZE = 100
# The weight threshold when Staff have set none at all (capstone ticket 11);
# migration logistics.0017 stores it as the default row.
DEFAULT_THRESHOLD_KG = Decimal("1000.00")
NOT_ONE_GROUP = (
    "These Deliveries don't make one Consolidation Group: they need the same "
    "drop-off area, pickups in one province and Pickup Dates within the "
    "group's window. Choose them one by one instead."
)


def candidate_for(terms):
    """The Open Delivery ``terms`` as the grouping rule sees it."""
    pickup = pickup_address(terms.listing)
    dropoff = business_address(terms.order.buyer)
    crop_type = terms.crop.crop_type
    return Candidate(
        order_id=terms.order_id,
        pickup_date=terms.pickup_date,
        shelf_life_days=crop_type.base_shelf_life_days if crop_type else None,
        pickup_province=pickup.province if pickup else None,
        pickup_place_id=pickup.pk if pickup else None,
        dropoff_municipality=dropoff.municipality_city if dropoff else None,
        dropoff_province=dropoff.province if dropoff else None,
        business_id=terms.order.buyer_id,
        weight_kg=terms.quantity_kg,
        delivery_fee=terms.delivery_fee,
        pickup_municipality=pickup.municipality_city if pickup else None,
        farm_id=terms.crop.farm_id,
        open_to_share=terms.open_to_shared_pickup,
    )


def town(address):
    if address is None:
        return {"municipality_city": None, "province": None}
    return {
        "municipality_city": address.municipality_city,
        "province": address.province,
    }


def current_groups(terms=None):
    """[(Group, [OrderTerms in the group's order])] for the Open Deliveries
    ``terms`` (all of them by default; a Mover's are
    ``open_deliveries_for(mover)``, business blocks ticket 02)."""
    return groups_of(
        list(with_buyer_record(terms if terms is not None else open_deliveries()))
    )


def groups_of(terms):
    """current_groups for Open Deliveries already loaded (a list): the rule
    only, no query."""
    by_id = {item.order_id: item for item in terms}
    groups = consolidation_groups([candidate_for(item) for item in terms])
    return [
        (group, [by_id[order_id] for order_id in group.order_ids]) for group in groups
    ]


def consolidated_counts():
    """{order_id: how many other Open Deliveries share its group}."""
    return {
        order_id: len(group.members) - 1
        for group, _ in current_groups()
        for order_id in group.order_ids
    }


class Consolidated:
    """What consolidated_with reads, looked up once for a list of Orders
    (performance ticket 05): their active Deliveries (the list's
    ``order_flow.Carriers``), how many active Deliveries share each of
    their chosen groups (one query), and the Open Deliveries' groups,
    worked out only if an Order on the list is still open."""

    def __init__(self, carriers):
        self.carriers = carriers
        groups = {
            delivery.chosen_group
            for delivery in carriers.deliveries.values()
            if delivery.chosen_group is not None
        }
        self.sizes = (
            {
                row["chosen_group"]: row["size"]
                for row in Delivery.objects.active()
                .filter(chosen_group__in=groups)
                .values("chosen_group")
                .annotate(size=Count("pk"))
                .order_by()
            }
            if groups
            else {}
        )

    def delivery(self, order_id):
        return self.carriers.delivery(order_id)

    def others_chosen_with(self, delivery):
        # The Delivery is active and in its own group, so one less.
        return self.sizes[delivery.chosen_group] - 1

    @cached_property
    def counts(self):
        return consolidated_counts()


def consolidated_with(terms, consolidated=None):
    """How many other Orders the Order ``terms`` goes with to the same place:
    its Consolidation Group's other Deliveries while open, or once chosen,
    the others the Mover chose with it and still carries. A count only;
    ``consolidated`` is the list's Consolidated when a list looks it up
    once."""
    if terms.fulfilment != OrderTerms.Fulfilment.MOVER:
        return 0
    if consolidated is not None:
        delivery = consolidated.delivery(terms.order_id)
    else:
        delivery = Delivery.objects.active().filter(order_id=terms.order_id).first()
    if delivery is not None:
        if delivery.chosen_group is None:
            return 0
        if consolidated is not None:
            return consolidated.others_chosen_with(delivery)
        together = Delivery.objects.active().filter(chosen_group=delivery.chosen_group)
        return together.exclude(pk=delivery.pk).count()
    if terms.status != OrderTerms.Status.ACCEPTED:
        return 0
    counts = consolidated.counts if consolidated is not None else consolidated_counts()
    return counts.get(terms.order_id, 0)


def weight_thresholds():
    """{name_key(province): kg} as Staff set them; "" is the default."""
    found = {
        name_key(row.province): row.threshold_kg
        for row in WeightThreshold.objects.all()
    }
    found.setdefault("", DEFAULT_THRESHOLD_KG)
    return found


def load_status(group, thresholds):
    """Whether the group is a Ready Load (capstone ticket 11): at or over
    the threshold of the province it goes to. A signal, not a lock."""
    threshold = threshold_for(group.members[0].dropoff_province, thresholds)
    ready, short = readiness(group.total_kg, threshold)
    return {"threshold_kg": threshold, "ready": ready, "kg_to_threshold": short}


def shipping_terms():
    """Accepted Orders a Mover carries or will carry, chosen or not: what
    group pooling counts (capstone ticket 12)."""
    return with_business_addresses(
        OrderTerms.objects.filter(
            status=OrderTerms.Status.ACCEPTED,
            fulfilment=OrderTerms.Fulfilment.MOVER,
            order__deleted_at__isnull=True,
            unchosen_offered_at__isnull=True,
        ).select_related(
            "order__buyer",
            "listing__calendar__pickup_address",
            "crop__farm__address",
            "crop__crop_type",
        )
    )


def can_pool(terms):
    """Whether the Order ``terms`` takes part in group pooling at all
    (capstone ticket 12): Accepted, carried by a Mover, with a Pickup Date."""
    return (
        terms.status == OrderTerms.Status.ACCEPTED
        and terms.fulfilment == OrderTerms.Fulfilment.MOVER
        and terms.pickup_date is not None
    )


def pooling_reach(pickup_date):
    """(first, last) Pickup Date another Order may have to pool with one on
    ``pickup_date``: no window is longer than WINDOW_DAYS, so nothing further
    off can fit."""
    reach = timedelta(days=WINDOW_DAYS - 1)
    return pickup_date - reach, pickup_date + reach


class ShippingOrders:
    """The shipping Orders (``shipping_terms()``) within reach of the Orders
    ``terms``, loaded in one query, each made a Candidate at most once: what
    a request pools its Orders against (performance ticket 04). The rule
    stays ``pooling_partners``; this only looks up, once, what it is given."""

    def __init__(self, terms):
        dates = [item.pickup_date for item in terms if can_pool(item)]
        if not dates:
            self.rows = []
        else:
            first, _ = pooling_reach(min(dates))
            _, last = pooling_reach(max(dates))
            self.rows = list(
                shipping_terms().filter(pickup_date__gte=first, pickup_date__lte=last)
            )
        self.by_order = {item.order_id: item for item in self.rows}
        self.candidates = {}

    def candidate(self, terms):
        """candidate_for(terms), built once; the Order's shipping row is used
        when it is one, as it is the same row."""
        order_id = terms.order_id
        if order_id not in self.candidates:
            self.candidates[order_id] = candidate_for(
                self.by_order.get(order_id, terms)
            )
        return self.candidates[order_id]

    def matches(self, terms):
        """[(OrderTerms, Candidate)] of other Farms' Orders that pool with the
        Farmer's Order ``terms`` (capstone ticket 12): Accepted, carried by a
        Mover, picked up in the same town, going to the same drop-off area
        within one window of it. Empty unless ``terms`` is itself such an
        Order."""
        if not can_pool(terms):
            return []
        first, last = pooling_reach(terms.pickup_date)
        farm_id = terms.crop.farm_id
        others = [
            item
            for item in self.rows
            if first <= item.pickup_date <= last
            and item.order_id != terms.order_id
            and item.crop.farm_id != farm_id
        ]
        candidates = {item.order_id: (item, self.candidate(item)) for item in others}
        partners = pooling_partners(
            self.candidate(terms), [candidate for _, candidate in candidates.values()]
        )
        return [candidates[item.order_id] for item in partners]

    def pooling(self, terms):
        """Group pooling for the Farmer's Order ``terms``: see pooling_for."""
        partners = [candidate for _, candidate in self.matches(terms)]
        if not partners:
            return None
        own = self.candidate(terms)
        dates = [own.pickup_date, *(item.pickup_date for item in partners)]
        return {
            "nearby_farms": len({item.farm_id for item in partners}),
            "total_kg": sum((item.weight_kg for item in partners), Decimal("0")),
            "window_start": min(dates),
            "window_end": max(dates),
            # The Order's own drop-off area, as its Candidate has it.
            "dropoff_area": {
                "municipality_city": own.dropoff_municipality,
                "province": own.dropoff_province,
            },
        }


def pooling_matches(terms):
    """ShippingOrders.matches for the one Order ``terms``."""
    return ShippingOrders([terms]).matches(terms)


def pooling_partner_terms(terms):
    """The Orders that pool with ``terms`` (ticket 28 nudges their Farmers).
    For the server only: never shown to another Farmer."""
    return [item for item, _ in pooling_matches(terms)]


def pooling_for(terms, shipping=None):
    """Group pooling for the Farmer's Order ``terms`` (capstone ticket 12):
    how many other Farms in the same town ship to the same drop-off area
    within one window of it, and their total kg. Counts only: never which
    Farms, whose, or where exactly. None unless the Order is Accepted and a
    Mover carries it, and other Farms are shipping so. ``shipping`` is the
    request's ShippingOrders when a list pools many Orders."""
    return (shipping or ShippingOrders([terms])).pooling(terms)


def group_data(group, members, thresholds, vehicles=(), viewer=None, now=None):
    """``vehicles`` are the Mover's, to show which of them the group and each
    of its Deliveries fit (capstone ticket 34). With ``viewer`` (the Mover's
    ``mover_viewer``), each Delivery carries the Mover's Available Actions, as
    on the Open Deliveries list (architecture ticket 01)."""
    now = now or timezone.now()
    pickup_areas = []
    for terms in members:
        area = town(pickup_address(terms.listing))
        if area not in pickup_areas:
            pickup_areas.append(area)
    return {
        "order_ids": group.order_ids,
        "deliveries": [
            open_delivery_data(terms)
            | (
                {"actions": actions_data(terms, viewer, now, Facts())}
                if viewer is not None
                else {}
            )
            | {
                "buyer_record": buyer_record_data(terms),
                "fits_vehicles": fits_vehicles(terms.quantity_kg, vehicles),
            }
            for terms in members
        ],
        "total_kg": group.total_kg,
        "total_delivery_fee": group.total_delivery_fee,
        "pickup_from": group.pickup_from,
        "pickup_to": group.pickup_to,
        # An estimate (Delimitation 6): the days the Pickup Dates may span.
        "window_days": group.window_days,
        "pickup_areas": pickup_areas,
        "dropoff_area": town(business_address(members[0].order.buyer)),
        # A Farmer in the group is open to a shared pickup (ticket 12).
        "open_to_shared_pickup": any(item.open_to_share for item in group.members),
        # The Mover's Vehicles the whole group fits, as one load.
        "fits_vehicles": fits_vehicles(group.total_kg, vehicles),
    } | load_status(group, thresholds)


class ConsolidationGroupsView(MoverView):
    def get(self, request):
        thresholds = weight_thresholds()
        mover = company_for(request.user)
        vehicles = list(mover_vehicles(mover))
        now = timezone.now()
        viewer = mover_viewer(mover, request.user, now)
        return Response(
            [
                group_data(*pair, thresholds, vehicles, viewer, now)
                for pair in current_groups(open_deliveries_for(mover))
            ]
        )


class GroupChoiceError(Exception):
    """Nothing was chosen: ``unavailable`` are the Orders no longer open."""

    def __init__(self, unavailable):
        super().__init__(unavailable)
        self.unavailable = unavailable

    @property
    def message(self):
        named = ", ".join(f"#{order_id}" for order_id in self.unavailable)
        one = len(self.unavailable) == 1
        return (
            f"Order{'' if one else 's'} {named} {'is' if one else 'are'} no longer "
            f"open: another Mover may have chosen {'it' if one else 'them'} first. "
            "Nothing was chosen; choose the rest again as a group or one by one."
        )


@transaction.atomic
def choose_group(mover, user, order_ids):
    """Give every Open Delivery in ``order_ids`` to this Mover, or none.
    Each is chosen by ``open_deliveries.choose``, with its rules and
    notifications. Raises GroupChoiceError naming those no longer open, or
    OrderFlowError (400) when they don't make one group. Choosing a group is
    a New Commitment: NewCommitmentRefused while the Mover's Manager may make
    none (architecture ticket 02)."""
    gate(user, CHOOSE_GROUP)
    ids = sorted(order_ids)
    # Locked in Order number order, so two Movers choosing overlapping
    # groups take turns rather than deadlock.
    list(
        OrderTerms.objects.select_for_update(of=("self",))
        .filter(order_id__in=ids)
        .order_by("order_id")
    )
    # An Order hidden from this Mover by a Block is named as no longer
    # open, as one another Mover took (business blocks ticket 02).
    terms = list(open_deliveries_for(mover).filter(order_id__in=ids))
    found = {item.order_id for item in terms}
    unavailable = [order_id for order_id in ids if order_id not in found]
    if unavailable:
        raise GroupChoiceError(unavailable)
    if not one_group([candidate_for(item) for item in terms]):
        raise OrderFlowError(NOT_ONE_GROUP, status_code=400, field="order_ids")
    chosen_group = uuid.uuid4()
    for order_id in ids:
        try:
            choose(mover, user, order_id, chosen_group=chosen_group)
        except OrderFlowError:
            # Taken meanwhile despite the locks: the whole choice rolls back.
            raise GroupChoiceError([order_id]) from None
    return ids


class ChooseGroupSerializer(serializers.Serializer):
    order_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        min_length=2,
        max_length=MAX_GROUP_SIZE,
    )

    def validate_order_ids(self, order_ids):
        if len(set(order_ids)) != len(order_ids):
            raise serializers.ValidationError("Name each Order once.")
        return order_ids


class ChooseGroupView(MoverView):
    def post(self, request):
        serializer = ChooseGroupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        mover = company_for(request.user)
        try:
            ids = choose_group(
                mover, request.user, serializer.validated_data["order_ids"]
            )
        except GroupChoiceError as error:
            return Response(
                {"detail": error.message, "unavailable_order_ids": error.unavailable},
                status=409,
            )
        except OrderFlowError as error:
            return Response({error.field: [error.message]}, status=error.status_code)
        chosen = deliveries_chosen_by(mover).filter(order_id__in=ids)
        viewer = mover_viewer(mover, request.user)
        return Response(
            {"deliveries": [chosen_delivery_data(item, viewer) for item in chosen]},
            status=201,
        )
