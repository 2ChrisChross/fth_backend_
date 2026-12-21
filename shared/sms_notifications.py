"""SMS notifications (capstone ticket 15, ADR 0008).

``SmsChannel`` is a notification channel (``NOTIFICATION_CHANNELS``): after
the event commits, it texts the Account's verified phone when the Account
turned SMS on and chose that notification kind. An Order notice hands its
Text over with the notification: a catalogue message (``shared/
sms_catalogue.py``) and values worked out at the moment of the event
(``businesses/order_notices.py``, architecture ticket 06), so nothing here
reads the Order. A Payout, a decided crop type and a missing map pin are
texted as the catalogue message named after the kind. Notifications with no
Text are never texted. The message comes in the Account's SMS language. Like
every channel, a failure is logged by ``shared.notifications.deliver`` and
never breaks the request.
"""

from dataclasses import dataclass
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.utils import timezone

from .models import PhoneNumber, SmsSetting
from .notifications import Kind
from .registration import resolve_enum_order_id
from .sms import send_message
from .sms_catalogue import DEFAULT_LANGUAGE

FARMER, BUYER, MOVER = "Farmer", "Bulk_Buyer", "Mover_Manager"


@dataclass(frozen=True)
class SmsKind:
    label: str
    roles: tuple
    # The roles that have it on by default.
    defaults: tuple = ()

    def is_default(self, role):
        return role in self.defaults


# What each role may have texted, and what is on by default. An SMS-only
# Account (capstone ticket 27) has every kind of its role on by default.
# Which Order events are texted under each kind, to whom and in which words
# is the Order notices' table (businesses/order_notices.py).
SMS_KINDS = {
    Kind.ORDER_PROPOSED: SmsKind("A Buyer proposes an Order", (FARMER,), (FARMER,)),
    Kind.ORDER_ACCEPTED: SmsKind("The Farmer accepts your Order", (BUYER,), (BUYER,)),
    Kind.ORDER_DECLINED: SmsKind("The Farmer declines your Order", (BUYER,)),
    # Architecture ticket 06: off for app users; SMS-only Farmers have it.
    Kind.PREORDER_SHORT: SmsKind(
        "A harvest is short of its Preorders", (FARMER, BUYER)
    ),
    Kind.ORDER_WITHDRAWN: SmsKind("The Buyer withdraws an Order", (FARMER, MOVER)),
    Kind.ORDER_CANCELLED: SmsKind("An Order is cancelled", (FARMER, BUYER, MOVER)),
    # Architecture ticket 06: off for app users; SMS-only Farmers have it.
    Kind.ORDER_LAPSED: SmsKind(
        "A Buyer Pickup was not collected and lapsed", (FARMER, BUYER)
    ),
    Kind.DELIVERY_CHOSEN: SmsKind("A Mover chooses the Delivery", (FARMER, BUYER)),
    # Architecture ticket 06: off for app users; SMS-only Farmers have it.
    Kind.DELIVERY_RELEASED: SmsKind("A Mover gives the Delivery back", (FARMER, BUYER)),
    # Architecture ticket 06: on by default for Buyers, who have 2 days to
    # answer; off for Farmers with the app.
    Kind.DELIVERY_UNCHOSEN: SmsKind(
        "No Mover chose the Delivery", (FARMER, BUYER), (BUYER,)
    ),
    # Farmers hear of it when a Mover picked it up (ticket 27).
    Kind.ORDER_PICKED_UP: SmsKind("Your Order is picked up", (FARMER, BUYER), (BUYER,)),
    Kind.ORDER_PAYMENT_REQUESTED: SmsKind(
        "Your Order arrived or was collected: pay for it", (BUYER,), (BUYER,)
    ),
    # Architecture ticket 06: off for app users; SMS-only Farmers have them.
    Kind.ORDER_PROBLEM: SmsKind("The Buyer reports a Problem", (FARMER, MOVER)),
    Kind.ORDER_PROBLEM_SETTLED: SmsKind(
        "Staff settle a reported Problem", (FARMER, BUYER, MOVER)
    ),
    Kind.ORDER_UNPAID: SmsKind("An Order is closed as Unpaid", (FARMER, BUYER, MOVER)),
    Kind.ORDER_COMPLETED: SmsKind("An Order is complete", (FARMER, BUYER, MOVER)),
    # Off for Farmers with the app; SMS-only Farmers have it (ticket 28).
    Kind.ORDER_SHARED_PICKUP_SUGGESTED: SmsKind(
        "Nearby Farms ship the same way: share the pickup?", (FARMER,)
    ),
    # Capstone ticket 37: on by default for Farmers, so SMS-only Farmers get it;
    # Buyers and Movers are asked in the app.
    Kind.ORDER_RATE_REQUESTED: SmsKind(
        "Rate an Order once it is complete", (FARMER,), (FARMER,)
    ),
    # Capstone ticket 40: the day-3 reminder, on by default like the ask.
    Kind.RATING_DUE: SmsKind("Reminder: an Order still to rate", (FARMER,), (FARMER,)),
    Kind.PAYOUT_SENT: SmsKind("A Payout is sent", (FARMER, MOVER), (FARMER, MOVER)),
    # Capstone ticket 43: off for Farmers with the app (they see it there);
    # SMS-only Farmers have every kind on.
    Kind.CROP_TYPE_APPROVED: SmsKind(
        "Staff approve a crop type you proposed", (FARMER,)
    ),
    Kind.CROP_TYPE_REJECTED: SmsKind(
        "Staff reject a crop type you proposed", (FARMER,)
    ),
    Kind.CROP_TYPE_MATCHED: SmsKind(
        "Staff match a crop type you proposed to another", (FARMER,)
    ),
    # Capstone ticket 48: off for Farmers with the app (they see it there);
    # SMS-only Farmers have every kind on. Texted only for a Farm's pin.
    Kind.MAP_PIN_MISSING: SmsKind("A Farm still needs its map pin", (FARMER,)),
}

CROP_TYPE_KINDS = (
    Kind.CROP_TYPE_APPROVED,
    Kind.CROP_TYPE_REJECTED,
    Kind.CROP_TYPE_MATCHED,
)


def role_name(user):
    for name in (FARMER, BUYER, MOVER):
        if user.role is not None and user.role == resolve_enum_order_id("role", name):
            return name
    return None


def kinds_for(user):
    """The kinds this Account's role may have texted, in display order."""
    role = role_name(user)
    return [kind for kind, sms in SMS_KINDS.items() if role in sms.roles]


def default_kinds(user, sms_only=False):
    """The kinds texted until the Account chooses its own. An SMS-only
    Account (a Farmer with no app, ticket 19) gets every kind of its role,
    because texts are the only way it hears of its Orders (ticket 27)."""
    if sms_only:
        return kinds_for(user)
    role = role_name(user)
    return [kind for kind in kinds_for(user) if SMS_KINDS[kind].is_default(role)]


def sms_setting(user):
    """The Account's SmsSetting; unsaved defaults (off) if it has none."""
    setting = SmsSetting.objects.filter(user=user).first()
    return setting or SmsSetting(user=user, enabled=False, language=DEFAULT_LANGUAGE)


def chosen_kinds(setting):
    if setting.kinds is None:
        return default_kinds(setting.user, setting.sms_only)
    return list(setting.kinds)


def verified_phone(user):
    """The Account's phone, if the Account is Verified and so is the phone."""
    if user.is_verified != 1 or user.deleted_at is not None:
        return None
    phone = (
        PhoneNumber.objects.filter(user=user, is_verified=1)
        .exclude(mobile_number__isnull=True)
        .exclude(mobile_number="")
        .order_by("phone_id")
        .first()
    )
    return phone.mobile_number if phone else None


def weight(value):
    """20.50 -> '20.5', 20.00 -> '20'."""
    text = format(Decimal(value), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def money(value):
    return f"{Decimal(value):,.2f}"


def crop_type_values(notification):
    """A decided Proposed Crop Type's values (ticket 43), or None."""
    from farmers.models import CropType

    data = notification.data or {}
    crop_type = (
        CropType.objects.select_related("matched_to")
        .filter(pk=data.get("crop_type_id"), proposed_by=notification.user)
        .first()
    )
    if crop_type is None:
        return None
    matched = crop_type.matched_to
    return {
        "crop": crop_type.proposed_name or crop_type.crop_name or "",
        "name": (matched.crop_name if matched else crop_type.crop_name) or "",
        # The text adds its own full stop.
        "reason": crop_type.rejection_reason.rstrip(" ."),
    }


def message_values(notification):
    """The values of the catalogue message named after a notification kind
    that is not an Order notice (a Payout, a crop type, a map pin), or
    None. Order notices hand their Text over (``notify(text=...)``)."""
    data = notification.data or {}
    if notification.kind in CROP_TYPE_KINDS:
        return crop_type_values(notification)
    if notification.kind == Kind.MAP_PIN_MISSING:
        farms = [
            item["label"] for item in data.get("needed", []) if item["kind"] == "farm"
        ]
        return {"farm": ", ".join(farms)} if farms else None
    if notification.kind == Kind.PAYOUT_SENT:
        from payments.models import Payout

        payout = Payout.objects.filter(
            pk=data.get("payout_id"), recipient=notification.user
        ).first()
        if payout is None:
            return None
        return {"order": payout.order_id, "amount": money(payout.amount)}
    return None


def manila_today():
    return timezone.localdate(timezone.now(), ZoneInfo("Asia/Manila"))


def claim_rating_text(user, day):
    """True, and ``day`` marked, if ``user`` has had no Ratings Due Text on
    Manila ``day`` yet: at most one a day (capstone ticket 41), whether it is
    the day-3 ``rating.due`` or the text a day to SMS-only Farmers. One
    update, so two senders at once never both get True."""
    claimed = (
        SmsSetting.objects.filter(user=user)
        .exclude(rating_texted_on=day)
        .update(rating_texted_on=day)
    )
    return claimed == 1


class SmsChannel:
    """Texts the notification kinds an Account chose to its verified phone."""

    def send(self, notification, email):
        if notification.kind not in SMS_KINDS:
            return
        user = notification.user
        setting = sms_setting(user)
        if not setting.enabled or notification.kind not in chosen_kinds(setting):
            return
        phone = verified_phone(user)
        if phone is None:
            return
        text = getattr(notification, "text", None)
        if text is not None:
            message_id, values = text
        else:
            message_id, values = notification.kind, message_values(notification)
        if values is None:
            return
        if notification.kind == Kind.RATING_DUE and not claim_rating_text(
            user, manila_today()
        ):
            return
        send_message(phone, message_id, setting.language, user=user, **values)
