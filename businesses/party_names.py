"""How Farm to Home names the parties of an Order (UI refresh ticket 19).

Notifications and the Orders pages talk about people by name, not by role:

- a Farmer is "<first> <last> of <Farm name>" ("Ana Dela Cruz of Dela Cruz
  Farm"), or just the person ("Ana Dela Cruz") where the sentence names the
  Farm anyway;
- a Buyer is their Business name ("Reyes Grocery");
- a Mover is the Mover's name ("Bautista Hauling").

A missing name falls back to the next most specific one (the Farm name for a
Farmer with no first or last name), then to the role word ("the Farmer").
Never a username. The reader is never named: texts written for one party say
"you", and ``OrderNames(terms, viewer)`` gives "you" for the viewer's own
party. Names go only to the parties of that Order.
"""

from functools import cached_property

FARMER, BUYER, MOVER = "farmer", "buyer", "mover"
ROLE_WORDS = {FARMER: "the Farmer", BUYER: "the Buyer", MOVER: "the Mover"}
YOU = "you"


def clean(value):
    return (value or "").strip() or None


def person_name(user):
    """'Ana Dela Cruz', or None without a first or last name."""
    if user is None:
        return None
    return clean(
        " ".join(filter(None, (clean(user.first_name), clean(user.last_name))))
    )


def first_name(user):
    return clean(user.first_name) if user is not None else None


def farmer_name(user, farm_name=None, short=False):
    """'Ana Dela Cruz of Dela Cruz Farm'; with ``short``, 'Ana Dela Cruz'."""
    person, farm = person_name(user), clean(farm_name)
    if person and farm and not short:
        return f"{person} of {farm}"
    return person or farm or ROLE_WORDS[FARMER]


def business_names(buyer_ref):
    """The Buyer's Business names, first Business first. ``buyer_ref`` is a
    user or an OuterRef to one."""
    from .models import BulkBuyer

    return (
        BulkBuyer.objects.filter(user=buyer_ref, date_time_deleted__isnull=True)
        .order_by("business_id")
        .values("business_name")
    )


def business_name(user):
    """The Buyer's Business name, or None."""
    if user is None:
        return None
    return clean(business_names(user).values_list("business_name", flat=True).first())


def with_buyer_name(queryset, buyer_field="order__buyer_id"):
    """Annotate each row with ``buyer_business_name``, its Buyer's Business
    name, in the same query (read it with ``annotated_buyer_name``)."""
    from django.db.models import OuterRef, Subquery

    return queryset.annotate(
        buyer_business_name=Subquery(business_names(OuterRef(buyer_field))[:1])
    )


def annotated_buyer_name(row):
    return clean(getattr(row, "buyer_business_name", None))


def mover_company_name(user):
    """The name of the Mover a Mover Manager runs, or None."""
    if user is None:
        return None
    from movers.models import Mover

    return clean(
        Mover.objects.filter(user=user, date_time_deleted__isnull=True)
        .order_by("pk")
        .values_list("mover_name", flat=True)
        .first()
    )


def first_farm_name(user):
    """The name of the Farmer's first Farm, or None."""
    if user is None:
        return None
    from farmers.models import Farm

    names = Farm.objects.filter(user=user, deleted_at__isnull=True).exclude(
        farm_name__isnull=True
    )
    return clean(names.order_by("pk").values_list("farm_name", flat=True).first())


def account_name(user, default="Someone"):
    """Anyone by the name the others know them by, outside one Order (a
    message's sender): the Business, the Mover, else the person, else their
    Farm; never the username."""
    return (
        business_name(user)
        or mover_company_name(user)
        or person_name(user)
        or first_farm_name(user)
        or default
    )


def cap(text):
    """'the Buyer' at the start of a sentence: 'The Buyer'."""
    return text[:1].upper() + text[1:]


def possessive(name):
    return "your" if name == YOU else f"{name}'s"


class OrderNames:
    """The names of an Order's parties, as ``viewer`` reads them.

    ``terms`` is the Order's OrderTerms. ``mover`` is the Mover carrying it,
    when the caller already has it; otherwise the active Delivery's Mover,
    if any.
    """

    def __init__(self, terms, viewer=None, mover=None):
        self.terms = terms
        self.viewer_id = getattr(viewer, "pk", None)
        self._mover = mover

    def _is_viewer(self, user_id):
        return self.viewer_id is not None and self.viewer_id == user_id

    @cached_property
    def farm_name(self):
        farm = self.terms.crop.farm
        return clean(farm.farm_name) if farm is not None else None

    @cached_property
    def farmer(self):
        """'Ana Dela Cruz of Dela Cruz Farm'."""
        if self._is_viewer(self.terms.farmer_id):
            return YOU
        return farmer_name(self.terms.farmer, self.farm_name)

    @cached_property
    def farmer_person(self):
        """'Ana Dela Cruz', where the Farm is named apart."""
        if self._is_viewer(self.terms.farmer_id):
            return YOU
        return farmer_name(self.terms.farmer, self.farm_name, short=True)

    @cached_property
    def buyer(self):
        """'Reyes Grocery'."""
        buyer = self.terms.order.buyer
        if self._is_viewer(buyer.pk):
            return YOU
        return business_name(buyer) or ROLE_WORDS[BUYER]

    @cached_property
    def carrier_mover(self):
        if self._mover is not None:
            return self._mover
        from movers.models import Delivery

        delivery = (
            Delivery.objects.active()
            .select_related("mover")
            .filter(order_id=self.terms.order_id)
            .first()
        )
        return delivery.mover if delivery else None

    @cached_property
    def mover(self):
        """'Bautista Hauling'."""
        mover = self.carrier_mover
        if mover is not None and self._is_viewer(mover.user_id):
            return YOU
        return (clean(mover.mover_name) if mover else None) or ROLE_WORDS[MOVER]
