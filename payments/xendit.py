"""Xendit, used through its e-wallet charge API for GCash.

The only module that knows Xendit's URLs, field names and webhook format.
Field names follow Xendit's e-wallet API (POST /ewallets/charges with
channel_code PH_GCASH); check them in the Xendit sandbox before go-live.
"""

import base64
import hmac
import json
import logging
import urllib.error
import urllib.request
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings

from .gateway import (
    Charge,
    ChargeEvent,
    GatewayError,
    PayoutEvent,
    PayoutResult,
    RefundEvent,
    RefundResult,
)

logger = logging.getLogger(__name__)
NAME = "xendit"
TIMEOUT_SECONDS = 20
STATUS = {"SUCCEEDED": "succeeded", "FAILED": "failed", "VOIDED": "failed"}


def exact_amount(amount):
    """The amount to send, exactly as stored: a Decimal, never a float."""
    if isinstance(amount, (float, bool)) or not isinstance(amount, (Decimal, int)):
        raise TypeError("Amounts sent to Xendit must be Decimal, never float.")
    amount = Decimal(amount)
    if not amount.is_finite():
        raise ValueError("Amounts sent to Xendit must be finite.")
    return amount


def json_body(body):
    """JSON bytes in which Decimal amounts are written as exact numbers
    ("629.00"), not passed through float as json.dumps would need."""
    numbers = {}

    def placeholder(value):
        if isinstance(value, Decimal):
            token = f"decimal-{uuid.uuid4().hex}"
            numbers[token] = format(value, "f")
            return token
        raise TypeError(f"{type(value).__name__} is not JSON serializable")

    text = json.dumps(body, default=placeholder)
    for token, number in numbers.items():
        text = text.replace(f'"{token}"', number)
    return text.encode()


class XenditGateway:
    name = NAME

    def __init__(self, secret_key, base_url):
        self.secret_key = secret_key
        self.base_url = base_url.rstrip("/")

    def _post(self, path, body, idempotency_key=None):
        token = base64.b64encode(f"{self.secret_key}:".encode()).decode()
        headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-key"] = idempotency_key
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json_body(body),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")[:500]
            logger.warning("Xendit %s failed (%s): %s", path, error.code, detail)
            raise GatewayError("The payment gateway refused the request.") from error
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            logger.warning("Xendit %s unreachable: %s", path, error)
            raise GatewayError("The payment gateway is unavailable.") from error

    def create_gcash_charge(self, reference_id, amount, success_url, failure_url):
        data = self._post(
            "/ewallets/charges",
            {
                "reference_id": reference_id,
                "currency": "PHP",
                "amount": exact_amount(amount),
                "checkout_method": "ONE_TIME_PAYMENT",
                "channel_code": "PH_GCASH",
                "channel_properties": {
                    "success_redirect_url": success_url,
                    "failure_redirect_url": failure_url,
                },
            },
            idempotency_key=reference_id,
        )
        actions = data.get("actions") or {}
        url = actions.get("mobile_web_checkout_url") or actions.get(
            "desktop_web_checkout_url"
        )
        if not data.get("id") or not url:
            raise GatewayError("The payment gateway gave no checkout page.")
        return Charge(gateway_reference=data["id"], checkout_url=url)

    def send_gcash_payout(self, reference_id, amount, number, holder_name, note):
        """Ask Xendit to send a Payout to a GCash number (Payouts API v2).

        The reference is the idempotency key: resending the same attempt
        never pays twice.
        """
        data = self._post(
            "/v2/payouts",
            {
                "reference_id": reference_id,
                "channel_code": "PH_GCASH",
                "channel_properties": {
                    "account_number": number,
                    "account_holder_name": holder_name,
                },
                "amount": exact_amount(amount),
                "currency": "PHP",
                "description": note[:100],
            },
            idempotency_key=reference_id,
        )
        if not data.get("id"):
            raise GatewayError("The payment gateway did not accept the Payout.")
        if str(data.get("status", "")).upper() == "FAILED":
            raise GatewayError(data.get("failure_code") or "The Payout failed.")
        return PayoutResult(gateway_reference=data["id"])

    def refund_gcash_charge(self, charge_id, reference_id, amount, reason):
        """Refund all or part of a GCash charge (POST
        /ewallets/charges/{id}/refunds). ⚠ Check the body and response fields
        in the Xendit sandbox before go-live."""
        data = self._post(
            f"/ewallets/charges/{charge_id}/refunds",
            {"amount": exact_amount(amount), "reason": "REQUESTED_BY_CUSTOMER"},
            idempotency_key=reference_id,
        )
        if not data.get("id"):
            raise GatewayError("The payment gateway did not accept the refund.")
        status = REFUND_STATUS.get(str(data.get("status", "")).upper(), "pending")
        if status == "failed":
            raise GatewayError(data.get("failure_code") or "The refund failed.")
        return RefundResult(gateway_reference=data["id"], status=status)


REFUND_STATUS = {"SUCCEEDED": "succeeded", "FAILED": "failed"}


def is_refund_payload(payload):
    """E-wallet refund webhooks share the "ewallet." prefix with charges."""
    if not isinstance(payload, dict):
        return False
    data = payload.get("data") or {}
    event = str(payload.get("event", ""))
    return "refund" in event or str(data.get("id", "")).startswith("ewr_")


def parse_refund_event(headers, payload):
    """A RefundEvent from a refund webhook, or None if it isn't one."""
    if not is_refund_payload(payload):
        return None
    data = payload.get("data") or {}
    if not data.get("id"):
        return None
    return RefundEvent(
        event_id=headers.get("webhook-id") or f"{data['id']}:{data.get('status')}",
        gateway_reference=data["id"],
        status=REFUND_STATUS.get(str(data.get("status", "")).upper(), "pending"),
        failure_reason=str(data.get("failure_code") or "")[:255],
    )


def verify_callback(headers):
    """True only if the webhook carries our Xendit verification token."""
    expected = getattr(settings, "XENDIT_CALLBACK_TOKEN", "")
    received = headers.get("x-callback-token", "")
    return bool(expected) and hmac.compare_digest(expected, received)


def parse_charge_event(headers, payload):
    """A ChargeEvent from an e-wallet webhook, or None if it isn't one."""
    if not isinstance(payload, dict) or not str(payload.get("event", "")).startswith(
        "ewallet."
    ):
        return None
    if is_refund_payload(payload):
        return None
    data = payload.get("data") or {}
    reference_id = data.get("reference_id")
    if not reference_id or not data.get("id"):
        return None
    try:
        amount = Decimal(str(data.get("capture_amount") or data.get("charge_amount")))
    except InvalidOperation, TypeError:
        amount = None
    status = STATUS.get(str(data.get("status", "")).upper(), "pending")
    return ChargeEvent(
        event_id=headers.get("webhook-id") or f"{data['id']}:{data.get('status')}",
        event_type=payload.get("event", ""),
        reference_id=reference_id,
        gateway_reference=data["id"],
        status=status,
        amount=amount,
        currency=str(data.get("currency") or ""),
        failure_reason=str(data.get("failure_code") or "")[:255],
    )


PAYOUT_STATUS = {"SUCCEEDED": "succeeded", "FAILED": "failed", "CANCELLED": "failed"}


def parse_payout_event(headers, payload):
    """A PayoutEvent from a payout webhook, or None if it isn't one."""
    if not isinstance(payload, dict) or not str(payload.get("event", "")).startswith(
        "payout."
    ):
        return None
    data = payload.get("data") or {}
    if not data.get("reference_id") or not data.get("id"):
        return None
    return PayoutEvent(
        event_id=headers.get("webhook-id") or f"{data['id']}:{data.get('status')}",
        reference_id=data["reference_id"],
        gateway_reference=data["id"],
        status=PAYOUT_STATUS.get(str(data.get("status", "")).upper(), "pending"),
        failure_reason=str(data.get("failure_code") or "")[:255],
    )
