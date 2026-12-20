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

**Status:** ready-for-agent

- [ ] Ratings Due computed per person: day 3 to day 7, cleared by answering
- [ ] Endpoints: Ratings Due list, skip an Order, skip all
- [ ] `ratings_pending` on new-business endpoints; work under way unaffected
- [ ] Rating screen on opening the app or portal, with the "Are you sure?" step
- [ ] `rating.due` notification on day 3, through a cron job
- [ ] Tests: not due before day 3; due on day 3; gone on day 7 unrated; a skip clears it and reveals; skip all; every listed pass-through still works while due; a new-business action refused; Staff exempt
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms
