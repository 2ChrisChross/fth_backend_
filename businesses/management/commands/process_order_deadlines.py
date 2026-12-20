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
4. Ratings Due (capstone tickets 40 and 41): from 08:00 in Manila, text
   each SMS-only Farmer with Ratings Due the Orders to rate, once a day;
   then, on day 3 after an Order completed, send ``rating.due`` once to each
   person still owing a Rating on it. Nobody gets more than one Ratings Due
   text a day.

Safe to run concurrently or repeatedly: each Order and Payout is locked and
re-checked before it changes, and a resent Payout reuses its idempotency key.

Fails safe and visible (ops-safety ticket 01): every sweep runs even if an
earlier one raises. Each failure is logged with its traceback (to stderr, see
LOGGING in settings), and the command ends in an error, so the exit code is
non-zero and the scheduler marks the run failed.
"""

import logging

from django.core.management.base import BaseCommand, CommandError

from businesses.lapses import lapse_uncollected_pickups
from businesses.payment_window import flag_overdue_payments, remind_due_payments
from businesses.ratings_due import remind_due
from farmers.sms_ratings import text_ratings_due
from movers.releases import alert_unchosen, cancel_unanswered, offer_unchosen_choice
from payments.payouts import process_payouts

logger = logging.getLogger(__name__)


def sweeps():
    """Each sweep's name (as logged and reported) and the function that runs
    it, in order. Looked up per run, so a test can make one of them fail."""
    return (
        ("payment reminders", remind_due_payments),
        ("overdue payments", flag_overdue_payments),
        ("unchosen Delivery alerts", alert_unchosen),
        ("unchosen Delivery offers", offer_unchosen_choice),
        ("unanswered Delivery offers", cancel_unanswered),
        ("uncollected Buyer Pickups", lapse_uncollected_pickups),
        ("Payouts", process_payouts),
        # Before the day-3 reminders, so an SMS-only Farmer's one text that
        # day lists every Order due, the new one too (capstone ticket 41).
        ("Ratings Due texts", text_ratings_due),
        ("Ratings Due reminders", remind_due),
    )


# One summary line per group of sweeps, written when the whole group ran.
REPORTS = (
    (
        ("payment reminders", "overdue payments"),
        "Payments: {0} Buyer(s) reminded, {1} overdue order(s) flagged to Staff.",
    ),
    (
        (
            "unchosen Delivery alerts",
            "unchosen Delivery offers",
            "unanswered Delivery offers",
        ),
        "Open Deliveries: {0} flagged to Staff, {1} Buyers asked to cancel or "
        "switch to Buyer Pickup, {2} unanswered cancelled.",
    ),
    (("uncollected Buyer Pickups",), "Uncollected Buyer Pickups: {0} lapsed."),
    (
        ("Payouts",),
        "Payouts: {0[released]} released, {0[sent]} sent, {0[resent]} resent.",
    ),
    (("Ratings Due texts",), "Ratings Due texts: {0} SMS-only Farmer(s) texted."),
    (("Ratings Due reminders",), "Ratings Due: {0} reminder(s) sent."),
)


class Command(BaseCommand):
    help = (
        "Remind and flag unpaid Orders, flag unchosen Open Deliveries, cancel "
        "those whose Buyer never answered, lapse "
        "uncollected Buyer Pickups, send due Payouts, remind people with "
        "Ratings Due, and run the other v3 Order deadlines."
    )

    def handle(self, *args, **options):
        results, failed = {}, []
        planned = sweeps()
        for name, sweep in planned:
            try:
                results[name] = sweep()
            except Exception:  # keep going; report and fail at the end
                logger.exception("Deadline sweep %s failed", name)
                self.stderr.write(f"{name} failed; the traceback is in the log.")
                failed.append(name)
        for names, line in REPORTS:
            if all(name in results for name in names):
                self.stdout.write(line.format(*(results[name] for name in names)))
        if failed:
            raise CommandError(
                f"{len(failed)} of {len(planned)} deadline sweeps failed: "
                + ", ".join(failed)
            )
        self.stdout.write(f"All {len(planned)} deadline sweeps ran.")
