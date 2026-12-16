import json
import logging

from django.conf import settings
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from businesses.commerce import BuyerView
from businesses.order_flow import OrderFlowError
from businesses.orders_v3 import flow_error_response
from shared.throttles import PaymentWebhookIPThrottle

from . import xendit
from .gateway import GatewayError, PaymentsUnavailable
from .payouts import apply_payout_event
from .refunds import apply_refund_event
from .service import apply_charge_event, payment_data, start_payment

logger = logging.getLogger(__name__)


def return_urls(request, order_id):
    base = getattr(settings, "PAYMENT_RETURN_URL", "") or request.build_absolute_uri(
        reverse("buyer_web_dashboard")
    )
    joiner = "&" if "?" in base else "?"
    return (
        f"{base}{joiner}payment=success&order={order_id}",
        f"{base}{joiner}payment=failed&order={order_id}",
    )


class OrderPayView(BuyerView):
    """POST /api/businesses/v3/orders/<id>/pay/: start a GCash Payment."""

    def post(self, request, order_id):
        success_url, failure_url = return_urls(request, order_id)
        try:
            payment, created = start_payment(
                request.user, order_id, success_url, failure_url
            )
        except OrderFlowError as error:
            return flow_error_response(error)
        except PaymentsUnavailable as error:
            return Response({"detail": str(error)}, status=503)
        except GatewayError as error:
            return Response({"detail": str(error)}, status=502)
        return Response(payment_data(payment), status=201 if created else 200)


@method_decorator(csrf_exempt, name="dispatch")
class XenditWebhookView(APIView):
    """Xendit calls this when a charge changes. Only requests carrying our
    verification token are believed."""

    authentication_classes = []
    permission_classes = [AllowAny]
    # Requests with a wrong token count too, so guessing the token is slow.
    throttle_classes = [PaymentWebhookIPThrottle]

    def post(self, request):
        if not xendit.verify_callback(request.headers):
            logger.warning("Rejected a Xendit webhook with a bad token")
            return Response({"detail": "Invalid callback token."}, status=401)
        try:
            payload = json.loads(request.body or b"{}")
        except ValueError:
            return Response({"detail": "Invalid JSON."}, status=400)
        refund_event = xendit.parse_refund_event(request.headers, payload)
        if refund_event is not None:
            return outcome(apply_refund_event(refund_event, xendit.NAME, payload))
        event = xendit.parse_charge_event(request.headers, payload)
        if event is not None:
            return outcome(apply_charge_event(event, xendit.NAME, payload))
        payout_event = xendit.parse_payout_event(request.headers, payload)
        if payout_event is not None:
            return outcome(apply_payout_event(payout_event, xendit.NAME, payload))
        return Response({"outcome": "ignored"})


def outcome(result):
    """An event about something we don't know (yet) is refused, so the gateway
    retries it; it may have arrived before our own record was saved."""
    return Response({"outcome": result}, status=409 if result == "unknown" else 200)
