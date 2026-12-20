"""Staff add a missing map pin (capstone ticket 48), from the Farmer page's
Farms and the Buyer and Mover pages, for instance after the person read the
coordinates out on the phone. A reason is required, the pin must fall in the
address's own barangay, town and province, and the change is audited on the
Account (``MAP_PIN_ADDED``). Changing a pin that is there is not done here."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from shared.map_pins import PinError, add_pin
from shared.models import Address

from .permissions import dashboard_permission_required

# Staff who keep records, and Staff who register Farmers (whose Farms have no
# pin, since Register a Farmer has no map).
PERMISSIONS = ("farmers.manage_dashboard_records", "farmers.register_farmers")


def back_to(request):
    target = request.POST.get("next", "")
    if target.startswith("/dashboard/") and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}
    ):
        return target
    return "dashboard_home"


@require_POST
@dashboard_permission_required(PERMISSIONS)
def add_map_pin(request, address_id):
    address = get_object_or_404(Address, pk=address_id)
    reason = request.POST.get("reason", "").strip()
    if not reason:
        messages.error(request, "Give a reason for adding the pin.")
        return redirect(back_to(request))
    try:
        add_pin(
            address,
            request.POST.get("gps_coordinates", ""),
            staff_user=request.user,
            reason=reason[:500],
            request=request,
        )
    except PinError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Map pin added.")
    return redirect(back_to(request))
