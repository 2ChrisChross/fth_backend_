"""Every SMS text Farm to Home sends, by message id and language (ADR 0008).

``CATALOGUE`` holds one dict per language, keyed by message id. English
(``en``) is the only language now and must have every message; two more
languages come later. Adding one means adding a dict here, nothing else:
``languages()`` (what an Account may choose) comes from these keys, and a
message a language lacks yet is sent in English.

Command words (HELP, ORDERS, YES, LIST, ...) are the same in every language,
so a translation keeps them as they are.

``render`` fills a message with values. Texts must fit one SMS: at most 160
characters of plain ASCII (GSM 7-bit; one "₱" or "ñ" would make the phone
network send the text as Unicode, with 70 characters per text). So values
are made plain ASCII ("Peñaranda" becomes "Penaranda") and money is written
"P49.00". Names and notes are cut to fit; numbers are never cut.
``shared/test_sms_catalogue.py`` renders every English message with the
longest realistic values.
"""

import string
import unicodedata

DEFAULT_LANGUAGE = "en"
SMS_LIMIT = 160

# The longest a free-text value may be in a text; render() cuts more if the
# whole text would still be too long. Other placeholders are numbers, dates
# and codes, which are never cut.
TEXT_WIDTHS = {
    "crop": 20,
    "name": 24,
    "farm": 24,
    "reason": 40,
    "note": 30,
    "word": 12,
    "status": 12,
    "change": 12,
    "detail": 120,
    "items": 150,
    "farms": 150,
}
SHORTEST = 3
# Printable ASCII that a GSM phone shows as one character.
_NOT_GSM_BASIC = str.maketrans("", "", "[]{}~^\\|`")

CATALOGUE = {
    "en": {
        # Notifications (shared/sms_notifications.py), by notification kind.
        "order.proposed": (
            "FTH Order {order}: {name} proposes {kg}kg {crop} at P{price}/kg. "
            "Reply ACCEPT {order} MM/DD (pickup date) or DECLINE {order}"
        ),
        "order.accepted": (
            "FTH Order {order}: {kg}kg {crop} was accepted. Pickup {date}. "
            "You pay P{amount} once you have it."
        ),
        "order.declined": "FTH Order {order}: {kg}kg {crop} was declined. {reason}",
        "order.withdrawn": "FTH Order {order}: the Buyer withdrew {kg}kg {crop}.",
        "order.cancelled": (
            "FTH Order {order}: {kg}kg {crop} was cancelled. See the app for why."
        ),
        "order.picked_up": (
            "FTH Order {order}: your {kg}kg {crop} was picked up and is on its way."
        ),
        "order.payment_requested": (
            "FTH Order {order}: {kg}kg {crop} is with you. Pay P{amount} with "
            "GCash in the app, or report a problem there."
        ),
        "order.completed": "FTH Order {order}: {kg}kg {crop} is complete. Thank you.",
        # Ticket 28: the owner's words, never a promise of a faster pickup.
        "order.shared_pickup_suggested": (
            "FTH Order {order}: Nearby Farms ship there too. Orders open to "
            "shared pickup are shown to Movers first, so yours may be picked up "
            "sooner. Reply SHARE {order}"
        ),
        # Capstone ticket 37, with how to rate by text (ticket 41).
        "order.rate_requested": (
            "FTH Order {order}: how did {kg}kg {crop} go? Rate it by {date}: "
            "reply RATE {order} 5 (1-5 stars). Ratings help everyone on Farm to "
            "Home."
        ),
        # Capstone ticket 40, the day-3 reminder, and ticket 41's text a day to
        # SMS-only Farmers while one Order has Ratings Due.
        "rating.due": (
            "FTH Order {order}: please rate {kg}kg {crop} by {date} to keep using "
            "Farm to Home. Reply RATE {order} 5 (1-5 stars) or SKIP {order}."
        ),
        # Ticket 41: the text a day while several Orders have Ratings Due.
        "rating.due_many": (
            "FTH: Please rate Orders {items} to keep using Farm to Home. Reply "
            "RATE <Order no.> 5 (1-5 stars) or SKIP <Order no.>, or SKIP ALL."
        ),
        "delivery.chosen": "FTH Order {order}: {name} will carry {kg}kg {crop}.",
        "payout.sent": (
            "FTH: Payout of P{amount} for Order {order} was sent to your GCash."
        ),
        # Capstone ticket 43: Staff decided a Proposed Crop Type.
        "crop_type.approved": (
            "FTH: Staff approved {name} as a crop type. List it in the app or "
            "reply LIST {name} <kg> <price>"
        ),
        "crop_type.rejected": (
            "FTH: Staff did not approve the crop type {crop}: {reason}. It can't "
            "be listed."
        ),
        "crop_type.matched": (
            "FTH: Your crop type {crop} is now {name}. Your Crops use it: reply "
            "LIST {name} <kg> <price> to list."
        ),
        # Capstone ticket 48: a Farm registered without a map pin.
        "map_pin.missing": (
            "FTH: {farm} has no map pin yet, so it can't be listed. Add the pin "
            "in the app, or call Farm to Home and Staff will add it."
        ),
        # Replies to SMS Commands (shared/sms_inbound.py, ticket 16).
        "reply.help": (
            "FTH commands: ORDERS ACCEPT DECLINE PICKED SHARE NOSHARE LIST STOCK "
            "PRICE EXP SUGGEST RATE SKIP. Send HELP and one, e.g. HELP RATE. "
            "Confirm with YES."
        ),
        "reply.help_other": (
            "FTH texts you updates on your Orders. Commands by text are for "
            "Farmers. Change your texts in the app under Profile."
        ),
        "reply.farmers_only": (
            "FTH: Commands by text are for Farmers. Please use the app for this."
        ),
        "reply.unknown": "FTH: {word} is not a command. Send HELP for the list.",
        "reply.unknown_sender": (
            "FTH: This number is not on a verified Farm to Home Account. To "
            "register, use the app or ask Farm to Home Staff. Got a code letter? "
            "Send VERIFY and the code."
        ),
        "reply.error": (
            "FTH: Something went wrong and nothing was changed. Please try again later."
        ),
        "reply.code_none_open": (
            "FTH: There is nothing to confirm. Codes last 10 minutes; send the "
            "command again for a new one."
        ),
        "reply.code_wrong": (
            "FTH: That code is not right. Reply YES and the 4-digit code we texted you."
        ),
        "reply.code_expired": (
            "FTH: That code has expired and nothing was changed. Send the "
            "command again for a new one."
        ),
        "reply.code_cancelled": (
            "FTH: Too many wrong codes, so nothing was changed. Send the command "
            "again for a new code."
        ),
        "usage.yes": (
            "FTH: To confirm a change, reply YES and the 4-digit code we texted "
            "you, e.g. YES 4821."
        ),
        "usage.orders": (
            "FTH: Send ORDERS for your proposed and accepted Orders: number, "
            "crop, kg, price, the Pickup Date once accepted, and what you can "
            "reply."
        ),
        "orders.none": "FTH: You have no proposed or accepted Orders.",
        "orders.list": "FTH Orders: {items}",
        "orders.list_more": "FTH {count} Orders, newest: {items}. More in the app.",
        "orders.item_proposed": "{order} {crop} {kg}kg P{price} new",
        "orders.item_accepted": "{order} {crop} {kg}kg P{price} pickup {date}",
        # An Order with the SMS Commands the Farmer can send for it now
        # (architecture ticket 10). {steps} is never cut.
        "orders.item_proposed_next": "{order} {crop} {kg}kg P{price}: {steps}",
        "orders.item_accepted_next": (
            "{order} {crop} {kg}kg P{price} pickup {date}: {steps}"
        ),
        "orders.step_accept": "ACCEPT {order} MM/DD",
        "orders.step_decline": "DECLINE {order}",
        "orders.step_picked": "PICKED {order}",
        "orders.steps_or": "{steps} or {step}",
        "reply.not_done": "FTH: Not done: {detail}",
        # Listings, stock and expenses (farmers/sms_commands.py, ticket 17).
        "usage.list": (
            "FTH: Send LIST <crop> <kg> <price per kg>, e.g. LIST tomato 100 45. "
            "With several Farms add the Farm, e.g. LIST tomato 100 45 F12."
        ),
        "usage.stock": (
            "FTH: Send STOCK <Listing no.> <kg> to set the stock for sale, e.g. "
            "STOCK 12 80. Accepted Preorders take theirs first."
        ),
        "usage.price": (
            "FTH: Send PRICE <Listing no.> <price per kg>, e.g. PRICE 12 52."
        ),
        "usage.exp": (
            "FTH: Send EXP <Listing no.> <amount> <what for>, e.g. EXP 12 350 "
            "fertilizer."
        ),
        "usage.suggest": (
            "FTH: Send SUGGEST <Listing no.> for a price per kg worked out from "
            "your expenses, e.g. SUGGEST 12."
        ),
        "reply.crop_unknown": (
            "FTH: We don't know the crop {crop}. Use its name as in the app, e.g. "
            "LIST tomato 100 45."
        ),
        "reply.no_farm": "FTH: Add your Farm in the app first, then send LIST again.",
        # Capstone ticket 48: a Farm without a map pin can't be listed yet.
        "reply.farm_no_pin": (
            "FTH: {farm} has no map pin yet, so it can't be listed. Add the pin "
            "in the app, or call Farm to Home and Staff will add it."
        ),
        "reply.which_farm": (
            "FTH: Which Farm? Send LIST again ending with one of: {farms}"
        ),
        "reply.farm_unknown": "FTH: You have no Farm F{farm}. Your Farms: {farms}",
        "reply.listing_unknown": (
            "FTH: You have no Listing {listing}. Listing numbers are in the app "
            "and in the reply to LIST."
        ),
        "confirm.list": (
            "FTH: List {kg}kg {crop} at P{price}/kg from {farm}? Reply YES {code} "
            "within 10 min to confirm. Not you? Ignore this."
        ),
        "confirm.stock": (
            "FTH: Set Listing {listing} {crop} stock to {kg}kg? Reply YES {code} "
            "within 10 min to confirm. Not you? Ignore this."
        ),
        "confirm.price": (
            "FTH: Change Listing {listing} {crop} to P{price}/kg? Reply YES {code} "
            "within 10 min to confirm. Not you? Ignore this."
        ),
        "confirm.exp": (
            "FTH: Log P{amount} for {note} on Listing {listing}? Reply YES {code} "
            "within 10 min to confirm. Not you? Ignore this."
        ),
        "done.list": (
            "FTH: Listing {listing} is up: {kg}kg {crop} at P{price}/kg. Change it "
            "with STOCK {listing} <kg> or PRICE {listing} <price>."
        ),
        "done.stock": "FTH: Listing {listing} {crop} now has {kg}kg for sale.",
        "done.price": "FTH: Listing {listing} {crop} is now P{price}/kg.",
        "done.exp": (
            "FTH: Logged P{amount} for {note} on Listing {listing}. Expenses so "
            "far: P{total}."
        ),
        "suggest.price": (
            "FTH Listing {listing} {crop}: suggested P{suggested}/kg from P{total} "
            "of expenses over {kg}kg expected. An estimate, not a set price."
        ),
        "suggest.no_expenses": (
            "FTH Listing {listing}: no expenses yet. Log them with EXP {listing} "
            "<amount> <what for>, then send SUGGEST {listing}."
        ),
        # Orders (farmers/sms_commands.py, ticket 18).
        "usage.accept": (
            "FTH: Send ACCEPT <Order no.> <pickup date>, e.g. ACCEPT 12 12/24 or "
            "ACCEPT 12 2026-12-24."
        ),
        "usage.decline": (
            "FTH: Send DECLINE <Order no.> and a reason if you like, e.g. "
            "DECLINE 12 sold out."
        ),
        "usage.picked": (
            "FTH: Send PICKED <Order no.> when the Buyer collects it or you set "
            "off with it, e.g. PICKED 12."
        ),
        "reply.arrived_in_app": (
            "FTH: Mark an Order Arrived in the app; it needs a photo of the "
            "produce at the Business."
        ),
        "reply.order_unknown": (
            "FTH: You have no Order {order}. Send ORDERS for your open Orders."
        ),
        "reply.order_status": (
            "FTH: Order {order} is {status}, so it can't be {change}. Send "
            "ORDERS for your open Orders."
        ),
        "reply.mover_picks_up": (
            "FTH: A Mover carries Order {order}; the Mover marks it Picked Up."
        ),
        "confirm.accept": (
            "FTH: Accept Order {order}: {kg}kg {crop} at P{price}/kg, pickup "
            "{date}? Reply YES {code} within 10 min to confirm."
        ),
        "confirm.decline": (
            "FTH: Decline Order {order}: {kg}kg {crop} from {name}? Reply YES "
            "{code} within 10 min to confirm."
        ),
        "confirm.collected": (
            "FTH: Did the Buyer collect Order {order}: {kg}kg {crop}? Reply YES "
            "{code} within 10 min and we ask them to pay P{amount}."
        ),
        "confirm.picked": (
            "FTH: Set off with Order {order}: {kg}kg {crop}? Reply YES {code} "
            "within 10 min to mark it Picked Up."
        ),
        # Shared pickup (farmers/sms_commands.py, ticket 28).
        "usage.share": (
            "FTH: Send SHARE <Order no.> so a Mover may carry an Accepted Order "
            "with Orders from nearby Farms, e.g. SHARE 12. NOSHARE 12 undoes it."
        ),
        "usage.noshare": (
            "FTH: Send NOSHARE <Order no.> to stop an Order travelling with "
            "Orders from nearby Farms, e.g. NOSHARE 12. SHARE 12 opens it again."
        ),
        "reply.not_shareable": (
            "FTH: Order {order} can't be shared. Only an Accepted Order a Mover "
            "carries can be, before it is picked up."
        ),
        "reply.share_already": (
            "FTH Order {order} is already open to shared pickup. Send NOSHARE "
            "{order} to undo it."
        ),
        "reply.noshare_already": (
            "FTH Order {order} is not open to shared pickup. Send SHARE {order} "
            "to open it."
        ),
        "confirm.share": (
            "FTH: Open Order {order}: {kg}kg {crop} to shared pickup with nearby "
            "Farms? Reply YES {code} within 10 min to confirm. Not you? Ignore "
            "this."
        ),
        "confirm.noshare": (
            "FTH: Close Order {order}: {kg}kg {crop} to shared pickup? Reply YES "
            "{code} within 10 min to confirm. Not you? Ignore this."
        ),
        "done.share": (
            "FTH Order {order} is open to shared pickup. Orders open to shared "
            "pickup are shown to Movers first, so yours may be picked up sooner."
        ),
        "done.noshare": (
            "FTH Order {order} is no longer open to shared pickup. Send SHARE "
            "{order} to open it again."
        ),
        "done.accept": "FTH Order {order} accepted: pickup {date}. The Buyer is told.",
        "done.decline": "FTH Order {order} declined. The Buyer is told.",
        "done.collected": (
            "FTH Order {order} collected. The Buyer is asked to pay P{amount}."
        ),
        "done.picked": (
            "FTH Order {order} is Picked Up. Mark it Arrived in the app, with a "
            "photo, at the Business."
        ),
        # Ratings by text (farmers/sms_commands.py, ticket 41).
        "usage.rate": (
            "FTH: Send RATE <Order no.> <1-5 stars> to rate the Buyer, e.g. RATE "
            "12 5. RATE 12 MOVER 5 rates the Mover. Within 7 days of completion."
        ),
        "usage.skip": (
            "FTH: Send SKIP <Order no.> to answer No opinion for everyone you "
            "have not rated on it, e.g. SKIP 12. SKIP ALL skips every Order due."
        ),
        "rating.first": (
            "FTH: Please rate Order {order} first: reply RATE {order} 5 (1-5 "
            "stars) or SKIP {order}. Then send your command again. Ratings help "
            "everyone."
        ),
        "rating.first_many": (
            "FTH: Please rate Orders {items} first: reply RATE <Order no.> 5 (1-5 "
            "stars) or SKIP <Order no.>, or SKIP ALL. Then send it again."
        ),
        "reply.rate_not_completed": (
            "FTH: Order {order} can be rated once it is Completed."
        ),
        "reply.rate_closed": (
            "FTH: The 7 days to rate Order {order} have ended, so it can no "
            "longer be rated or skipped."
        ),
        "reply.rate_no_mover": (
            "FTH: No Mover carried Order {order}. Rate the Buyer with RATE "
            "{order} <1-5 stars>."
        ),
        "reply.rate_skipped": (
            "FTH: You skipped the {party} on Order {order}. A skip is final, so "
            "it can no longer be rated."
        ),
        "reply.rate_fixed": (
            "FTH: Your Rating of the {party} on Order {order} is revealed now, so "
            "it can no longer be changed."
        ),
        "reply.skip_nothing": (
            "FTH: You have answered everyone on Order {order}. Thank you!"
        ),
        "reply.skip_all_nothing": (
            "FTH: You have no Orders waiting for a Rating. Thank you!"
        ),
        "confirm.rate": (
            "FTH: Give {name}, the {party} on Order {order}, {stars} of 5 stars? "
            "Reply YES {code} within 10 min to confirm. Not you? Ignore this."
        ),
        # The "Are you sure?" step of a skip (ticket 40), gently.
        "confirm.skip": (
            "FTH: Ratings help everyone on Farm to Home and we really appreciate "
            "them. Reply YES {code} within 10 min to skip Order {order} anyway."
        ),
        "confirm.skip_all": (
            "FTH: Ratings help everyone on Farm to Home and we really appreciate "
            "them. Reply YES {code} within 10 min to skip all {count} Orders "
            "anyway."
        ),
        "done.rate": (
            "FTH: Thank you! You gave the {party} on Order {order} {stars} of 5 "
            "stars. Ratings help everyone on Farm to Home."
        ),
        "done.rate_then_mover": (
            "FTH: Thank you! You gave the Buyer on Order {order} {stars} of 5 "
            "stars. Now the Mover: reply RATE {order} MOVER 5 (1-5 stars)."
        ),
        "done.rate_then_buyer": (
            "FTH: Thank you! You gave the Mover on Order {order} {stars} of 5 "
            "stars. Now the Buyer: reply RATE {order} 5 (1-5 stars)."
        ),
        "done.skip": (
            "FTH: Order {order} skipped: No opinion for everyone you had not "
            "rated on it. Thank you."
        ),
        "done.skip_all": (
            "FTH: {count} Order(s) skipped: No opinion for everyone you had not "
            "rated on them. Thank you."
        ),
        # Verifying by text (farmers/sms_commands.py, ticket 19).
        "usage.verify": (
            "FTH: Send VERIFY and the Verification Code from your letter, e.g. "
            "VERIFY ABCD-2345."
        ),
        "verify.done": (
            "FTH: Your Account is Verified. Send HELP for the commands you can "
            "text, e.g. ORDERS."
        ),
        "verify.already": (
            "FTH: Your Account is already Verified. Send HELP for the commands."
        ),
        "verify.wrong": (
            "FTH: That code is not right, has expired or was not mailed yet. "
            "Check your letter, then send VERIFY and the code again."
        ),
        "verify.documents": (
            "FTH: Staff asked you for more documents. Send them first, or ask "
            "Staff for help, then send VERIFY and your code again."
        ),
        "verify.too_many": (
            "FTH: Too many tries. Wait an hour, then send VERIFY and your code again."
        ),
        "suggest.no_quantity": (
            "FTH Listing {listing}: set the expected harvest in the app first, "
            "then send SUGGEST {listing}."
        ),
    },
}


def languages():
    """The SMS languages an Account may choose: those in the catalogue."""
    return sorted(CATALOGUE)


def template(message_id, language=DEFAULT_LANGUAGE):
    """The message in ``language``, or in English if that language lacks it.
    An id English lacks is a programming error (KeyError)."""
    messages = CATALOGUE.get(language) or {}
    return messages.get(message_id) or CATALOGUE[DEFAULT_LANGUAGE][message_id]


def plain(value):
    """``value`` as printable plain ASCII on one line."""
    text = unicodedata.normalize("NFKD", str(value))
    text = text.encode("ascii", "ignore").decode("ascii").translate(_NOT_GSM_BASIC)
    return " ".join("".join(c for c in text if c.isprintable()).split())


def cut(value, width):
    return value[:width].rstrip(" ,;:-")


def render(message_id, language=DEFAULT_LANGUAGE, **values):
    """The text of ``message_id`` with ``values``, at most 160 characters of
    plain ASCII. Free text is cut to its width, then the longest is cut
    further while the text is too long."""
    pattern = template(message_id, language)
    names = {name for _, name, _, _ in string.Formatter().parse(pattern) if name}
    filled = {name: plain(values.get(name, "")) for name in names}
    for name in names & set(TEXT_WIDTHS):
        filled[name] = cut(filled[name], TEXT_WIDTHS[name])
    text = pattern.format(**filled)
    while len(text) > SMS_LIMIT:
        cuttable = [n for n in names & set(TEXT_WIDTHS) if len(filled[n]) > SHORTEST]
        if not cuttable:
            break
        longest = max(cuttable, key=lambda n: len(filled[n]))
        over = len(text) - SMS_LIMIT
        filled[longest] = cut(
            filled[longest], max(SHORTEST, len(filled[longest]) - over)
        )
        text = pattern.format(**filled)
    return " ".join(text.split())[:SMS_LIMIT]
