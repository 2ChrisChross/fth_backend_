"""The gateway as the rest of Farm to Home sees it.

Code outside this package calls get_gateway() and the methods on its result;
it never talks to Xendit directly. Real (live) money is refused unless
PAYMENTS_LIVE_MODE is set, which waits on the legal opinion (ticket 16).
"""

from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings


class GatewayError(Exception):
    """The gateway could not do what was asked."""


class PaymentsUnavailable(GatewayError):
    """Payments are switched off or not configured."""


@dataclass(frozen=True)
class Charge:
    gateway_reference: str
    checkout_url: str


@dataclass(frozen=True)
class ChargeEvent:
    """A verified confirmation about one charge."""

    event_id: str
    event_type: str
    reference_id: str
    gateway_reference: str
    status: str  # "succeeded", "failed" or "pending"
    amount: Decimal | None
    currency: str
    failure_reason: str = ""


@dataclass(frozen=True)
class PayoutResult:
    gateway_reference: str


@dataclass(frozen=True)
class PayoutEvent:
    """A verified confirmation about one Payout."""

    event_id: str
    reference_id: str
    gateway_reference: str
    status: str  # "succeeded", "failed" or "pending"
    failure_reason: str = ""


@dataclass(frozen=True)
class RefundResult:
    gateway_reference: str
    status: str  # "succeeded", "failed" or "pending"


@dataclass(frozen=True)
class RefundEvent:
    """A verified confirmation about one Refund."""

    event_id: str
    gateway_reference: str
    status: str  # "succeeded", "failed" or "pending"
    failure_reason: str = ""


def get_gateway():
    """The configured gateway, or PaymentsUnavailable."""
    name = getattr(settings, "PAYMENTS_GATEWAY", "xendit")
    if name != "xendit":
        raise PaymentsUnavailable(f"Unknown payment gateway {name!r}.")
    from .xendit import XenditGateway

    secret = getattr(settings, "XENDIT_SECRET_KEY", "")
    if not secret:
        raise PaymentsUnavailable("Payments are not configured.")
    live_key = not secret.startswith("xnd_development_")
    if live_key and not getattr(settings, "PAYMENTS_LIVE_MODE", False):
        raise PaymentsUnavailable(
            "Live payments are switched off. Use a Xendit test key, or set "
            "PAYMENTS_LIVE_MODE once real payments are allowed."
        )
    return XenditGateway(secret, settings.XENDIT_API_URL)
