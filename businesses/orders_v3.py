"""Buyer side of the v3 Order flow (ticket 09): propose, list, withdraw.

v1 (orders/) and v2 (v2/orders/) keep their old behaviour; v3 Orders only
appear here and in the Farmer's v3 list.
"""

from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from farmers.freshness import crop_freshness
from farmers.produce_categories import active_choices
from farmers.regional_calendar import season_for_harvest
from payments.service import live_payment, live_payments, payment_data
from shared.pagination import paginated_response
from shared.registration import resolve_enum_order_id

from . import listing_filters
from .arrival_photos import photo_url_response
from .commerce import BuyerView, listing_data
from .delivery_fees import ATTRIBUTION, DeliveryFeeError, area, pickup_address, quote
from .models import OrderTerms
from .new_commitment_api import refusal_body, refusal_status
from .new_commitments import RATINGS_DUE, NewCommitmentRefused
from .order_core import OrderFlowError, money
from .order_flow import (
    DELIVERY,
    DELIVERY_CHOICES,
    TERMS_RELATED,
    UNCHOSEN_CHOICES,
    Carriers,
    choose_after_unchosen,
    fulfilment_for,
    is_preorder_listing,
    orderable_listings,
    preorder_room,
    propose,
    terms_data,
    withdraw,
)
from .order_policy import BUYER, Viewer, available_actions, facts_by_order, facts_for
from .problems import report_problem
from .ratings import summaries
from .ratings import summary_of_user_id as rating_summary_of

BUYER_VIEWER = Viewer(BUYER)


class ProposeOrderSerializer(serializers.Serializer):
    listing_id = serializers.IntegerField(min_value=1)
    quantity_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    agreed_price_per_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.00")
    )
    idempotency_key = serializers.UUIDField()
    # Delivery: the Farmer carries it if the Listing says so, else a Mover.
    delivery_choice = serializers.ChoiceField(
        choices=DELIVERY_CHOICES, default=DELIVERY
    )


def flow_error_body(error):
    """An OrderFlowError, or a New Commitment's refusal, as POST v3/orders/
    answers it, for one item."""
    if isinstance(error, NewCommitmentRefused):
        return refusal_body(error)
    body = {error.field: [error.message]} if error.field else {"detail": error.message}
    if error.code:
        # Beside the field, never in its list, as the Trip refusals do
        # (mobile-app-asks ticket 04); portal.flatten leaves it out.
        body["code"] = error.code
    return body


def flow_error_status(error):
    if isinstance(error, NewCommitmentRefused):
        return refusal_status(error)
    return error.status_code


def flow_error_response(error):
    return Response(flow_error_body(error), status=error.status_code)


def buyer_terms(user):
    return (
        OrderTerms.objects.filter(order__buyer=user, order__deleted_at__isnull=True)
        .select_related(*TERMS_RELATED)
        .prefetch_related("order__status_changes")
    )


def buyer_order_data(
    terms, consolidated=None, facts=None, now=None, carriers=None, payments=None
):
    """terms_data plus the Buyer's Available Actions (``actions``,
    architecture ticket 01), their current Payment (ticket 17), and how many
    other Orders it is consolidated with (capstone ticket 10). When a list
    works them out once: ``consolidated`` is its Consolidated, ``facts`` the
    Order's policy Facts, ``carriers`` its Carriers and ``payments`` its
    live_payments() (performance ticket 05).

    The older hints stay for the mobile app (add-only) and come from the
    same rules: until when withdrawing is free of a Strike (ticket 42), and
    whether and until when the unchosen-Delivery choice is open (ticket 23).
    """
    from movers.consolidation_groups import consolidated_with

    now = now or timezone.now()
    facts = facts if facts is not None else facts_for(terms)
    actions = {
        item.action: item for item in available_actions(terms, BUYER_VIEWER, now, facts)
    }
    data = terms_data(terms, carriers)
    data["consolidated_with"] = consolidated_with(terms, consolidated)
    data["actions"] = [item.data() for item in actions.values()]
    withdraw = actions.get("withdraw")
    data["withdraw_free_until"] = (
        withdraw.deadline.at if withdraw and withdraw.deadline else None
    )
    choice = actions.get("unchosen_choice")
    data["unchosen_choice_open"] = choice is not None
    data["unchosen_choice_until"] = choice.deadline.at if choice else None
    payment = (
        payments.get(terms.order_id)
        if payments is not None
        else live_payment(terms.order_id)
    )
    return data | {"payment": payment_data(payment)}


def buyer_orders_data(page, now=None):
    """buyer_order_data for a list, looking up the policy Facts, the Movers,
    the Payments and what consolidated_with reads once (performance ticket
    05); the Open Deliveries' groups only if an Order on it is still open."""
    from movers.consolidation_groups import Consolidated

    order_ids = [item.order_id for item in page]
    facts = facts_by_order(order_ids)
    carriers = Carriers(page)
    consolidated = Consolidated(carriers)
    payments = live_payments(order_ids) if order_ids else {}
    now = now or timezone.now()
    return [
        buyer_order_data(
            item, consolidated, facts[item.order_id], now, carriers, payments
        )
        for item in page
    ]


def buyer_orders_by_id(user, order_ids):
    """The Buyer's own v3 Orders among ``order_ids``, as buyer_order_data,
    for their notifications (UI refresh ticket 19)."""
    terms = list(buyer_terms(user).filter(order_id__in=order_ids))
    return {
        item.order_id: item_data
        for item, item_data in zip(terms, buyer_orders_data(terms))
    }


def listing_farmer_id(listing):
    farm = listing.crop.farm
    return farm.user_id if farm is not None else None


def listing_v3_data(listing, farmer_role, ratings=None):
    """The v1 listing fields plus what a v3 Buyer needs to order.
    ``ratings`` is ``ratings.summaries()`` when a list works them out once."""
    data = listing_data(listing, farmer_role)
    calendar = listing.calendar
    crop_type = listing.crop.crop_type
    preorder = is_preorder_listing(listing)
    data.update(
        {
            # What the browse filters take (capstone ticket 06).
            "crop_type_id": listing.crop.crop_type_id,
            "category": crop_type.category_id if crop_type else None,
            "category_name": crop_type.category.name
            if crop_type and crop_type.category_id
            else None,
            "is_preorder": preorder,
            "farmer_delivers": listing.farmer_delivers,
            "expected_quantity_kg": calendar.expected_quantity_kg,
            "preorder_available_kg": preorder_room(listing) if preorder else None,
            "harvesting_start": calendar.harvesting_start,
            "harvesting_end": calendar.harvesting_end,
            # Where the produce is collected, without the street (ticket 08).
            "farm_area": area(pickup_address(listing)),
            # An estimate from the harvest and the shelf life (ticket 01).
            "freshness": crop_freshness(listing.crop),
            # A Preorder's typical season, for planning only (ticket 08).
            "regional_season": season_for_harvest(
                listing.crop.crop_type, calendar.harvesting_start
            )
            if preorder
            else None,
            # The Farmer's average from 3 revealed Ratings, else None
            # (capstone ticket 37).
            "farmer_rating": ratings.get(listing_farmer_id(listing))
            if ratings is not None
            else rating_summary_of(listing_farmer_id(listing)),
        }
    )
    return data


def listings_v3_data(page, farmer_role):
    ratings = summaries([listing_farmer_id(item) for item in page])
    return [listing_v3_data(item, farmer_role, ratings) for item in page]


class QuoteSerializer(serializers.Serializer):
    quantity_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    agreed_price_per_kg = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.00"), required=False
    )
    delivery_choice = serializers.ChoiceField(
        choices=DELIVERY_CHOICES, default=DELIVERY
    )


class ListingQuoteV3View(BuyerView):
    """The full total for a quantity before proposing (ticket 15): produce at
    the Agreed Price (the Listing price if none given) plus the Delivery Fee."""

    def get(self, request, listing_id):
        serializer = QuoteSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        listing = get_object_or_404(
            orderable_listings(buyer=request.user), pk=listing_id
        )
        price = data.get("agreed_price_per_kg", listing.listing_price_per_kg)
        fulfilment = fulfilment_for(listing, data["delivery_choice"])
        try:
            fee = quote(
                listing,
                request.user,
                data["quantity_kg"],
                delivered=fulfilment.delivered,
            )
        except DeliveryFeeError as error:
            body = {"detail": error.message}
            if error.code:
                body["code"] = error.code  # mobile-app-asks ticket 04
            return Response(body, status=error.status_code)
        produce = money(data["quantity_kg"] * price)
        return Response(
            {
                "listing_id": listing.pk,
                "quantity_kg": data["quantity_kg"],
                "agreed_price_per_kg": price,
                "fulfilment": fulfilment,
                "produce_total": produce,
                "distance_km": fee["distance_km"],
                "travel_minutes": fee["travel_minutes"],
                "delivery_fee": fee["delivery_fee"],
                "total": produce + fee["delivery_fee"],
                "route_attribution": ATTRIBUTION
                if fee["distance_km"] is not None
                else None,
            }
        )


class ListingsV3View(BuyerView):
    """Listings orderable in v3, including Preorder Listings (ticket 11)."""

    def get(self, request):
        filters = listing_filters.clean(request.query_params)
        farmer_role = resolve_enum_order_id("role", "Farmer")
        return paginated_response(
            request,
            listing_filters.arranged(
                orderable_listings(buyer=request.user).select_related(
                    "crop__crop_type__category"
                ),
                filters,
            ),
            lambda page: listings_v3_data(page, farmer_role),
        )


class ProduceCategoriesV3View(BuyerView):
    """Every active Produce Category, by name, for the browse filter's
    ``category`` (capstone ticket 25)."""

    def get(self, request):
        return Response(
            [{"category": key, "category_name": name} for key, name in active_choices()]
        )


class OrdersV3View(BuyerView):
    """Proposing is a New Commitment: ``propose`` asks the gate, and its
    refusal is answered by ``new_commitment_api`` (architecture ticket 02)."""

    def get(self, request):
        terms = buyer_terms(request.user)
        status = request.query_params.get("status")
        if status:
            terms = terms.filter(status=status)
        return paginated_response(
            request,
            terms.order_by("-order_id"),
            lambda page: buyer_orders_data(page),
        )

    def post(self, request):
        serializer = ProposeOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            terms, created = propose(
                request.user,
                data["listing_id"],
                data["quantity_kg"],
                data["agreed_price_per_kg"],
                data["idempotency_key"],
                data["delivery_choice"],
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        terms = buyer_terms(request.user).get(pk=terms.pk)
        return Response(terms_data(terms), status=201 if created else 200)


# A basket of Listings proposed together (capstone ticket 07).
MAX_BATCH_ITEMS = 20


class ProposeBatchSerializer(serializers.Serializer):
    items = ProposeOrderSerializer(
        many=True, allow_empty=False, max_length=MAX_BATCH_ITEMS
    )

    def validate_items(self, items):
        keys = [item["idempotency_key"] for item in items]
        if len(set(keys)) != len(keys):
            raise serializers.ValidationError("Give each item its own idempotency_key.")
        return items


class OrdersV3BatchView(BuyerView):
    """POST {items: [<the body of POST v3/orders/>, ...]}: one Order per item,
    possibly from different Farms, in one transaction (capstone ticket 07).

    Each item is proposed exactly as a single proposal (same checks, own
    idempotency key, the New Commitment gate); if any item fails, nothing is
    kept and every item's error is reported in its place. Ratings Due refuses
    the whole batch as one proposal (403 ``ratings_pending``); an overdue
    Payment or an Unpaid block is reported on each item it stops, with its
    ``code``. Each Order then goes its own way: each Farmer accepts or
    declines their own."""

    def post(self, request):
        serializer = ProposeBatchSerializer(data=request.data)
        if not serializer.is_valid():
            errors = dict(serializer.errors)
            # DRF keys item errors by index; answer one entry per item, in
            # place, as the items' own checks are answered below.
            if isinstance(errors.get("items"), dict):
                errors["items"] = [
                    errors["items"].get(index, {})
                    for index in range(len(request.data["items"]))
                ]
            return Response(errors, status=400)
        items = serializer.validated_data["items"]
        proposed, errors, created_any = [], [], False
        with transaction.atomic():
            for item in items:
                try:
                    terms, created = propose(
                        request.user,
                        item["listing_id"],
                        item["quantity_kg"],
                        item["agreed_price_per_kg"],
                        item["idempotency_key"],
                        item["delivery_choice"],
                    )
                except NewCommitmentRefused as refused:
                    if refused.code == RATINGS_DUE:
                        raise  # answered as for a single proposal
                    errors.append(refused)
                    continue
                except OrderFlowError as error:
                    errors.append(error)
                    continue
                errors.append(None)
                proposed.append(terms.pk)
                created_any = created_any or created
            failed = [error for error in errors if error is not None]
            if failed:
                # All or nothing: the Orders, their request keys and the
                # Farmers' notifications (sent on commit) all go.
                transaction.set_rollback(True)
        if failed:
            messages = {error.message for error in failed}
            everyone = len(failed) == len(items) and len(messages) == 1
            detail = (
                failed[0].message
                if everyone
                else "No Order was proposed. Fix the items marked and send them again."
            )
            # The failed items' own status when they share one (409 for the
            # blocks, 503 when road distance is unavailable), else 400.
            statuses = {flow_error_status(error) for error in failed}
            status = statuses.pop() if len(statuses) == 1 else 400
            body = {"detail": detail}
            codes = {getattr(error, "code", None) for error in failed}
            if everyone and len(codes) == 1 and None not in codes:
                body["code"] = codes.pop()  # the block that stopped them all
            body["items"] = [flow_error_body(e) if e else {} for e in errors]
            return Response(body, status=status)
        found = buyer_terms(request.user).in_bulk(proposed)
        orders = [terms_data(found[pk]) for pk in proposed]
        return Response(
            {"orders": orders, "total": money(sum(o["total"] for o in orders))},
            status=201 if created_any else 200,
        )


class OrderV3DetailView(BuyerView):
    def get(self, request, order_id):
        terms = get_object_or_404(buyer_terms(request.user), order_id=order_id)
        return Response(buyer_order_data(terms))


class OrderV3WithdrawView(BuyerView):
    def post(self, request, order_id):
        try:
            strike = withdraw(request.user, order_id, request=request)
        except OrderFlowError as error:
            return flow_error_response(error)
        terms = buyer_terms(request.user).get(order_id=order_id)
        return Response({**terms_data(terms), "strike": strike is not None})


class OrderV3ArrivalPhotoView(BuyerView):
    """GET a short-lived link to the photo taken when the Order arrived."""

    def get(self, request, order_id):
        terms = get_object_or_404(buyer_terms(request.user), order_id=order_id)
        return photo_url_response(terms)


class ReportProblemSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=OrderTerms.Problem.choices)
    note = serializers.CharField(max_length=1000)


class OrderV3ReportProblemView(BuyerView):
    """POST {kind, note}: report short, damaged or wrong produce instead of
    paying, within the 24 hours to pay (ticket 44)."""

    def post(self, request, order_id):
        serializer = ReportProblemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            report_problem(
                request.user,
                order_id,
                serializer.validated_data["kind"],
                serializer.validated_data["note"],
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        terms = buyer_terms(request.user).get(order_id=order_id)
        return Response(buyer_order_data(terms))


class UnchosenChoiceSerializer(serializers.Serializer):
    choice = serializers.ChoiceField(choices=UNCHOSEN_CHOICES)


class OrderV3UnchosenChoiceView(BuyerView):
    """POST {choice}: no Mover chose the Delivery by its Pickup Date, so the
    Buyer cancels it ("cancel": free, no Strike) or collects it with no
    Delivery Fee ("buyer_pickup"). Nothing has been paid yet (ADR 0005), so
    neither moves money (ticket 45)."""

    def post(self, request, order_id):
        serializer = UnchosenChoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            choose_after_unchosen(
                request.user,
                order_id,
                serializer.validated_data["choice"],
                request=request,
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        terms = buyer_terms(request.user).get(order_id=order_id)
        return Response(buyer_order_data(terms))
