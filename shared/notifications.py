"""Notifications for farmers, buyers and movers managers.

Call ``notify(user, kind, title, body, data, email=...)`` inside the
transaction that makes the change. It stores an in-app ``Notification``
row right away (so it commits or rolls back with the event), and after
commit hands it to each channel in ``settings.NOTIFICATION_CHANNELS``.

A channel is any class with ``send(notification, email: bool)``. Channel
failures are logged and never break the request. To add SMS or push,
write a channel class (see ``LogChannel``) and add its dotted path to the
``NOTIFICATION_CHANNELS`` environment variable.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils.module_loading import import_string

from .models import EmailAddress, Notification

logger = logging.getLogger(__name__)


def email_staff(subject, body, failure_message):
    """Email ``settings.STAFF_ALERT_EMAILS``, if any are set. A failure is
    logged with ``failure_message`` and never breaks the caller."""
    recipients = getattr(settings, "STAFF_ALERT_EMAILS", [])
    if not recipients:
        return
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, recipients)
    except Exception:
        logger.exception(failure_message)


class Kind:
    ACCOUNT_APPROVED = "account.approved"
    ACCOUNT_REJECTED = "account.rejected"
    ACCOUNT_VERIFIED = "account.verified"
    DOCUMENTS_REQUESTED = "documents.requested"
    ORDER_PLACED = "order.placed"
    ORDER_CANCELLED = "order.cancelled"
    ORDER_PROPOSED = "order.proposed"
    ORDER_ACCEPTED = "order.accepted"
    ORDER_DECLINED = "order.declined"
    ORDER_WITHDRAWN = "order.withdrawn"
    ORDER_LAPSED = "order.lapsed"
    ORDER_PAYMENT_REQUESTED = "order.payment_requested"
    ORDER_PAYMENT_REMINDER = "order.payment_reminder"
    ORDER_PAYMENT_OVERDUE = "order.payment_overdue"
    ORDER_UNPAID = "order.unpaid"
    ORDER_PICKED_UP = "order.picked_up"
    ORDER_PROBLEM = "order.problem"
    ORDER_PROBLEM_SETTLED = "order.problem_settled"
    ORDER_COMPLETED = "order.completed"
    # Nearby Farms ship the same way: say yes to Shared pickup? Once per
    # Order (capstone ticket 28, farmers/shared_pickup.py).
    ORDER_SHARED_PICKUP_SUGGESTED = "order.shared_pickup_suggested"
    # Rate the other parties of a Completed Order (capstone ticket 37).
    ORDER_RATE_REQUESTED = "order.rate_requested"
    # Day 3 with a Rating still to give: rate or skip (capstone ticket 40).
    RATING_DUE = "rating.due"
    DELIVERY_ASSIGNED = "delivery.assigned"
    DELIVERY_CHOSEN = "delivery.chosen"
    DELIVERY_RELEASED = "delivery.released"
    DELIVERY_UNCHOSEN = "delivery.unchosen"
    # A Consolidation Group reached its weight threshold (capstone ticket 11).
    LOAD_READY = "load.ready"
    TRIP_PLANNED = "trip.planned"
    TRIP_IN_TRANSIT = "trip.in_transit"
    TRIP_COMPLETED = "trip.completed"
    MESSAGE_RECEIVED = "message.received"
    PAYOUT_NEEDS_NUMBER = "payout.needs_number"
    PAYOUT_SENT = "payout.sent"
    PAYOUT_NUMBER_REQUESTED = "payout_number.requested"
    PAYOUT_NUMBER_APPROVED = "payout_number.approved"
    PAYOUT_NUMBER_REJECTED = "payout_number.rejected"
    PREORDER_SHORT = "preorder.short"
    STRIKE_REVIEWED = "strike.reviewed"
    # Staff recorded a Mover's no-show Strike (architecture ticket 07).
    STRIKE_RECORDED = "strike.recorded"
    # Staff did not show a Rating comment; a Rating Review was decided
    # (capstone ticket 39, businesses/rating_moderation.py).
    RATING_COMMENT_NOT_SHOWN = "rating.comment_not_shown"
    RATING_REVIEWED = "rating.reviewed"
    # Staff decided a Proposed Crop Type (capstone ticket 43,
    # farmers/crop_type_proposals.py).
    CROP_TYPE_APPROVED = "crop_type.approved"
    CROP_TYPE_REJECTED = "crop_type.rejected"
    CROP_TYPE_MATCHED = "crop_type.matched"
    # An Account Verified with a map pin still to add (capstone ticket 48,
    # shared/map_pins.py). Once per Account.
    MAP_PIN_MISSING = "map_pin.missing"


def notify(user, kind, title, body="", data=None, email=False, text=None):
    """Create an in-app notification and schedule external delivery.

    ``email=True`` also emails the user's addresses (when they have any);
    use it for events the user may not see in the app, such as review
    decisions. ``text`` is the Text the SMS channel may send for it: an SMS
    catalogue id and its values, worked out now (an Order notice hands them
    over, architecture ticket 06); it is kept on the notification for the
    channels, not stored. Returns the Notification, or None if ``user`` is
    None.
    """
    if user is None:
        return None
    notification = Notification.objects.create(
        user=user, kind=kind, title=title[:200], body=body, data=data or {}
    )
    notification.text = text
    transaction.on_commit(lambda: deliver(notification, email))
    return notification


def deliver(notification, email):
    for path in settings.NOTIFICATION_CHANNELS:
        try:
            import_string(path)().send(notification, email)
        except Exception:
            logger.exception(
                "Notification channel %s failed for notification %s",
                path,
                notification.pk,
            )


def email_addresses(user):
    addresses = list(
        EmailAddress.objects.filter(user=user, deleted_at__isnull=True)
        .exclude(email_address__isnull=True)
        .exclude(email_address="")
        .order_by("email_id")
        .values_list("email_address", flat=True)
    )
    if not addresses:
        # Mover Managers give a company email at registration.
        from movers.models import Mover

        company_email = (
            Mover.objects.filter(user=user, date_time_deleted__isnull=True)
            .exclude(contact_email__isnull=True)
            .exclude(contact_email="")
            .values_list("contact_email", flat=True)
            .first()
        )
        if company_email:
            addresses = [company_email]
    return list(dict.fromkeys(address.strip() for address in addresses))


class EmailChannel:
    """Sends notifications marked ``email=True`` through the default mailer."""

    def send(self, notification, email):
        if not email:
            return
        recipients = email_addresses(notification.user)
        if not recipients:
            return
        body = notification.body or notification.title
        send_mail(
            f"Farm to Home: {notification.title}",
            f"{body}\n\nOpen the Farm to Home app for details.",
            settings.DEFAULT_FROM_EMAIL,
            recipients,
        )


class LogChannel:
    """Template for SMS or push providers: logs instead of sending."""

    def send(self, notification, email):
        logger.info(
            "Notification %s (%s) for user %s",
            notification.pk,
            notification.kind,
            notification.user_id,
        )


def notify_message(conversation, sender, recipient):
    """One unread message notification per conversation, not one per message."""
    if recipient is None:
        return None
    exists = Notification.objects.filter(
        user=recipient,
        kind=Kind.MESSAGE_RECEIVED,
        read_at__isnull=True,
        data__conversation_id=conversation.pk,
    ).exists()
    if exists:
        return None
    # By the name the others know them by, never the username (UI refresh
    # ticket 19).
    from businesses.party_names import account_name

    name = account_name(sender)
    return notify(
        recipient,
        Kind.MESSAGE_RECEIVED,
        f"New message from {name}",
        data={"conversation_id": conversation.pk},
    )


def notify_review(user, approved, reason="", purpose="verification"):
    """Staff approved or rejected a verification or recovery request."""
    if approved:
        return notify(
            user,
            Kind.ACCOUNT_APPROVED,
            "Your request was approved",
            "Staff approved your request. A code will be mailed to your "
            "address; enter it in the app when it arrives.",
            {"purpose": purpose},
            email=True,
        )
    return notify(
        user,
        Kind.ACCOUNT_REJECTED,
        "Your request was not approved",
        f"Reason: {reason}" if reason else "",
        {"purpose": purpose},
        email=True,
    )


def notify_verified(user):
    return notify(
        user,
        Kind.ACCOUNT_VERIFIED,
        "Your account is verified",
        "Welcome to Farm to Home. You can now use every feature of the app.",
    )


def _crop_label(reservation):
    crop = reservation.crop
    return crop.crop_type.crop_name if crop.crop_type else "crop"


def _farmer(reservation):
    farm = reservation.crop.farm
    return farm.user if farm else None


def notify_order_placed(order, quantity_kg, company=None):
    reservation = order.reservation
    label = _crop_label(reservation)
    data = {"order_id": order.pk}
    notify(
        _farmer(reservation),
        Kind.ORDER_PLACED,
        f"New reservation: {quantity_kg} kg of {label}",
        f"Order #{order.pk}. The stock has been reserved for the buyer.",
        data,
    )
    if company is not None:
        notify(
            company.user,
            Kind.DELIVERY_ASSIGNED,
            f"New delivery: order #{order.pk}",
            f"{quantity_kg} kg of {label} was assigned to your company.",
            data,
        )


def notify_order_cancelled(order, company=None):
    reservation = order.reservation
    title = f"Order #{order.pk} was cancelled"
    body = f"The buyer cancelled the {_crop_label(reservation)} reservation."
    data = {"order_id": order.pk}
    notify(_farmer(reservation), Kind.ORDER_CANCELLED, title, body, data)
    if company is not None:
        notify(company.user, Kind.ORDER_CANCELLED, title, body, data)


TRIP_MESSAGES = {
    1: (Kind.TRIP_PLANNED, "is scheduled for delivery"),
    2: (Kind.TRIP_IN_TRANSIT, "is on the way"),
    3: (Kind.TRIP_COMPLETED, "was delivered"),
}


def notify_trip(trip):
    """Tell the buyer and farmer of every order on the trip about its status."""
    kind, phrase = TRIP_MESSAGES[trip.trip_status]
    manifests = trip.manifests.select_related(
        "order__buyer", "order__reservation__crop__farm__user"
    )
    for manifest in manifests:
        order = manifest.order
        data = {"order_id": order.pk, "trip_id": trip.pk}
        title = f"Order #{order.pk} {phrase}"
        notify(order.buyer, kind, title, data=data)
        notify(_farmer(order.reservation), kind, title, data=data)
