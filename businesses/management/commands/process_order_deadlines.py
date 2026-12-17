"""Act on v3 Order deadlines. Schedule it often (every 15 minutes).

The Buyer pays on receipt (ADR 0005), so nothing lapses unpaid and nothing
completes by itself: an Order completes only when its Payment clears
(ticket 41 removed tickets 10 and 22's sweeps).

1. The payment window (ticket 43): remind Buyers 4 hours before their 24
   hours to pay run out; when they run out, give the Buyer a Strike and
   alert Staff, once per Order.
2. Open Deliveries (ticket 23): alert Staff about those nobody chose for 48
   hours, and on the Pickup Date offer the Buyer cancelling or Buyer Pickup;
   cancel, free and with no Strike, those whose Buyer hasn't answered 2 days
   later. Uncollected Buyer Pickups (ticket 45): lapse those not Picked Up
   within 3 days after their Pickup Date (or after the Buyer switched to
   Buyer Pickup), with a Strike for the Buyer.
3. Payouts (ticket 19): release Payouts whose recipient has since added a
   Payout number, send anything pending, and resend attempts that were
   interrupted.

Safe to run concurrently or repeatedly: each Order and Payout is locked and
re-checked before it changes, and a resent Payout reuses its idempotency key.
"""

from django.core.management.base import BaseCommand

from businesses.lapses import lapse_uncollected_pickups
from businesses.payment_window import flag_overdue_payments, remind_due_payments
from movers.releases import alert_unchosen, cancel_unanswered, offer_unchosen_choice
from payments.payouts import process_payouts


class Command(BaseCommand):
    help = (
        "Remind and flag unpaid Orders, flag unchosen Open Deliveries, cancel "
        "those whose Buyer never answered, lapse "
        "uncollected Buyer Pickups, send due Payouts, and run the other v3 "
        "Order deadlines."
    )

    def handle(self, *args, **options):
        reminded = remind_due_payments()
        overdue = flag_overdue_payments()
        self.stdout.write(
            f"Payments: {reminded} Buyer(s) reminded, {overdue} overdue order(s) "
            "flagged to Staff."
        )
        alerted = alert_unchosen()
        offered = offer_unchosen_choice()
        unanswered = cancel_unanswered()
        self.stdout.write(
            f"Open Deliveries: {alerted} flagged to Staff, {offered} Buyers asked "
            f"to cancel or switch to Buyer Pickup, {unanswered} unanswered "
            "cancelled."
        )
        lapsed = lapse_uncollected_pickups()
        self.stdout.write(f"Uncollected Buyer Pickups: {lapsed} lapsed.")
        payouts = process_payouts()
        self.stdout.write(
            "Payouts: {released} released, {sent} sent, {resent} resent.".format(
                **payouts
            )
        )
