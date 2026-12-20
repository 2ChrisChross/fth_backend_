"""Audit log entries in plain words for Staff (UI refresh ticket 15): what
happened ("Order cancelled by Staff"), who did it, and what it was about
("Order #41", "Vehicle NBC 1234"), linking to the page of the Order or
Account. ``describe(logs)`` reads a page of AuditLog rows in a few queries.
"""

from django.urls import reverse

from businesses.models import BulkBuyer, BuyerStrike
from farmers.models import FarmerCodeRequest
from movers.models import Mover, Strike, Vehicle
from payments.models import Payment, Payout
from shared.models import AccountCodeRequest
from shared.registration import resolve_enum_order_id

# Actions whose plain words aren't just the action's own words.
ACTIONS = {
    "CREATE": "Created",
    "DELETE": "Deleted",
    "UPDATE_STATUS": "Vehicle condition changed",
    "CODE_ISSUED": "Verification Code issued",
    "CODE_MAILED": "Verification Code mailed",
    "CODE_REVEALED": "Verification Code shown again",
    "CODE_LETTER_DOWNLOADED": "Code letter downloaded",
    "MOVER_NO_SHOW_STRIKE": "No-show Strike recorded",
    "BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF": "Unpaid block lifted by Staff",
    "ORDER_CLOSED_UNPAID_BY_STAFF": "Order closed as Unpaid by Staff",
    "PAYOUT_NUMBER_APPROVED": "Payout number change approved",
    "PAYOUT_NUMBER_REJECTED": "Payout number change rejected",
}
# What each table's entries are about, for the "About" filter.
TARGETS = {
    "ORDER_TERMS": "Orders",
    "PAYMENTS": "Payments",
    "PAYOUTS": "Payouts",
    "STRIKES": "Strikes",
    "BUYER_STRIKES": "Buyer Strikes",
    "USERS": "Accounts",
    "BULK_BUYERS": "Buyers",
    "VEHICLES": "Vehicles",
    "FARMER_CODE_REQUESTS": "Farmer Code Requests",
    "ACCOUNT_CODE_REQUESTS": "Buyer and Mover Code Requests",
    "ELECTRONIC_DOCUMENTS": "Documents",
    "FARMER_DOCUMENT_REQUESTS": "Document requests",
    "MESSAGE_REPORTS": "Message reports",
    "PAYOUT_NUMBER_CHANGES": "Payout number changes",
    "RATE_CARD_BANDS": "Rate Card",
    "WEIGHT_THRESHOLDS": "Weight thresholds",
}
# Glossary words keep their capital inside a sentence.
GLOSSARY = {
    "order": "Order",
    "orders": "Orders",
    "payment": "Payment",
    "payout": "Payout",
    "buyer": "Buyer",
    "farmer": "Farmer",
    "mover": "Mover",
    "strike": "Strike",
    "problem": "Problem",
    "staff": "Staff",
    "vehicle": "Vehicle",
    "account": "Account",
    "rate": "Rate",
    "card": "Card",
    "band": "band",
    "code": "Code",
    "request": "Request",
    "pickup": "Pickup",
}


def action_label(action):
    """ "ORDER_CANCELLED_BY_STAFF" -> "Order cancelled by Staff"."""
    if not action:
        return "Something changed"
    if action in ACTIONS:
        return ACTIONS[action]
    words = [GLOSSARY.get(word, word) for word in action.lower().split("_")]
    sentence = " ".join(words)
    return sentence[:1].upper() + sentence[1:]


def action_choices(actions):
    return [("", "Any action")] + sorted(
        ((action, action_label(action)) for action in actions if action),
        key=lambda choice: choice[1],
    )


def target_choices():
    return [("", "Anything")] + sorted(TARGETS.items(), key=lambda item: item[1])


def _account_links(users):
    """{user_id: URL of the Account's Staff page} for Farmers, Buyers and
    Mover Managers."""
    links = {}
    ids = {user.user_id for user in users if user is not None}
    farmer_role = resolve_enum_order_id("role", "Farmer")
    for user in users:
        if user is not None and farmer_role is not None and user.role == farmer_role:
            links[user.user_id] = reverse("farmers:detail", args=[user.user_id])
    for business_id, user_id in BulkBuyer.objects.filter(user_id__in=ids).values_list(
        "business_id", "user_id"
    ):
        links.setdefault(user_id, reverse("businesses:detail", args=[business_id]))
    for mover_id, user_id in Mover.objects.filter(user_id__in=ids).values_list(
        "mover_id", "user_id"
    ):
        links.setdefault(user_id, reverse("movers:detail", args=[mover_id]))
    return links


def _ids(logs, table):
    return {
        log.target_id for log in logs if log.target_table == table and log.target_id
    }


def describe(logs, account_name):
    """One row per log: who, what, about what, with links."""
    logs = list(logs)
    users = [log.user for log in logs]
    account_links = _account_links(users)
    vehicles = {
        vehicle.vehicle_id: vehicle
        for vehicle in Vehicle.objects.filter(
            vehicle_id__in=_ids(logs, "VEHICLES")
        ).select_related("mover")
    }
    payments = dict(
        Payment.objects.filter(pk__in=_ids(logs, "PAYMENTS")).values_list(
            "pk", "order_id"
        )
    )
    payouts = dict(
        Payout.objects.filter(pk__in=_ids(logs, "PAYOUTS")).values_list(
            "pk", "order_id"
        )
    )
    strikes = dict(
        Strike.objects.filter(pk__in=_ids(logs, "STRIKES")).values_list(
            "pk", "order_id"
        )
    )
    buyer_strikes = dict(
        BuyerStrike.objects.filter(pk__in=_ids(logs, "BUYER_STRIKES")).values_list(
            "pk", "order_id"
        )
    )
    buyers = set(
        BulkBuyer.objects.filter(pk__in=_ids(logs, "BULK_BUYERS")).values_list(
            "pk", flat=True
        )
    )
    farmer_requests = set(
        FarmerCodeRequest.objects.filter(
            pk__in=_ids(logs, "FARMER_CODE_REQUESTS")
        ).values_list("pk", flat=True)
    )
    account_requests = dict(
        AccountCodeRequest.objects.filter(
            pk__in=_ids(logs, "ACCOUNT_CODE_REQUESTS")
        ).values_list("pk", "kind")
    )

    def order(order_id):
        if not order_id:
            return "An Order", ""
        return (
            f"Order #{order_id}",
            reverse("dashboard_marketplace_order_detail", args=[order_id]),
        )

    def about(log):
        table, target = log.target_table, log.target_id
        account_url = account_links.get(log.user_id, "")
        if table == "ORDER_TERMS":
            return order(target)
        if table == "PAYMENTS":
            label, url = order(payments.get(target))
            return f"Payment for {label}", url
        if table == "PAYOUTS":
            label, url = order(payouts.get(target))
            return f"Payout for {label}", url
        if table == "STRIKES":
            label, url = order(strikes.get(target))
            return f"Strike on {label}", url
        if table == "BUYER_STRIKES":
            label, url = order(buyer_strikes.get(target))
            return f"Strike on {label}", url
        if table == "VEHICLES":
            vehicle = vehicles.get(target)
            if vehicle is None:
                return "A removed Vehicle", ""
            url = (
                reverse("movers:detail", args=[vehicle.mover_id])
                if vehicle.mover_id
                else ""
            )
            return f"Vehicle {vehicle.plate_number or 'with no plate'}", url
        if table == "BULK_BUYERS":
            url = (
                reverse("businesses:detail", args=[target]) if target in buyers else ""
            )
            return account_name(log.user, "A Business"), url
        if table == "FARMER_CODE_REQUESTS":
            url = (
                reverse("dashboard_code_request_detail", args=[target])
                if target in farmer_requests
                else ""
            )
            return f"Code Request of {account_name(log.user, 'a Farmer')}", url
        if table == "ACCOUNT_CODE_REQUESTS":
            kind = account_requests.get(target)
            url = (
                reverse("dashboard_account_code_request_detail", args=[kind, target])
                if kind
                else ""
            )
            return f"Code Request of {account_name(log.user, 'an Account')}", url
        if table == "MESSAGE_REPORTS":
            return (
                f"Message report #{target}",
                reverse("dashboard_message_report_detail", args=[target])
                if target
                else "",
            )
        if table == "RATE_CARD_BANDS":
            return "Rate Card", reverse("dashboard_rate_card")
        if table == "WEIGHT_THRESHOLDS":
            return "Weight thresholds", reverse("dashboard_weight_thresholds")
        if table == "PAYOUT_NUMBER_CHANGES":
            return (
                f"Payout number of {account_name(log.user, 'an Account')}",
                reverse("dashboard_payout_numbers"),
            )
        if table == "ELECTRONIC_DOCUMENTS":
            return f"Document of {account_name(log.user, 'an Account')}", account_url
        if table == "FARMER_DOCUMENT_REQUESTS":
            return (
                f"Documents asked of {account_name(log.user, 'a Farmer')}",
                account_url,
            )
        if table == "USERS":
            return account_name(log.user, "A deleted Account"), account_url
        return TARGETS.get(table, "Something else"), ""

    rows = []
    for log in logs:
        if log.staff_user_id:
            who, who_url, who_kind = log.staff_user.get_username(), "", "Staff"
        elif log.user_id:
            who = account_name(log.user, "An Account")
            who_url, who_kind = account_links.get(log.user_id, ""), "Account"
        else:
            who, who_url, who_kind = "Farm to Home", "", "Automatic"
        target, target_url = about(log)
        rows.append(
            {
                "id": log.log_id,
                "entity": log,
                "name": who,
                "who_url": who_url,
                "who_kind": who_kind,
                "action": action_label(log.action_type),
                "target": target,
                "target_url": target_url,
                "created_at": log.created_at,
            }
        )
    return rows
