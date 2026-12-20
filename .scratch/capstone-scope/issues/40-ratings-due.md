# 40: Ratings Due: rate or skip to start new business

**Source:** Owner grilling R14, R17–R20, R22, R23 and the rate-to-continue request (2026-12-20). Research: `../rating-gate-research.md` (a soft gate, not a full lock)

**What to build:** Ratings Due (GLOSSARY). From day 3 after an Order's `completed_at` (Manila days) until the person answers every Rating they owe on it, or its 7 days end, the person has Ratings Due.

**In the app and the web portals:**
- The rating screen comes first when the person opens the app or signs in. It lists every Order with Ratings Due, newest first.
- Each person to rate offers stars, or "No opinion". "Skip this Order" answers every one on that Order with No opinion. "Skip all" does that for every Order with Ratings Due.
- Both skips ask "Ratings help you and everyone on Farm to Home find people they can trust, and we really appreciate them. Skip anyway?", with **Rate now** as the main button and **Skip**. "Skip all" says how many Orders it skips.
- Skipping is final and counts as an answer, so it reveals the other person's Rating (ticket 37).
- "Later" closes the screen.

**On the server (the backstop):** while Ratings Due are pending, actions that start new business answer 403 `ratings_pending`, with the Orders to rate:
- posting or editing Listings;
- proposing Orders;
- choosing Deliveries and planning new Trips.

These always pass:
- the steps of an Order already under way (accept, withdraw, pick up, arrive, hand over, cancel);
- paying and Payouts;
- reporting a Problem, and Strike and Rating Reviews;
- messages, notifications, Profile and account deletion;
- giving Ratings.

**Notifications:**
- **Day 3:** `rating.due`, "Rate your Orders to keep using Farm to Home". It replaces the day-5 reminder.
- **Day 7:** the Ratings Due end on their own.

**Staff:** Staff Accounts never have Ratings Due.

**App store prompts:** the API guide tells the mobile developers never to show the App Store or Play review prompt during or right after rating.

**Blocked by:** 37

**Status:** resolved (branch cap-40-ratings-due)

- [x] Ratings Due computed per person: day 3 to day 7, cleared by answering
- [x] Endpoints: Ratings Due list, skip an Order, skip all
- [x] `ratings_pending` on new-business endpoints; work under way unaffected
- [x] Rating screen on opening the app or portal, with the "Are you sure?" step
- [x] `rating.due` notification on day 3, through a cron job
- [x] Tests: not due before day 3; due on day 3; gone on day 7 unrated; a skip clears it and reveals; skip all; every listed pass-through still works while due; a new-business action refused; Staff exempt
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
- 2026-12-20 (agent, ticket 40 built): decisions taken where the ticket left room, conservatively:
  - **Day 3 and day 7:** due from 00:00 Manila on the completion day plus 3 (completed Dec 20: from Dec 23) until the Ratings' stored `window_closes_at` (00:00 Manila on Dec 28), as the owner decided.
  - **No migration:** Ratings Due is worked out from `ORDER_TERMS` and `RATINGS`; the day-3 reminder is sent once per person and Order by checking for an earlier `rating.due` notification with that `order_id`.
  - **The reminder** runs in the existing 15-minute `process_order_deadlines` job (no new cron job for the owner to create), and not before 08:00 Manila, so nobody is texted or pushed at midnight. If the job is down on day 3, it is sent at the next run while the window is open. There was no day-5 reminder to remove.
  - **`rating.due` is a Farmer SMS kind, on by default** (like `order.rate_requested`). Its text says to rate or skip but not how by text yet: ticket 41 adds `RATE`/`SKIP` and the SMS gate.
  - **Gated endpoints** (writes only; reading always works): Farmer `POST listings/`, `PATCH listings/<id>/`, `PATCH …/pricing/`, `PATCH …/calendar/`; Buyer `POST v3/orders/`, `v3/orders/batch/`, and the older `orders/` and `v2/orders/`; Mover `POST open-deliveries/<id>/choose/`, `open-deliveries/groups/choose/`, `v3/trips/` and the older `trips/`.
  - **Taking a Listing down passes:** a `PATCH listings/<id>/` of only `{"is_active": false}` is not new business, and blocking it would leave Buyers proposing on a Listing the Farmer wants closed. Every other Listing edit (price, stock, title, schedule, markup) waits.
  - **Planning a Trip waits, even for Deliveries chosen before day 3**, as the ticket says. A Trip already planned carries on (pick up, arrive, stops, status). Flagged in ARCHITECTURE §20 gap 35 in case the owner wants it the other way.
  - **Skip this Order works on any Order still in its window**, due yet or not (it is "No opinion" for everyone not yet answered); **Skip all** skips only the Orders with Ratings Due. People already answered keep their answers.
  - **`ratings_pending`** is `403 {"code", "detail", "count", "orders"}`, with `orders` exactly as `GET ratings/due/` lists them, so the app can open the rating screen straight from the refusal.
  - **Portal "Later"** is remembered for the due Orders in that browser session: the screen opens again on a newly due Order, or in a new session (a new tab or sign-in after closing the browser).
  - **The rating screen** offers an optional comment with stars, like the Ratings panel, because a Rating revealed by the other person's answer can no longer be changed.
  - **Staff:** only Accounts are ever due; Staff are Django users, never Accounts.
- 2026-12-20 (agent): **Owner reminder:** tell the mobile app developers that Ratings Due is built. They read API_GUIDE.md "Ratings Due: rate or skip first" and the MOBILE_API_CHANGELOG entry "Ratings Due": the rating screen on opening and sign-in, `403 ratings_pending`, Skip this Order / Skip all with the "Are you sure?" step, the `rating.due` notification, and never the store review prompt near rating.
