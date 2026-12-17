"""Fake GCash: a pretend gateway for development (PAYMENTS_GATEWAY=fake).

No money moves and nothing leaves this server. Instead of Xendit's hosted
GCash page, the Buyer is sent to a checkout page this backend serves
(fake_gcash_views), which shows a QR code. Scanning it with a phone, or
pressing Pay on the page, confirms the Payment through the same
apply_charge_event a real Xendit webhook uses, so everything after it
(completing the Order, Payouts, notifications) runs as it would for real.

Payouts are accepted at once and wait as "sent" until someone marks them
received or failed on the fake Payouts page.

get_gateway refuses this gateway unless DEBUG is on: anyone who can open the
checkout page can mark the Payment paid.
"""

import uuid
from urllib.parse import urlsplit

from django.urls import reverse

from .gateway import Charge, ChargeEvent, PayoutEvent, PayoutResult
from .payouts import apply_payout_event
from .service import apply_charge_event

NAME = "fake"


class FakeGateway:
    name = NAME

    def create_gcash_charge(self, reference_id, amount, success_url, failure_url):
        # The checkout page lives on the server the Buyer came from, which is
        # where success_url points (unless PAYMENT_RETURN_URL says otherwise).
        parts = urlsplit(success_url)
        origin = f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""
        path = reverse("payments:fake_gcash_checkout", args=[reference_id])
        return Charge(
            gateway_reference=f"fake_{uuid.uuid4().hex[:16]}",
            checkout_url=f"{origin}{path}",
        )

    def send_gcash_payout(self, reference_id, amount, number, holder_name, note):
        return PayoutResult(gateway_reference=f"fake_payout_{uuid.uuid4().hex[:16]}")


def confirm_payment(payment, paid):
    """Pretend the Buyer paid (or declined) in GCash. Returns the outcome of
    apply_charge_event; pressing twice changes nothing the second time."""
    status = "succeeded" if paid else "failed"
    event = ChargeEvent(
        event_id=f"fake:{payment.reference_id}:{status}",
        event_type=f"fake.charge.{status}",
        reference_id=payment.reference_id,
        gateway_reference=payment.gateway_reference or "",
        status=status,
        amount=payment.amount,
        currency=payment.currency,
        failure_reason="" if paid else "Declined on the Fake GCash page.",
    )
    return apply_charge_event(event, NAME, {"fake": True, "status": status})


def confirm_payout(payout, received):
    """Pretend GCash reported a Payout as received (or failed)."""
    status = "succeeded" if received else "failed"
    event = PayoutEvent(
        event_id=f"fake:{payout.reference_id}:{status}",
        reference_id=payout.reference_id,
        gateway_reference=payout.gateway_reference,
        status=status,
        failure_reason="" if received else "Failed on the Fake GCash page.",
    )
    return apply_payout_event(event, NAME, {"fake": True, "status": status})
