"""Inbound SMS (capstone ticket 16, ADR 0008): the provider's webhook and what
happens to each Text that comes in.

``POST /api/sms/inbound/`` is believed only with the shared token
(``SMS_INBOUND_TOKEN`` in the ``X-SMS-Token`` header, compared in constant
time); without a token set, every request is refused. It is rate-limited per
IP (``sms_inbound_ip``) and idempotent on the provider's message id: a
repeat is answered like the first and changes nothing. The answer to the
provider is the same whoever sent the text, so it never says whether a
number has an Account.

``receive`` handles one Text:

1. log it in ``SMS_MESSAGES`` (Confirmation and Verification Codes masked);
2. stop quietly once the phone sent more than ``SMS_TEXTS_PER_HOUR``;
3. find the sender: the one Verified Account whose Verified phone matches.
   Any other number gets one help text a day at most. ``VERIFY <code>``
   (ticket 19) comes before this step, from a phone not Verified yet;
4. parse the SMS Command (``shared/sms_parser.py``) and hand it to its
   handler (Farmers' commands are in ``farmers/sms_commands.py``);
5. audit the command and the reply, and text the reply to the same phone
   after commit.

A command that changes something does not happen at once: its handler asks
for a Confirmation Code (``shared/sms_confirmations.py``), and ``YES <code>``
from the same phone carries it out.
"""

import hmac
import logging
from dataclasses import dataclass, field
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .audit import _log_audit_change
from .models import SmsMessage, User
from .phones import normalize_phone, phone_lookup_values
from .sms import SmsUnavailable, get_provider, send_message
from .sms_catalogue import CATALOGUE, DEFAULT_LANGUAGE
from .sms_confirmations import Outcome, take
from .sms_notifications import FARMER, role_name, sms_setting
from .sms_parser import ParseError, parse
from .throttles import IPThrottle

logger = logging.getLogger(__name__)

# Words whose argument is a secret code, masked in the log.
SECRET_WORDS = ("YES", "VERIFY")
UNKNOWN_SENDER_EVERY = timedelta(days=1)


@dataclass(frozen=True)
class Reply:
    message_id: str
    values: dict = field(default_factory=dict)
    secret: tuple = ()


class CommandRefused(Exception):
    """A handler or action refuses with a catalogue message."""

    def __init__(self, message_id, **values):
        super().__init__(message_id)
        self.reply = Reply(message_id, values)


@dataclass(frozen=True)
class Sender:
    user: User
    phone: str
    language: str

    @property
    def is_farmer(self):
        return role_name(self.user) == FARMER


def sender_for(phone):
    """The one Verified Account whose Verified phone is ``phone``, or None."""
    users = list(
        User.objects.filter(
            phone_numbers__mobile_number__in=phone_lookup_values(phone),
            phone_numbers__is_verified=1,
            is_verified=1,
            deleted_at__isnull=True,
        ).distinct()[:2]
    )
    return users[0] if len(users) == 1 else None


def over_the_limit(phone):
    since = timezone.now() - timedelta(hours=1)
    texts = SmsMessage.objects.filter(
        phone=phone, direction=SmsMessage.Direction.IN, created_at__gte=since
    ).count()
    return texts > settings.SMS_TEXTS_PER_HOUR


def unknown_sender_reply(phone):
    """One help text a day to a number with no Verified Account."""
    since = timezone.now() - UNKNOWN_SENDER_EVERY
    already = SmsMessage.objects.filter(
        phone=phone,
        direction=SmsMessage.Direction.OUT,
        message_id="reply.unknown_sender",
        created_at__gte=since,
    ).exists()
    return None if already else Reply("reply.unknown_sender")


def help_reply(sender, topic):
    if not sender.is_farmer:
        return Reply("reply.help_other")
    usage = f"usage.{(topic or '').lower()}"
    if topic and usage in CATALOGUE[DEFAULT_LANGUAGE]:
        return Reply(usage)
    return Reply("reply.help")


def confirm(sender, code):
    """YES <code>: carry out the command the code confirms."""
    from farmers.sms_commands import ACTIONS

    outcome, confirmation = take(sender.user, sender.phone, code)
    if outcome != Outcome.CONFIRMED:
        return Reply(f"reply.code_{outcome}")
    action = ACTIONS[confirmation.action]
    try:
        with transaction.atomic():
            return action(sender, confirmation.params)
    except CommandRefused as refused:
        return refused.reply


def handle(sender, command):
    """The Reply to a parsed command from a known sender."""
    if command.word == "HELP":
        return help_reply(sender, command.args["topic"])
    if not sender.is_farmer:
        return Reply("reply.farmers_only")
    if command.word == "YES":
        return confirm(sender, command.args["code"])
    from farmers.sms_commands import COMMANDS

    try:
        with transaction.atomic():
            return COMMANDS[command.word](sender, command.args)
    except CommandRefused as refused:
        return refused.reply


def logged_text(text, command):
    if command is not None and command.word in SECRET_WORDS:
        return f"{command.word} ****"
    return (text or "")[:1000]


def audit(user, action, sms, **values):
    _log_audit_change(user, action, "SMS_MESSAGES", sms.pk, new_values=values)


def receive(provider_name, inbound):
    """Handle one inbound Text. Returns "received" or "duplicate"."""
    phone = normalize_phone(inbound.phone)
    try:
        command, refusal = parse(inbound.text), None
    except ParseError as error:
        command, refusal = None, Reply(error.message_id, error.values)
    try:
        with transaction.atomic():
            sms = SmsMessage.objects.create(
                direction=SmsMessage.Direction.IN,
                phone=phone,
                text=logged_text(inbound.text, command),
                provider=provider_name,
                provider_message_id=inbound.provider_message_id,
                status=SmsMessage.Status.RECEIVED,
            )
    except IntegrityError:
        return "duplicate"
    if over_the_limit(phone):
        audit(None, "SMS_THROTTLED", sms)
        return "received"
    if command is not None and command.word == "VERIFY":
        return receive_verify(sms, phone, command.args["code"])
    user = sender_for(phone)
    if user is None:
        reply = unknown_sender_reply(phone)
        audit(
            None,
            "SMS_FROM_UNKNOWN_NUMBER",
            sms,
            reply=getattr(reply, "message_id", None),
        )
        send_after_commit(phone, reply, None, DEFAULT_LANGUAGE)
        return "received"
    SmsMessage.objects.filter(pk=sms.pk).update(user=user)
    sender = Sender(user, phone, sms_setting(user).language)
    reply = refusal
    if command is not None:
        try:
            reply = handle(sender, command)
        except Exception:
            logger.exception(
                "SMS command %s from user %s failed", command.word, user.pk
            )
            reply = Reply("reply.error")
    audit(
        user,
        "SMS_COMMAND",
        sms,
        command=command.word if command else None,
        reply=reply.message_id if reply else None,
    )
    send_after_commit(phone, reply, user, sender.language)
    return "received"


def receive_verify(sms, phone, code):
    """VERIFY <code> (ticket 19): from a phone with no Verified Account yet,
    so it is handled before the sender is looked up. Every number gets the
    same answer to a wrong code, so it never says whether a number is
    registered."""
    from farmers.sms_commands import verify_by_text

    try:
        reply, user = verify_by_text(phone, code)
    except Exception:
        logger.exception("SMS VERIFY failed")
        reply, user = Reply("reply.error"), None
    if user is not None:
        SmsMessage.objects.filter(pk=sms.pk).update(user=user)
    audit(user, "SMS_VERIFY", sms, reply=reply.message_id)
    language = sms_setting(user).language if user is not None else DEFAULT_LANGUAGE
    send_after_commit(phone, reply, user, language)
    return "received"


def send_after_commit(phone, reply, user, language):
    if reply is None:
        return
    transaction.on_commit(
        lambda: send_message(
            phone,
            reply.message_id,
            language,
            user=user,
            secret=reply.secret,
            **reply.values,
        )
    )


class SmsInboundIPThrottle(IPThrottle):
    scope = "sms_inbound_ip"


def token_ok(request):
    expected = getattr(settings, "SMS_INBOUND_TOKEN", "")
    received = request.headers.get("X-SMS-Token", "")
    return bool(expected) and hmac.compare_digest(expected, received)


@method_decorator(csrf_exempt, name="dispatch")
class SmsInboundView(APIView):
    """The SMS provider calls this with each Text received."""

    authentication_classes = []
    permission_classes = [AllowAny]
    # Requests with a wrong token count too, so guessing the token is slow.
    throttle_classes = [SmsInboundIPThrottle]

    def post(self, request):
        if not token_ok(request):
            logger.warning("Rejected an inbound SMS with a bad token")
            return Response({"detail": "Invalid token."}, status=401)
        try:
            provider = get_provider()
        except SmsUnavailable:
            return Response({"detail": "SMS is off."}, status=503)
        inbound = provider.parse_inbound(request.data)
        if inbound is None:
            return Response({"detail": "Not an inbound text."}, status=400)
        receive(provider.name, inbound)
        return Response({"received": True})
