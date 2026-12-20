# 41: Rating and skipping by text

**Source:** Owner grilling R10, R21 and the gentler SMS version (2026-12-20)

**What to build:** SMS-only Farmers rate by text.

**New SMS Commands**, each confirmed with a Confirmation Code:
- `RATE <order> <stars>`: stars only, no comment. On an Order with a Mover, it rates the Buyer; `RATE <order> MOVER <stars>` rates the Mover.
- `SKIP <order>`: the confirmation reply is the "Are you sure?" step: "Ratings help everyone on Farm to Home. Reply YES 4821 to skip Order #12."
- `SKIP ALL`: the same confirmation.

**While a Farmer has Ratings Due (ticket 40):**
- Every command runs as usual, except commands that start new business (`LIST` and listing edits). Those get the rate prompt in place of the usual reply.
- One reminder text a day lists the Orders to rate and how: "Rate Order #12: reply RATE 12 5. Or SKIP 12."

**Texts:** the completion and day-3 texts (tickets 37 and 40) say how to rate by text. Every text is 160 characters or fewer, and HELP lists the new commands.

**Blocked by:** 37, 40

**Status:** resolved (branch cap-41-rating-by-text)

- [x] `RATE` (and `RATE … MOVER`), `SKIP`, `SKIP ALL`, each with a Confirmation Code
- [x] New-business commands get the rate prompt while Ratings Due; others unchanged
- [x] One reminder text a day while due
- [x] Catalogue entries of 160 characters or fewer; HELP updated
- [x] Tests: RATE round trip; MOVER; SKIP and SKIP ALL with the confirmation; LIST blocked while due; YES for an Order still runs while due; one reminder a day
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
- 2026-12-20 (agent, ticket 41 built): decisions taken where the ticket left room, conservatively:
  - **HELP:** `reply.help` was reworded shorter ("Send HELP and one, e.g. HELP RATE. Confirm with YES."), not split into a second reply: a keypad phone gets the whole list in one Text (149 characters). `HELP RATE` and `HELP SKIP` explain the new commands.
  - **`RATE`** takes `RATE <order> <stars>` (the Buyer), `RATE <order> MOVER <stars>`, and also `RATE <order> BUYER <stars>`; stars 1 to 5, no comment (comments stay in the app and portals). Before the code it refuses, with no code, an Order that isn't the Farmer's, not Completed, past its 7 days, a Mover on an Order no Mover carried, and a Rating already revealed. Sending `RATE` again changes a hidden Rating, as the API allows. The done reply names who is left on the Order ("Now the Mover: reply RATE 12 MOVER 5").
  - **`SKIP` after a skip:** a skipped (No opinion) answer that is still hidden can be changed by `RATE`, exactly as through the API (`answer()` lets any hidden answer change). So the done texts say "Thank you", not "This is final".
  - 2026-12-20 (lead): overruled by the owner's decision R19 (a skip is final). `answer()` now refuses to change a No opinion answer (409), `can_answer`/`can_change` are false for it, and `RATE` after a skip replies `reply.rate_skipped` without a code.
  - **`SKIP ALL`** confirms with the number of Orders due when it was sent, and at `YES` skips those same Orders (those still in their window), not an Order that became due in between: what the Farmer agreed to.
  - **The gate** is on `LIST`, `STOCK`, `PRICE`, and on `YES` for codes they asked for (a code asked just before day 3 meets the prompt at `YES`), like the API's backstop. `EXP` (logging an expense) and `SUGGEST` are not new business, as their API endpoints aren't gated. A malformed `LIST` still gets its usage text (the parser answers first).
  - **The text a day goes to SMS-only Accounts only** (with the `rating.due` kind on): Farmers with the app get the rating screen when they open it, and only the day-3 `rating.due` text if they turned SMS on. It is a new sweep ("Ratings Due texts") in the existing `process_order_deadlines` job, run just before the day-3 sweep, from 08:00 Manila: no new cron job for the owner.
  - **At most one Ratings Due text a day per Account:** a new nullable `SMS_SETTINGS.rating_texted_on` (migration `api.0031_sms_setting_rating_texted_on`), claimed in one conditional `UPDATE` by the daily text and by `SmsChannel` for `rating.due`. A date on the setting, rather than looking up today's `SMS_MESSAGES`, so two job runs at once can't both text. So on the day an Order reaches day 3, an SMS-only Farmer gets the daily list (which names it) and not also `rating.due`; an app Farmer with SMS on and two Orders reaching day 3 the same day is texted about one of them (both are in the app inbox).
  - **Texts:** `order.rate_requested` now ends "Rate it by 12/27: reply RATE 12 5 (1-5 stars). Ratings help everyone on Farm to Home."; `rating.due` "Reply RATE 12 5 (1-5 stars) or SKIP 12."; the skip codes' texts are the gentler "Are you sure?": "Ratings help everyone on Farm to Home and we really appreciate them. Reply YES 4821 within 10 min to skip Order 12 anyway." A test renders them with the longest values and checks the instruction is never cut.
