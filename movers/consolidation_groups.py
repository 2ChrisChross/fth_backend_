"""Consolidation Groups of Open Deliveries (capstone ticket 10, ADR 0009).

The system suggests groups; Movers choose. Groups are worked out from the
current Open Deliveries each time they are asked for, never stored, so they
always match what is open. The rule itself is ``movers.consolidation``.
"""

import uuid
from decimal import Decimal

from django.db import transaction
from rest_framework import serializers
from rest_framework.response import Response

from businesses.buyer_record import buyer_record_data, with_buyer_record
from businesses.delivery_fees import business_address, pickup_address
from businesses.models import OrderTerms
from businesses.order_core import OrderFlowError

from .consolidation import (
    Candidate,
    consolidation_groups,
    name_key,
    one_group,
    readiness,
    threshold_for,
)
from .models import Delivery, WeightThreshold
from .open_deliveries import (
    choose,
    chosen_delivery_data,
    deliveries_chosen_by,
    open_deliveries,
    open_delivery_data,
)
from .operations import MoverView, company_for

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
    ``terms`` (all of them by default)."""
    terms = list(with_buyer_record(terms if terms is not None else open_deliveries()))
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


def consolidated_with(terms, counts=None):
    """How many other Orders the Order ``terms`` goes with to the same place:
    its Consolidation Group's other Deliveries while open, or once chosen,
    the others the Mover chose with it and still carries. A count only;
    ``counts`` is consolidated_counts() when a list works it out once."""
    if terms.fulfilment != OrderTerms.Fulfilment.MOVER:
        return 0
    delivery = Delivery.objects.active().filter(order_id=terms.order_id).first()
    if delivery is not None:
        if delivery.chosen_group is None:
            return 0
        together = Delivery.objects.active().filter(chosen_group=delivery.chosen_group)
        return together.exclude(pk=delivery.pk).count()
    if terms.status != OrderTerms.Status.ACCEPTED:
        return 0
    if counts is None:
        counts = consolidated_counts()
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


def group_data(group, members, thresholds):
    pickup_areas = []
    for terms in members:
        area = town(pickup_address(terms.listing))
        if area not in pickup_areas:
            pickup_areas.append(area)
    return {
        "order_ids": group.order_ids,
        "deliveries": [
            open_delivery_data(terms) | {"buyer_record": buyer_record_data(terms)}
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
    } | load_status(group, thresholds)


class ConsolidationGroupsView(MoverView):
    def get(self, request):
        thresholds = weight_thresholds()
        return Response([group_data(*pair, thresholds) for pair in current_groups()])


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
    OrderFlowError (400) when they don't make one group."""
    ids = sorted(order_ids)
    # Locked in Order number order, so two Movers choosing overlapping
    # groups take turns rather than deadlock.
    list(
        OrderTerms.objects.select_for_update(of=("self",))
        .filter(order_id__in=ids)
        .order_by("order_id")
    )
    terms = list(open_deliveries().filter(order_id__in=ids))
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
        return Response(
            {"deliveries": [chosen_delivery_data(item) for item in chosen]},
            status=201,
        )
