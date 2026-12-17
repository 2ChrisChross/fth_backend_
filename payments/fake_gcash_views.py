"""The Fake GCash pages (development only; see fake_gcash.py).

Checkout: the page the Buyer is sent to instead of GCash. It shows the amount
and a QR code of its own address. Scan it with a phone on the same network
(or press Pay on the page) to pretend to pay. The page that started the
payment checks back every few seconds and returns the Buyer to the dashboard
once it is paid, the way GCash would.

Payouts: pretend Payouts waiting as "sent", to mark received or failed.

Both answer 404 unless the Fake GCash gateway is the configured one and DEBUG
is on.
"""

from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .fake_gcash import NAME, FakeGateway, confirm_payment, confirm_payout
from .gateway import PaymentsUnavailable, get_gateway
from .models import Payment, Payout
from .views import return_urls

FROM_PHONE = "qr"
# A phone can't reach these; the page says how to use the LAN address instead.
LOOPBACK = ("localhost", "127.", "[::1]")


def require_fake_gateway():
    try:
        gateway = get_gateway()
    except PaymentsUnavailable:
        raise Http404 from None
    if not isinstance(gateway, FakeGateway):
        raise Http404


def qr_svg(text):
    import segno  # a development dependency (requirements-dev.txt)

    return segno.make(text, error="m").svg_inline(scale=6, border=2)


@require_http_methods(["GET", "POST"])
def checkout(request, reference_id):
    require_fake_gateway()
    payment = get_object_or_404(
        Payment.objects.select_related("order"),
        reference_id=reference_id,
        gateway=NAME,
    )
    on_phone = request.POST.get("from", request.GET.get("from")) == FROM_PHONE
    message = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if payment.status != Payment.Status.PENDING:
            message = "This payment is already finished."
        elif action in ("pay", "decline"):
            confirm_payment(payment, paid=action == "pay")
            payment.refresh_from_db()
    success_url, failure_url = return_urls(request, payment.order_id)
    if payment.status != Payment.Status.PENDING and not on_phone:
        paid = payment.status == Payment.Status.SUCCEEDED
        return redirect(success_url if paid else failure_url)
    page = request.build_absolute_uri(request.path)
    phone_url = f"{page}?from={FROM_PHONE}"
    return render(
        request,
        "payments/fake_gcash_checkout.html",
        {
            "payment": payment,
            "on_phone": on_phone,
            "message": message,
            "qr": qr_svg(phone_url),
            "phone_url": phone_url,
            "loopback": request.get_host().startswith(LOOPBACK),
            "cancel_url": failure_url,
        },
    )


@require_http_methods(["GET", "POST"])
def payouts(request):
    require_fake_gateway()
    if request.method == "POST":
        payout_id = request.POST.get("payout", "")
        if not payout_id.isdigit():
            raise Http404
        payout = get_object_or_404(Payout, pk=payout_id, status=Payout.Status.SENT)
        confirm_payout(payout, received=request.POST.get("action") == "received")
        return redirect(reverse("payments:fake_gcash_payouts"))
    fake = Payout.objects.filter(gateway_reference__startswith="fake_payout_")
    return render(
        request,
        "payments/fake_gcash_payouts.html",
        {
            "waiting": fake.filter(status=Payout.Status.SENT)
            .select_related("recipient")
            .order_by("pk"),
            "finished": fake.exclude(status=Payout.Status.SENT)
            .select_related("recipient")
            .order_by("-updated_at")[:20],
        },
    )
