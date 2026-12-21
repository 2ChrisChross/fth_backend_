"""The audit entry for an Order that ends early (ticket 37).

Every way a v3 Order ends before it is Completed is audited, whoever or
whatever caused it: Staff (cancelling, closing as Unpaid), the Buyer
(withdrawing, cancelling an unchosen Delivery) or the system (a Buyer Pickup
that lapsed uncollected). v3 moves no money when an Order ends (ADR 0005), so
there is no refund to audit.

The Order lifecycle's ending checklist (``order_flow``, architecture ticket
03) calls it inside the transaction holding the Order's lock, after the
Order Status is set and any Strike given, so the entry and the change commit
together.
"""

from django.db import models

from shared.audit import log_staff_audit_change


class CausedBy(models.TextChoices):
    """What caused a change an audit entry records (``caused_by``, ticket 50).
    The values are what audit rows have always stored."""

    STAFF = "staff", "Staff"
    BUYER = "buyer", "The Buyer"
    SYSTEM = "system", "The system"


def audit_order_ended(
    terms,
    action_type,
    before,
    caused_by,
    staff_user=None,
    request=None,
    now=None,
    **details,
):
    """Audit ``terms`` moving from ``before`` to its new Order Status, at
    ``now`` (the ending's time).

    The entry names the Buyer's Account, says what caused it (``caused_by``,
    a ``CausedBy``; anything else raises ValueError) and, for Staff, which
    Staff member. ``details`` are added to the new values."""
    caused_by = CausedBy(caused_by).value
    return log_staff_audit_change(
        staff_user=staff_user,
        user=terms.order.buyer,
        action_type=action_type,
        target_table="ORDER_TERMS",
        target_id=terms.order_id,
        old_values={"status": before},
        new_values={"status": terms.status, "caused_by": caused_by, **details},
        request=request,
        now=now,
    )
