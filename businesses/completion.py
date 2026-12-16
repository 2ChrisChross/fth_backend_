"""Completion (tickets 22, 39-41).

Every v3 Order is paid on receipt (ADR 0005): a delivered Order completes
when the Buyer's Payment clears after it Arrived (ticket 40), and a Buyer
Pickup when it clears after the Farmer marks it Picked Up (ticket 39). On
Completed, the Delivery Fee Payout goes to whoever carried the Order: the
Mover, or the Farmer. Paying is the Buyer's only confirmation: there is no
separate confirm step and nothing completes by itself (ticket 41).

A reported problem pauses the Payment: the Order waits on the Staff dashboard
until Staff complete it (with no Payment, so nobody is paid) or cancel it.
"""

from django.db import transaction
from django.utils import timezone

from movers.models import Delivery
from payments.payouts import schedule_delivery_fee_payout
from shared.audit import log_staff_audit_change
from shared.notifications import Kind

from .models import OrderStatusChange, OrderTerms
from .order_flow import (
    REPORT_WINDOW,
    OrderFlowError,
    _notify,
    crop_label,
    locked_terms,
    payment_total,
    record,
)

Status = OrderTerms.Status
Role = OrderStatusChange.Role
Fulfilment = OrderTerms.Fulfilment


def who_carried(terms):
    """The user who carried the Order and earns its Delivery Fee, or None."""
    if terms.fulfilment == Fulfilment.FARMER_DELIVERS:
        return terms.farmer
    if terms.fulfilment == Fulfilment.MOVER:
        delivery = (
            Delivery.objects.select_related("mover__user")
            .filter(order_id=terms.order_id, released_at__isnull=True)
            .first()
        )
        return delivery.mover.user if delivery else None
    return None


def complete(terms, by, role, note="", paid=True):
    """Make a locked Order Completed and pay whoever carried it, if the Buyer
    paid (ADR 0005: Payouts come only from what the Buyer paid). Call in a
    transaction."""
    record(terms, Status.COMPLETED, by, role, note)
    terms.completed_at = timezone.now()
    terms.save(update_fields=["status", "completed_at"])
    carried_by = who_carried(terms)
    if paid:
        schedule_delivery_fee_payout(terms, carried_by)
    title = f"Order #{terms.order_id} completed"
    body = f"The order of {terms.quantity_kg} kg of {crop_label(terms)} is complete."
    recipients = [terms.order.buyer, terms.farmer]
    if carried_by is not None and carried_by.pk != terms.farmer_id:
        recipients.append(carried_by)
    for user in recipients:
        _notify(user, Kind.ORDER_COMPLETED, title, body, terms)
    return terms


@transaction.atomic
def report_problem(buyer, order_id, note):
    """The Buyer reports a problem within 24 hours of arrival instead of
    paying. The Order stays Arrived and goes to Staff."""
    terms = locked_terms(order_id, order__buyer=buyer)
    if terms.status != Status.ARRIVED:
        raise OrderFlowError("You can only report a problem with an Arrived Order.")
    if terms.problem_reported_at:
        raise OrderFlowError("A problem was already reported for this Order.")
    if timezone.now() > terms.arrived_at + REPORT_WINDOW:
        raise OrderFlowError("The 24 hours to report a problem have passed.")
    terms.problem_reported_at = timezone.now()
    terms.problem_note = note
    terms.save(update_fields=["problem_reported_at", "problem_note"])
    title = f"Problem reported on Order #{terms.order_id}"
    body = (
        "The Buyer reported a problem with this delivery. Farm to Home Staff "
        "will review it."
    )
    recipients = [terms.farmer]
    carried_by = who_carried(terms)
    if carried_by is not None and carried_by.pk != terms.farmer_id:
        recipients.append(carried_by)
    for user in recipients:
        _notify(user, Kind.ORDER_PROBLEM, title, body, terms)
    return terms


@transaction.atomic
def collect_buyer_pickup(farmer, order_id):
    """The Buyer collected a Buyer Pickup Order, as the Farmer marks it.

    Paid on receipt (ticket 39, ADR 0005): an Accepted Order becomes Picked
    Up and its Payment is requested; it completes when the Payment clears.
    """
    terms = locked_terms(order_id, farmer=farmer, fulfilment=Fulfilment.BUYER_PICKUP)
    if terms.status != Status.ACCEPTED:
        raise OrderFlowError("Only an Accepted Buyer Pickup can be marked Picked Up.")
    record(terms, Status.PICKED_UP, farmer, Role.FARMER, "Collected by the Buyer")
    terms.picked_up_at = terms.payment_requested_at = timezone.now()
    terms.save(update_fields=["status", "picked_up_at", "payment_requested_at"])
    _notify(
        terms.order.buyer,
        Kind.ORDER_PAYMENT_REQUESTED,
        f"Pay for Order #{terms.order_id}",
        f"You collected {terms.quantity_kg} kg of {crop_label(terms)}. "
        f"Pay ₱{payment_total(terms)} with GCash from your Orders.",
        terms,
    )
    return terms


@transaction.atomic
def staff_complete(order_id, staff_user, note="", request=None):
    """Staff close a reported problem in favour of whoever carried the Order."""
    terms = locked_terms(order_id)
    if terms.status != Status.ARRIVED or not terms.problem_reported_at:
        raise OrderFlowError("Only an Arrived Order with a reported problem.")
    log_staff_audit_change(
        staff_user=staff_user,
        user=terms.order.buyer,
        action_type="ORDER_COMPLETED_BY_STAFF",
        target_table="ORDER_TERMS",
        target_id=terms.order_id,
        old_values={"status": terms.status, "problem_note": terms.problem_note},
        new_values={"status": Status.COMPLETED, "note": note},
        request=request,
    )
    # Staff are dashboard accounts, not marketplace users: the audit log
    # records who; the Order history records the role. The Buyer reported a
    # problem instead of paying, so nobody is paid out (ticket 44 settles it).
    return complete(terms, None, Role.STAFF, note or "Completed by Staff", paid=False)
