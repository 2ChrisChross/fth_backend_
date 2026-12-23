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
        # Order events texted since architecture ticket 06 (businesses/
        # order_notices.py says who gets which).
        "order.lapsed": (
            "FTH Order {order}: you did not collect {kg}kg {crop} within 3 days, "
            "so it lapsed and you have a Strike. Nothing is owed. See the app."
        ),
        "order.lapsed_farmer": (
            "FTH Order {order}: {name} did not collect {kg}kg {crop} within 3 "
            "days, so it lapsed. The stock is back on your Crop."
        ),
        "order.problem": (
            "FTH Order {order}: {name} reported a problem with {kg}kg {crop}. "
            "Farm to Home Staff will review it and settle what they pay."
        ),
        "order.problem_settled": (
            "FTH Order {order}: Staff settled your problem with {kg}kg {crop}. "
            "Pay P{amount} instead of P{full} with GCash in the app within 24 hours."
        ),
        "order.problem_settled_free": (
            "FTH Order {order}: Staff settled your problem with {kg}kg {crop}. "
            "You pay nothing, and the Order is complete."
        ),
        "order.problem_settled_farmer": (
            "FTH Order {order}: Staff settled the problem {name} reported. Your "
            "Payout is P{farmer_payout} once they pay."
        ),
        "order.problem_settled_mover": (
            "FTH Order {order}: Staff settled the problem {name} reported. Your "
            "Delivery Fee Payout is P{fee_payout} once they pay."
        ),
        "order.problem_settled_no_payout": (
            "FTH Order {order}: Staff settled the problem {name} reported. They "
            "pay nothing, so no Payout is made."
        ),
        "order.unpaid": (
            "FTH Order {order}: you never paid P{amount} for {kg}kg {crop}, so it "
            "is closed as Unpaid. No new Orders until Farm to Home lifts the block."
        ),
        "order.unpaid_no_payout": (
            "FTH Order {order}: {name} never paid for {kg}kg {crop}, so Farm to "
            "Home closed it as Unpaid. No Payout is made."
        ),
        "delivery.released": (
            "FTH Order {order}: {name} can no longer carry {kg}kg {crop}. It is "
            "open for other Movers to choose."
        ),
        "delivery.unchosen": (
            "FTH Order {order}: no Mover chose {kg}kg {crop}. In the app, cancel "
            "it or collect it yourself, with no Delivery Fee. No answer in 2 days: "
            "cancelled free."
        ),
        "delivery.unchosen_farmer": (
            "FTH Order {order}: no Mover chose {kg}kg {crop}. {name} will cancel "
            "it or collect it from your Farm."
        ),
        "delivery.unchosen_pickup": (
            "FTH Order {order}: {name} will collect {kg}kg {crop} from your Farm. "
            "Reply PICKED {order} when they do."
        ),
        "preorder.short": (
            "FTH: Your {crop} harvest is short of Preorders {items}. Farm to Home "
            "Staff will contact you to settle it."
        ),
        "preorder.short_buyer": (
            "FTH Order {order}: the {crop} harvest is short. It covers {taken}kg "
            "of your {kg}kg Preorder. Farm to Home Staff will contact you."
        ),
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
            "PRICE OFF ON EXP SUGGEST RATE SKIP. Send HELP and one, e.g. HELP RATE. "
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
            "reply. ORDERS 2 for more."
        ),
        "orders.none": "FTH: You have no proposed or accepted Orders.",
        "orders.list": "FTH Orders: {items}",
        # More than fit one Text: ORDERS 2, ORDERS 3... show the rest, as many
        # a Text (architecture ticket 12). {next} is the next page's number.
        "orders.list_more": "FTH {count} Orders, newest: {items}. More: ORDERS {next}",
        "orders.page_more": (
            "FTH {count} Orders, page {page}: {items}. More: ORDERS {next}"
        ),
        "orders.page_last": "FTH {count} Orders, page {page}: {items}",
        "orders.page_none": (
            "FTH: No page {page}: your Orders end on page {pages}. Send ORDERS "
            "for the newest."
        ),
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
        # Architecture ticket 08: taking a Listing down by text.
        "usage.off": (
            "FTH: Send OFF <Listing no.> to take a Listing off sale, e.g. OFF 12. "
            "Orders already made on it carry on."
        ),
        # Architecture ticket 12: putting it back on sale by text.
        "usage.on": (
            "FTH: Send ON <Listing no.> to put a Listing you took off sale back "
            "on sale, e.g. ON 12."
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
        "confirm.off": (
            "FTH: Take Listing {listing} {crop} off sale? Buyers can't order it "
            "then. Reply YES {code} within 10 min to confirm. Not you? Ignore this."
        ),
        "confirm.on": (
            "FTH: Put Listing {listing} {crop} back on sale? Buyers can order it "
            "then. Reply YES {code} within 10 min to confirm. Not you? Ignore this."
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
        # STOCK and PRICE leave a hidden Listing hidden; ON puts it back on
        # sale (architecture ticket 12). done.price never says "for sale".
        "done.stock_hidden": (
            "FTH: Stock saved: Listing {listing} {crop} has {kg}kg. It is still "
            "off sale; to sell it, send ON {listing}."
        ),
        "done.price": "FTH: Listing {listing} {crop} is now P{price}/kg.",
        "done.off": (
            "FTH: Listing {listing} {crop} is off sale. Orders already made carry "
            "on. To sell it again, send ON {listing} or put it on sale in the app."
        ),
        "reply.off_already": (
            "FTH: Listing {listing} {crop} is already off sale. To sell it again, "
            "send ON {listing} or put it on sale in the app."
        ),
        "done.on": (
            "FTH: Listing {listing} {crop} is on sale again: {kg}kg at P{price}/kg."
        ),
        "reply.on_already": (
            "FTH: Listing {listing} {crop} is already on sale. To take it off "
            "sale, send OFF {listing}."
        ),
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


# The in-app wording of Order notices (architecture ticket 06, Q35): the
# title and body of each party's notification of an Order event, and the
# parts some are built from (``notice.part.*``). Push shows the same words
# (ADR 0010). Ids are ``notice.<event>.<party>.title`` and ``.body``;
# ``businesses/order_notices.py`` says who is told of which event. English
# only for now. Unlike a Text, in-app wording is never cut and keeps "₱".
IN_APP = {
    "en": {
        # Proposed, Accepted, Declined.
        "notice.proposed.farmer.title": (
            "{Buyer} proposed an order of {kg} kg of {crop}"
        ),
        "notice.proposed.farmer.body": (
            "Order #{order} at ₱{price}/kg. Accept or decline it."
        ),
        "notice.accepted.buyer.title": (
            "{Farmer} accepted your order of {kg} kg of {crop}"
        ),
        "notice.accepted.buyer.body": "Order #{order}: pickup on {pickup}. {to_pay}",
        "notice.part.pay_once_arrived": "You pay ₱{amount} once it has arrived.",
        "notice.part.pay_once_collected": (
            "Collect it at the Farm; you pay ₱{amount} once you have collected it."
        ),
        "notice.declined.buyer.title": (
            "{Farmer} declined your order of {kg} kg of {crop}"
        ),
        "notice.declined.buyer.body": "Order #{order}.{because}",
        "notice.part.reason": " Reason: {reason}",
        # Carried, collected and paid for.
        "notice.collected.buyer.title": "Pay for Order #{order}",
        "notice.collected.buyer.body": (
            "You collected {kg} kg of {crop} from {farmer}. Pay ₱{amount} with "
            "GCash from your Orders."
        ),
        "notice.picked_up.buyer.title": "{Carrier} picked up your {kg} kg of {crop}",
        "notice.picked_up.buyer.body": "Order #{order} has left {farm}.",
        "notice.picked_up.farmer.title": "{Carrier} picked up Order #{order}",
        "notice.picked_up.farmer.body": "{kg} kg of {crop} has left {farm}.",
        "notice.arrived.buyer.title": (
            "{Carrier} delivered your {kg} kg of {crop}: pay for it"
        ),
        "notice.arrived.buyer.body": (
            "Order #{order} arrived. Pay ₱{amount} with GCash from your Orders, "
            "or report a problem."
        ),
        "notice.completed.buyer.title": "Order #{order} completed",
        "notice.completed.buyer.body": (
            "Your order of {kg} kg of {crop} from {farmer} is complete."
        ),
        "notice.completed.farmer.title": "Order #{order} completed",
        "notice.completed.farmer.body": (
            "{Buyer_s} order of {kg} kg of {crop} is complete."
        ),
        "notice.completed.mover.title": "Order #{order} completed",
        "notice.completed.mover.body": (
            "{Buyer_s} order of {kg} kg of {crop} from {farmer} is complete."
        ),
        # The endings.
        "notice.withdrawn.farmer.title": (
            "{Buyer} withdrew their order of {kg} kg of {crop}"
        ),
        "notice.withdrawn.farmer.body": "Order #{order}.",
        "notice.withdrawn.mover.title": (
            "{Buyer} withdrew their order of {kg} kg of {crop}"
        ),
        "notice.withdrawn.mover.body": "Order #{order}. You no longer carry it.",
        "notice.cancelled.buyer.title": "Order #{order} cancelled",
        "notice.cancelled.buyer.body": (
            "Your order of {kg} kg of {crop} from {farmer} was cancelled. Nothing "
            "was paid, so nothing is owed.{strike}"
        ),
        # The Strike module's own sentences ({strike_notice}) end it.
        "notice.part.staff_strike": (
            " Staff recorded a Strike against you for this cancellation.{strike_notice}"
        ),
        "notice.cancelled.farmer.title": "Order #{order} cancelled",
        "notice.cancelled.farmer.body": (
            "{Buyer_s} order of {kg} kg of {crop} was cancelled."
        ),
        "notice.cancelled.mover.title": "Order #{order} cancelled",
        "notice.cancelled.mover.body": (
            "{Buyer_s} order of {kg} kg of {crop} was cancelled. You no longer "
            "carry it{no_fee}."
        ),
        "notice.part.no_fee": ", and no Delivery Fee is paid",
        "notice.cancelled_unchosen.buyer.title": "Order #{order} cancelled",
        "notice.cancelled_unchosen.buyer.body": (
            "Your order of {kg} kg of {crop} from {farmer} was cancelled because "
            "no Mover chose its delivery. Nothing was paid, so nothing is owed."
        ),
        "notice.cancelled_unchosen.farmer.title": "Order #{order} cancelled",
        "notice.cancelled_unchosen.farmer.body": (
            "{Buyer_s} order of {kg} kg of {crop} was cancelled because no Mover "
            "chose its delivery."
        ),
        "notice.cancelled_unanswered.buyer.title": "Order #{order} cancelled",
        "notice.cancelled_unanswered.buyer.body": (
            "No Mover chose the delivery of the {kg} kg of {crop}, and you didn't "
            "choose within 2 days to cancel or collect it, so it was cancelled. "
            "It is free: nothing was paid, nothing is owed, and you have no Strike."
        ),
        "notice.cancelled_unanswered.farmer.title": "Order #{order} cancelled",
        "notice.cancelled_unanswered.farmer.body": (
            "No Mover chose the delivery of the {kg} kg of {crop} and {buyer} "
            "didn't answer, so the Order was cancelled. The stock is back on your "
            "Crop."
        ),
        "notice.closed_unpaid.buyer.title": "Order #{order} closed as Unpaid",
        "notice.closed_unpaid.buyer.body": (
            "You never paid for the {kg} kg of {crop}, so Farm to Home closed the "
            "Order as Unpaid. It can no longer be paid, and you can't propose new "
            "Orders until Farm to Home lifts the block."
        ),
        "notice.closed_unpaid.farmer.title": "Order #{order} closed as Unpaid",
        "notice.closed_unpaid.farmer.body": (
            "{Buyer} never paid for the {kg} kg of {crop}, so Farm to Home closed "
            "the Order as Unpaid. No Payout is made."
        ),
        "notice.closed_unpaid.mover.title": "Order #{order} closed as Unpaid",
        "notice.closed_unpaid.mover.body": (
            "{Buyer} never paid for the {kg} kg of {crop}, so Farm to Home closed "
            "the Order as Unpaid. No Payout is made."
        ),
        "notice.lapsed.buyer.title": "Order #{order} lapsed",
        "notice.lapsed.buyer.body": (
            "You didn't collect the {kg} kg of {crop} at {farm} within 3 days "
            "after {since}, so the Order has lapsed and you have a Strike. Nothing "
            "was paid, so nothing is owed.{strike_notice}"
        ),
        "notice.lapsed.farmer.title": "Order #{order} lapsed",
        "notice.lapsed.farmer.body": (
            "{Buyer} didn't collect the {kg} kg of {crop} within 3 days after "
            "{since}. The Order has lapsed and the stock is back on your Crop."
        ),
        "notice.part.since_pickup_date": "the Pickup Date",
        "notice.part.since_switch": "switching to Buyer Pickup",
        # No Mover chose the Delivery: the Buyer switched to Buyer Pickup.
        "notice.switched_to_pickup.farmer.title": (
            "Order #{order} is now a Buyer Pickup"
        ),
        "notice.switched_to_pickup.farmer.body": (
            "{Buyer} will collect the {kg} kg of {crop} from the Farm. Mark it "
            "Picked Up when they do."
        ),
        "notice.switched_to_pickup.buyer.title": "Order #{order} is now a Buyer Pickup",
        "notice.switched_to_pickup.buyer.body": (
            "Collect it from the Farm within 3 days after today. You no longer pay "
            "the ₱{old_fee} Delivery Fee."
        ),
        # A harvest short of its Preorders (ticket 26). The Buyer is told
        # since architecture ticket 06.
        "notice.preorder_short.farmer.title": (
            "Harvest of {crop} is short of its Preorders"
        ),
        "notice.preorder_short.farmer.body": (
            "The stock you entered does not cover your accepted Preorders:\n"
            "{lines}\nFarm to Home Staff will contact you to settle the shortfall."
        ),
        "notice.part.preorder_short_line": (
            "- Order #{order}: {short} kg short of {kg} kg"
        ),
        "notice.preorder_short.buyer.title": (
            "Order #{order}: the harvest is short of your Preorder"
        ),
        "notice.preorder_short.buyer.body": (
            "The harvest of {crop} at {farm} covers {taken} kg of your {kg} kg "
            "Preorder. Farm to Home Staff will contact you to settle the "
            "shortfall."
        ),
        # The payment window (ticket 43).
        "notice.payment_reminder.buyer.title": "Pay for Order #{order} by {pay_by}",
        "notice.payment_reminder.buyer.body": (
            "You have not paid ₱{amount} for your {kg} kg of {crop} yet. Pay with "
            "GCash from your Orders by {pay_by}."
        ),
        "notice.payment_overdue.buyer.title": "Payment for Order #{order} is overdue",
        "notice.payment_overdue.buyer.body": (
            "You did not pay ₱{amount} within 24 hours, so a Strike was recorded "
            "against your Account. Pay with GCash from your Orders; until you do, "
            "you can't propose new Orders.{strike_notice}"
        ),
        # A Problem (ticket 44).
        "notice.problem_reported.farmer.title": "Problem reported on Order #{order}",
        "notice.problem_reported.farmer.body": (
            "{Buyer} reported {problem} produce. Farm to Home Staff will review it "
            "and settle what they pay."
        ),
        "notice.problem_reported.mover.title": "Problem reported on Order #{order}",
        "notice.problem_reported.mover.body": (
            "{Buyer} reported {problem} produce. Farm to Home Staff will review it "
            "and settle what they pay."
        ),
        "notice.part.problem_short": "short",
        "notice.part.problem_damaged": "damaged",
        "notice.part.problem_wrong": "the wrong",
        "notice.problem_settled.buyer.title": "Problem on Order #{order} settled",
        "notice.problem_settled.buyer.body": (
            "Farm to Home settled the problem you reported with your {kg} kg of "
            "{crop}: you pay ₱{amount} instead of ₱{full}. Pay with GCash from "
            "your Orders by {pay_by}."
        ),
        "notice.problem_settled.farmer.title": "Problem on Order #{order} settled",
        "notice.problem_settled.farmer.body": (
            "Farm to Home settled the problem {buyer} reported. {farmer_payouts}, "
            "once they pay."
        ),
        "notice.problem_settled.mover.title": "Problem on Order #{order} settled",
        "notice.problem_settled.mover.body": (
            "Farm to Home settled the problem {buyer} reported. {mover_payouts}, "
            "once they pay."
        ),
        "notice.part.produce_payout": (
            "Your Payout for the produce is ₱{payout} (₱{less} less)"
        ),
        "notice.part.fee_payout": (
            "Your Delivery Fee Payout is ₱{payout} (₱{less} less)"
        ),
        "notice.part.produce_and_fee_payouts": (
            "{produce_payout} and your Delivery Fee Payout is ₱{payout} (₱{less} less)"
        ),
        "notice.problem_settled_at_nothing.buyer.title": (
            "Problem on Order #{order} settled"
        ),
        "notice.problem_settled_at_nothing.buyer.body": (
            "Farm to Home settled the problem you reported with your {kg} kg of "
            "{crop}: you pay nothing, and the Order is completed."
        ),
        "notice.problem_settled_at_nothing.farmer.title": (
            "Problem on Order #{order} settled"
        ),
        "notice.problem_settled_at_nothing.farmer.body": (
            "Farm to Home settled the problem {buyer} reported: they pay nothing, "
            "so no Payout is made for this Order."
        ),
        "notice.problem_settled_at_nothing.mover.title": (
            "Problem on Order #{order} settled"
        ),
        "notice.problem_settled_at_nothing.mover.body": (
            "Farm to Home settled the problem {buyer} reported: they pay nothing, "
            "so no Payout is made for this Order."
        ),
        # Movers and the Delivery (tickets 23, 45; architecture ticket 07).
        "notice.delivery_chosen.buyer.title": "{Mover} will carry Order #{order}",
        "notice.delivery_chosen.buyer.body": (
            "{Mover} chose the delivery of your {kg} kg of {crop} from {farmer}. "
            "Pickup Date: {pickup}."
        ),
        "notice.delivery_chosen.farmer.title": "{Mover} will carry Order #{order}",
        "notice.delivery_chosen.farmer.body": (
            "{Mover} chose the delivery of {kg} kg of {crop} to {buyer}. Pickup "
            "Date: {pickup}."
        ),
        "notice.delivery_given_back.buyer.title": "Order #{order} needs a new Mover",
        "notice.delivery_given_back.buyer.body": (
            "{released} can no longer carry the {kg} kg of {crop}. It is open for "
            "other Movers to choose."
        ),
        "notice.delivery_given_back.farmer.title": "Order #{order} needs a new Mover",
        "notice.delivery_given_back.farmer.body": (
            "{released} can no longer carry the {kg} kg of {crop}. It is open for "
            "other Movers to choose."
        ),
        "notice.no_mover_chose.buyer.title": "No Mover for Order #{order}",
        "notice.no_mover_chose.buyer.body": (
            "No Mover has chosen the delivery of {kg} kg of {crop}. Cancel it, or "
            "collect it from the Farm yourself and skip the ₱{fee} Delivery Fee. "
            "If you don't answer within 2 days, it is cancelled for you, free of "
            "charge."
        ),
        "notice.no_mover_chose.farmer.title": "No Mover for Order #{order}",
        "notice.no_mover_chose.farmer.body": (
            "No Mover has chosen this delivery. {Buyer} will cancel it or collect "
            "it from the Farm."
        ),
        "notice.no_show_strike.mover.title": "No-show Strike on Order #{order}",
        "notice.no_show_strike.mover.body": (
            "Staff recorded that you didn't come to the Farm for this Delivery, so "
            "it is open for other Movers again.{strike_notice}"
        ),
        # Shared pickup (capstone ticket 28): the owner's words, never a
        # promise of a faster pickup.
        "notice.shared_pickup_suggested.farmer.title": (
            "Order #{order}: nearby Farms ship the same way"
        ),
        "notice.shared_pickup_suggested.farmer.body": (
            "{nearby} shipping {pool_kg} kg to {place} {when}. Orders open to "
            "shared pickup are shown to Movers first, so yours may be picked up "
            "sooner. Say yes under Shared pickup on the Order."
        ),
        "notice.part.one_nearby_farm": "1 nearby Farm is",
        "notice.part.nearby_farms": "{farms} nearby Farms are",
        "notice.part.on_day": "on {start}",
        "notice.part.between_days": "between {start} and {end}",
        "notice.part.same_town": "the same town",
        # Ratings (capstone tickets 37 and 40).
        "notice.rate_requested.buyer.title": "How did Order #{order} go?",
        "notice.rate_requested.buyer.body": "Rate it by {rate_by}.",
        "notice.rate_requested.farmer.title": "How did Order #{order} go?",
        "notice.rate_requested.farmer.body": "Rate it by {rate_by}.",
        "notice.rate_requested.mover.title": "How did Order #{order} go?",
        "notice.rate_requested.mover.body": "Rate it by {rate_by}.",
        "notice.rating_due.buyer.title": "Rate your Orders to keep using Farm to Home",
        "notice.rating_due.buyer.body": (
            "Order #{order} is waiting for your Rating. Rate it or skip it by "
            "{rate_by}."
        ),
        "notice.rating_due.farmer.title": (
            "Rate your Orders to keep using Farm to Home"
        ),
        "notice.rating_due.farmer.body": (
            "Order #{order} is waiting for your Rating. Rate it or skip it by "
            "{rate_by}."
        ),
        "notice.rating_due.mover.title": "Rate your Orders to keep using Farm to Home",
        "notice.rating_due.mover.body": (
            "Order #{order} is waiting for your Rating. Rate it or skip it by "
            "{rate_by}."
        ),
    },
}


def render_in_app(message_id, language=DEFAULT_LANGUAGE, **values):
    """The in-app wording ``message_id`` with ``values``, as it is: never cut
    and never made plain ASCII. In English if ``language`` lacks it. An id
    English lacks, or a value the wording names but is not given, is a
    programming error (KeyError)."""
    messages = IN_APP.get(language) or {}
    pattern = messages.get(message_id) or IN_APP[DEFAULT_LANGUAGE][message_id]
    return pattern.format_map(values)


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
