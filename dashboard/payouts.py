"""Staff view of Payouts (ticket 19): failed ones can be retried; Payouts
blocked for want of a Payout number are listed. Payments flagged for Staff to
sort out by hand (ticket 47) are counted, with a link to the Orders page
where they are handled."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from payments.models import Payment, Payout
from payments.payouts import retry_payout
from shared.models import PayoutAccount

from .frame import staff_frame
from .people import people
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
    attention = list(rows.filter(status__in=(Status.FAILED, Status.NO_NUMBER)))
    in_progress = list(
        rows.filter(status__in=(Status.PENDING, Status.SENDING, Status.SENT))
    )
    recent = list(rows.filter(status=Status.SUCCEEDED)[:50])
    # A retried Payout goes to the recipient's Payout number as it is now.
    numbers = dict(
        PayoutAccount.objects.filter(
            user_id__in=[payout.recipient_id for payout in attention]
        ).values_list("user_id", "gcash_number")
    )
    for payout in attention:
        payout.sends_to = numbers.get(payout.recipient_id, "")
    return render(
        request,
        "dashboard/payouts.html",
        {
            "attention": attention,
            "in_progress": in_progress,
            "recent": recent,
            "people": people(
                request.user,
                [payout.recipient for payout in attention + in_progress + recent],
            ),
            "flagged_count": Payment.objects.filter(needs_attention=True).count(),
            "frame": staff_frame(request.user, "payouts"),
            "section": "payouts",
        },
    )
