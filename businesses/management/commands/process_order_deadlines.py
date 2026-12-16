"""Act on v3 Order deadlines. Schedule it often (every 15 minutes).

1. Lapse unpaid Accepted Orders (ticket 10). Since the Buyer pays on receipt
   (tickets 39-40) nothing lapses; ticket 41 removes this step.
2. Complete Arrived Orders paid first whose Buyer neither confirmed nor
   reported a problem within 24 hours (ticket 22). An Order paid on arrival
   completes only when its Payment clears, so this skips it.
3. The payment window (ticket 43): remind Buyers 4 hours before their 24
   hours to pay run out; when they run out, give the Buyer a Strike and
   alert Staff, once per Order.
4. Open Deliveries (ticket 23): alert Staff about those nobody chose for 48
   hours, and on the Pickup Date offer the Buyer cancelling or Buyer Pickup.
5. Refunds (tickets 23-24): send pending ones, resend interrupted ones.
6. Payouts (ticket 19): release Preorder Payouts whose Crop is Ready for
   Delivery and Payouts whose recipient has since added a Payout number, send
   anything pending, and resend attempts that were interrupted.

Safe to run concurrently or repeatedly: each Order and Payout is locked and
re-checked before it changes, and a resent Payout reuses its idempotency key.
"""

from django.core.management.base import BaseCommand

from businesses.completion import complete_due_arrivals
from businesses.order_flow import lapse_due_orders
from businesses.payment_window import flag_overdue_payments, remind_due_payments
from movers.releases import alert_unchosen, offer_unchosen_choice
from payments.payouts import process_payouts
from payments.refunds import process_refunds


class Command(BaseCommand):
    help = (
        "Lapse unpaid v3 Orders, complete arrived ones, send due Payouts and run "
        "the other deadlines."
    )

    def handle(self, *args, **options):
        lapsed = lapse_due_orders()
        self.stdout.write(f"Lapsed {lapsed} unpaid order(s).")
        completed = complete_due_arrivals()
        self.stdout.write(f"Completed {completed} arrived order(s).")
        reminded = remind_due_payments()
        overdue = flag_overdue_payments()
        self.stdout.write(
            f"Payments: {reminded} Buyer(s) reminded, {overdue} overdue order(s) "
            "flagged to Staff."
        )
        alerted = alert_unchosen()
        offered = offer_unchosen_choice()
        self.stdout.write(
            f"Open Deliveries: {alerted} flagged to Staff, {offered} Buyers asked "
            "to cancel or switch to Buyer Pickup."
        )
        refunds = process_refunds()
        self.stdout.write("Refunds: {sent} sent, {resent} resent.".format(**refunds))
        payouts = process_payouts()
        self.stdout.write(
            "Payouts: {released} released, {sent} sent, {resent} resent.".format(
                **payouts
            )
        )
