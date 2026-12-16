"""Act on v3 Order deadlines. Schedule it often (every 15 minutes).

1. Lapse Accepted Orders not paid within 24 hours of acceptance and release
   their stock (ticket 10).
2. Complete Arrived Orders whose Buyer neither confirmed nor reported a
   problem within 24 hours; this schedules the Delivery Fee Payout (ticket 22).
3. Open Deliveries (ticket 23): alert Staff about those nobody chose for 48
   hours, and on the Pickup Date offer the Buyer a refund or Buyer Pickup.
4. Refunds (tickets 23-24): send pending ones, resend interrupted ones.
5. Payouts (ticket 19): release Preorder Payouts whose Crop is Ready for
   Delivery and Payouts whose recipient has since added a Payout number, send
   anything pending, and resend attempts that were interrupted.

Safe to run concurrently or repeatedly: each Order and Payout is locked and
re-checked before it changes, and a resent Payout reuses its idempotency key.
"""

from django.core.management.base import BaseCommand

from businesses.completion import complete_due_arrivals
from businesses.order_flow import lapse_due_orders
from movers.releases import alert_unclaimed, offer_unclaimed_choice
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
        alerted = alert_unclaimed()
        offered = offer_unclaimed_choice()
        self.stdout.write(
            f"Open Deliveries: {alerted} flagged to Staff, {offered} Buyers asked "
            "to choose a refund or Buyer Pickup."
        )
        refunds = process_refunds()
        self.stdout.write("Refunds: {sent} sent, {resent} resent.".format(**refunds))
        payouts = process_payouts()
        self.stdout.write(
            "Payouts: {released} released, {sent} sent, {resent} resent.".format(
                **payouts
            )
        )
