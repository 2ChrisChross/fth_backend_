"""Staff view of Payouts (ticket 19): failed ones can be retried; Payouts
blocked for want of a Payout number, and Payments flagged for Staff to sort
out by hand (ticket 47), are listed."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from payments.models import Payment, Payout
from payments.payouts import retry_payout

from .frame import staff_frame
from .permissions import dashboard_permission_required

PERMISSION = "payments.manage_payouts"
Status = Payout.Status


@never_cache
@dashboard_permission_required(PERMISSION)
def payouts(request):
    if request.method == "POST":
        try:
            payout_id = int(request.POST.get("payout_id", ""))
        except ValueError:
            payout_id = None
        payout = payout_id and retry_payout(payout_id, request.user, request=request)
        if payout:
            messages.success(request, f"Payout #{payout.pk} is being sent again.")
        else:
            messages.error(request, "Only a failed Payout can be retried.")
        return redirect("dashboard_payouts")
    rows = Payout.objects.select_related("recipient", "order").order_by("-payout_id")
    return render(
        request,
        "dashboard/payouts.html",
        {
            "attention": rows.filter(status__in=(Status.FAILED, Status.NO_NUMBER)),
            "in_progress": rows.filter(
                status__in=(Status.PENDING, Status.SENDING, Status.SENT)
            ),
            "recent": rows.filter(status=Status.SUCCEEDED)[:50],
            "flagged_payments": Payment.objects.filter(needs_attention=True)
            .select_related("payer")
            .order_by("-payment_id"),
            "frame": staff_frame(request.user, "payouts"),
            "section": "payouts",
        },
    )
