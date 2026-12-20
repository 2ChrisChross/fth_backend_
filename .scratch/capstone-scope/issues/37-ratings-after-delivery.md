# 37: Ratings after delivery

**Source:** Frontend team request C3; owner grilling R1–R8, R12, R13, R16 and the rating-context request (2026-12-20). Research: `../rating-gate-research.md`

**What to build:** Ratings (GLOSSARY: Rating). After an Order reaches **Completed**, each party on it rates the others within 7 days of `completed_at`:
- Buyer → Farmer, and Mover when one carried the Order
- Farmer → Buyer, and Mover
- Mover → Buyer and Farmer
- No Mover on the Order means no Mover Ratings.

**A Rating:**
- 1–5 stars, plus an optional comment of up to 500 characters.
- Each party can give "No opinion" instead of stars; ticket 40 uses it.

**Hidden until both answer:**
- A Rating stays hidden until both people have answered each other (rated or said "No opinion"), or until the 7 days end.
- It can be changed until it is revealed, then it is fixed.
- A changed comment goes back for Staff approval (ticket 39).

**What a Rating never does:** it never makes a Strike, blocks the person rated, or changes an Order, Pickup Date or Payout.

**Averages:**
- An average and a count are shown once someone has 3 or more revealed Ratings:
  - a Farmer's average on Listings, for Buyers;
  - the Buyer's and Farmer's averages on Open Deliveries, for Movers;
  - the Buyer's average on proposals, for Farmers;
  - a Mover's average, as information only, to the Buyer and Farmer on Orders the Mover has chosen, on the Mover's own Profile and for Staff.
- Comments are shown only once approved (ticket 39): the latest 5 approved comments beside an average, and all of them to the person rated.

**What the Rating was about:** each Rating saves a copy of its Order's details at the time it was given, so the person rated can see where things went wrong. Only the person rated and Staff see these details; other people seeing an average or comments don't.
- On a Mover: the Trip's **Driver** (name) and **Vehicle** (name and plate, if recorded), shown to the Mover Manager.
- On a Farmer: the Farm, the crop type, the harvest's Freshness at pickup, and the Pickup Date.
- On a Buyer: the drop-off address label (for example, which branch), the Pickup Date, and whether payment was on time.

**Deleted Accounts:** their stars stay in the averages. Their comments show as from "a former user".

**Asking people to rate:**
- When an Order completes, each party gets the notification `order.rate_requested`: "How did Order #12 go? Rate it by Dec 27."
- SMS-only Farmers get it as a text; ticket 41 covers rating by text.

**Profile:** each person sees their own average, their approved comments and, for each Rating, what it was about.

**App store prompts:** the app never shows the App Store or Play review prompt during or right after the rating flow (API guide note for the mobile developers).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Rating model: one row per rater and person rated per Order, unique; stars or "No opinion", comment, saved Order details, revealed time
- [ ] Endpoints for every role: Ratings to give, give or change one, my Ratings received, averages on the screens listed above
- [ ] Hidden-until-both-answer and the 7-day window, both in Manila days
- [ ] Saved Order details shown only to the person rated and Staff (Driver and Vehicle for Movers)
- [ ] `order.rate_requested` notification and catalogue text (160 characters or fewer)
- [ ] Web portals: give Ratings and see one's own
- [ ] Tests: who may rate whom; no Mover Ratings when no Mover carried it; the window; hidden then revealed by both or by day 7; a change before reveal, refused after; averages hidden below 3; the saved details are not shown to others; deleted rater
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
- 2026-12-20 (owner): when Ratings are built, remind the owner to tell the mobile app developers. The API_GUIDE section on Ratings and the MOBILE_API_CHANGELOG entry are what they read. They must cover the rating endpoints, hidden-until-both-answer, comment approval, Ratings Due (ticket 40), `ratings_pending`, and no store-review prompt near rating.
- 2026-12-20 (lead): split into 37 (this), 39 (moderation), 40 (Ratings Due), 41 (SMS).
