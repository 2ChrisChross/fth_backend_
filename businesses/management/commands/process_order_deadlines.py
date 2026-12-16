"""Act on v3 Order deadlines. Schedule it often (every 15 minutes).

The Buyer pays on receipt (ADR 0005), so nothing lapses unpaid and nothing
completes by itself: an Order completes only when its Payment clears
(ticket 41 removed tickets 10 and 22's sweeps).

1. Open Deliveries (ticket 23): alert Staff about those nobody chose for 48
   hours, and on the Pickup Date offer the Buyer cancelling or Buyer Pickup.
   Uncollected Buyer Pickups (ticket 45): lapse those not Picked Up within 3
   days after their Pickup Date, with a Strike for the Buyer.
2. Refunds (tickets 23-24): send pending ones, resend interrupted ones.
3. Payouts (ticket 19): release Payouts whose recipient has since added a
   Payout number, send anything pending, and resend attempts that were
   interrupted.

Safe to run concurrently or repeatedly: each Order and Payout is locked and
re-checked before it changes, and a resent Payout reuses its idempotency key.
"""

from django.core.management.base import BaseCommand

from businesses.lapses import lapse_uncollected_pickups
from movers.releases import alert_unchosen, offer_unchosen_choice
from payments.payouts import process_payouts
from payments.refunds import process_refunds


class Command(BaseCommand):
    help = (
        "Flag unchosen Open Deliveries, lapse uncollected Buyer Pickups, send "
        "due Payouts and refunds, and run the other v3 Order deadlines."
    )

    def handle(self, *args, **options):
        alerted = alert_unchosen()
        offered = offer_unchosen_choice()
        self.stdout.write(
            f"Open Deliveries: {alerted} flagged to Staff, {offered} Buyers asked "
            "to cancel or switch to Buyer Pickup."
        )
        lapsed = lapse_uncollected_pickups()
        self.stdout.write(f"Uncollected Buyer Pickups: {lapsed} lapsed.")
        refunds = process_refunds()
        self.stdout.write("Refunds: {sent} sent, {resent} resent.".format(**refunds))
        payouts = process_payouts()
        self.stdout.write(
            "Payouts: {released} released, {sent} sent, {resent} resent.".format(
                **payouts
            )
        )
