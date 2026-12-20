# Capstone scope: the rest of the paper

Status: ready-for-agent

Source: the owner's capstone paper (October 2026), Chapter I "Scope and Delimitations" and its Specific Objectives. The paper itself is in `.scratch/private/` (git-ignored). The shareable map of paper modules to this work is the "Farm to Home capstone scope" doc.

## Problem
Most of the paper's scope is already built: verified accounts for the four kinds of user, the crop calendar, available and Preorder Listings, cost-based price suggestions, proposing and accepting Orders, GCash Payments and Payouts, Open Deliveries, Trips with a weight cap, delivery status and notifications. Still missing: the two-way SMS channel (Objective 2), reference prices and farmer analytics (Objective 3), freshness and ETA (Objective 4), and the logistics functions of Objective 5: consolidation in a shelf-life window, group pooling, job filters, weight thresholds and multi-stop route optimization. The Admin's system configuration also lacks shelf life, reference prices, weight thresholds and regional crop calendar data.

## Decisions (owner, 2026-12-20)
- **SMS is full two-way** (Objective 2). Farmers on keypad phones post and update Listings, log expenses, see and answer proposals, and get order updates by text. The code talks to an SMS provider through one port (like `payments/gateway.py`), with a fake provider for development and tests. Choosing and paying for a real provider with an inbound number is the owner's ticket (20). A sender is identified by their phone number, which is unique per Account. Every command that changes something is confirmed by a one-time reply code sent to that number, so a spoofed sender never gets the code. Farmers without smartphones are registered by Staff. They verify by texting the mailed Verification Code (ADR 0001 stands: the code is still mailed on paper).
- **Consolidation is suggested, not imposed.** The system groups Open Deliveries that share a destination area and whose Pickup Dates fall within a window: 3 days, or the shortest shelf life in the group if that is shorter. A group is marked ready to dispatch once its weight passes the Staff-set threshold, and Movers can choose a whole group as one job. Pickup Dates, Strike rules and the Mover's choice are unchanged.
- **No application wallet.** The paper's Delimitation 5 allows this: Farm to Home holds no customer funds outside an authorized provider, and ADR 0002 and ADR 0005 stand. Payouts keep going to GCash Payout numbers. The legal opinion (marketplace-redesign ticket 16) may change this later.
- **Estimates are labelled as estimates** (Delimitation 6): freshness, ETA, price suggestions, consolidation windows and routes. Freshness is "not proof of quality"; a reference price is "a reference, not a set price".
- **Kilograms stay the only unit** for stock, Orders and fees. Other selling units are an open question (see the doc), not part of this scope.
- No new paid service other than the SMS provider, and that only with the owner's say (ticket 20).
- **SMS texts are English for now; two more languages come later** (owner, 2026-12-20). Every SMS text comes from one message catalogue keyed by message id, with English as the only language now. Each Account has an SMS language (default `en`), and command words stay the same in every language. Adding a language must mean adding catalogue entries only, not code changes.
- **Farmer registration checks Region III addresses** (owner, 2026-12-20; ticket 22), as Buyer and Mover registration and new Farms already do (Delimitation 1).
- **Test seams** (owner, 2026-12-20): each endpoint over HTTP, as the repo's tests already do, plus the rule modules with many cases tested directly: freshness levels, consolidation grouping, the stop-order optimizer and the SMS command parser. Only outside services are faked: the road router and the SMS provider.
- **Shipping** (owner, 2026-12-20): each ticket on its own branch, merged into `fth-web-v3` locally when its tests pass. Nothing is pushed until the owner says so.

## Decisions from the grilling (owner, 2026-12-20)
- **Freshness names the last good day** (Q1): "Good until Thu, Dec 24", the last day on sale. Staff still enter shelf life in days (ticket 23).
- **Staff get a suggested shelf life with its source** (Q1, Q15–Q18): a table kept in the code from primary sources, room temperature (no cold chain); the low end marked safer; never filled in for Staff; cold-storage-only figures labelled and never suggested; no AI or live service (ticket 24).
- **Analytics count completed sales on the day they complete** (Q2); counts and estimates stay by proposal day (ticket 26).
- **Produce Categories are kept by Staff** (Q3, Q10): the four seeded; add, rename, retire (never delete one in use); every active one can be listed; onion, garlic, ginger and mushroom are vegetables (ticket 25).
- **Consolidation stays as built** (Q4): a 3-day window (or the shortest shelf life), Ready Loads at 1,000 kg by default, tuned by Staff.
- **SMS-only Farmers get every Order text that concerns them** (Q5; ticket 27). Dates in texts are month first (Q6).
- **Shared pickup** keeps its glossary name (Q7). Farmers are told, honestly, that such Orders are shown to Movers first; SMS-only Farmers answer with `SHARE` / `NOSHARE` (Q11, Q12; ticket 28).
- **New Staff pages stay granted per person** (Q8).
- **The SMS provider is chosen later** (Q9). Until then Staff test SMS on the server with a Staff-only tester while the fake provider is on; the Render server is for testing only for now (Q13, Q14; ticket 29).

## Frontend team requests (2026-12-20)
The mobile team's backend list, against what is built:

| Request | State |
|---|---|
| A1 Xendit keys and webhook, A2 `PAYMENT_RETURN_URL`, A4 two address fixes, A5 waiting accounts | Owner steps: ticket 38 |
| A3 Editing a Farm's address breaks ordering | Bug: ticket 30 |
| B1 Two-way SMS | Built (15–19) with a fake provider; real provider later (20, 21); tester (29) |
| B2 Shelf life (asked as `shelf_life_hours`) | Built as days on crop types plus a Freshness object (01); the app reads `freshness`, not hours |
| B3 DA Reference Prices | Built (03) on `listings/{id}/pricing/`; per crop type: ticket 33 |
| B4 Weight threshold | Staff rule stays (11); Mover Managers' Vehicle caps show which Orders fit: ticket 34 |
| B5 Group pooling | Built (12) |
| B6 Pickup order on Trips | Server suggests it (13); the app saving its own: ticket 31 |
| B7 Road-distance matrix | Used inside the server (13); for the app: ticket 32 |
| B8 Admin screens | Built (01, 03, 05, 08, 11, 14) |
| B9 Wallet | Left out (Decisions above) |
| C1 Push, C2 unsend, C3 ratings | Tickets 35, 36; ratings 37, 39–41 |

## Standing rules for every ticket
- Vertical slices: model, API, web portal where a portal shows that area, tests, and docs in the same change.
- Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md (what the mobile app must do), docs/ARCHITECTURE.md (with §20 gaps), docs/CHANGELOG.md, GLOSSARY.md for new terms (Freshness, Consolidation Group, Ready Load, Reference Price, SMS Command), and an ADR where a ticket says so.
- Tests never reach a real router or SMS provider.
- Words from GLOSSARY.md in code and copy.

## Tickets
| # | Ticket | Paper | Blocked by |
|---|---|---|---|
| 01 | Shelf life and Freshness | Farmer 5, Buyer 4, Admin 3 | — |
| 02 | ETA from road travel time | Farmer 5, Buyer 4 | — |
| 03 | DA Reference Prices | Farmer 4, Admin 3 | — |
| 04 | Farmer analytics | Farmer 8 | — |
| 05 | Supported produce categories | Delimitation 3 | — |
| 06 | Buyer browse filters | Buyer 2 | 01, 05 |
| 07 | Propose to several Farms at once | Buyer 2 | — |
| 08 | Regional crop calendar | Farmer 1, Admin 3 | — |
| 09 | Open Delivery filters | Logistics 2 | — |
| 10 | Consolidation Groups | Buyer 5, Logistics 3 | 01 |
| 11 | Weight thresholds and Ready Loads | Logistics 3, Admin 3 | 10 |
| 12 | Group pooling for Farmers | Farmer 6 | 10 |
| 13 | Multi-stop route optimization | Logistics 4 | — |
| 14 | Staff monitoring of Listings and Groups | Admin 2 | 10 |
| 15 | SMS port and SMS notifications | Objective 2 | — |
| 16 | Inbound SMS, identity and confirmation | Objective 2 | 15 |
| 17 | SMS Listings, stock and expenses | Farmer 2 | 16 |
| 18 | SMS Orders | Farmer 2 | 16 |
| 19 | Staff-assisted registration and SMS VERIFY | Farmer 1, Admin 1 | 16 |
| 20 | Choose an SMS provider (human) | Delimitation 2 | — |
| 21 | Real SMS provider adapter | Objective 2 | 15, 20 |
| 22 | Region III check on Farmer registration | Delimitation 1 | — |
| 23 | Freshness shows the last good day | Grilling Q1 | — |
| 24 | Suggested shelf life for Staff, with its source | Grilling Q1, Q15–Q18 | — |
| 25 | Produce Categories that Staff can add | Grilling Q3, Q10 | — |
| 26 | Farmer analytics count sales on the day they complete | Grilling Q2 | — |
| 27 | SMS-only Farmers get every Order text that concerns them | Grilling Q5 | — |
| 28 | Shared pickup: the nudge and SHARE by text | Grilling Q7, Q11, Q12 | — |
| 29 | Staff SMS tester while the fake provider is on | Grilling Q9, Q13, Q14 | — |
| 30 | Editing a Farm's address keeps its crop calendars' pickup address | Frontend team request A3 | — |
| 31 | The Mover app can save its own pickup order on a Trip | Frontend team request B6 | — |
| 32 | Road distances between a Trip's stops for the Mover app | Frontend team request B7 | — |
| 33 | Reference Prices per crop type for the price screen | Frontend team request B3 | — |
| 34 | Movers see which Orders fit their Vehicles | Frontend team request B4 | — |
| 35 | Push notifications to phones (FCM) | Frontend team request C1 | 38 |
| 36 | Unsend a chat message | Frontend team request C2 | — |
| 37 | Ratings after delivery | Frontend team request C3 | — |
| 39 | Staff moderate Rating comments and Rating Reviews | Grilling R5–R11 | 37 |
| 40 | Ratings Due: rate or skip to start new business | Grilling R14–R23 | 37 |
| 41 | Rating and skipping by text | Grilling R10, R21 | 37, 40 |
| 42 | GCash payments through Xendit's Payments API | Owner, Xendit setup | — |
| 43 | Farmers propose new Crop Types, Staff decide | Owner, 2026-12-20 | — |
| 44 | Region III Crop Types seeded automatically | Owner, 2026-12-20 | research, 43 |
| 45 | A printable code letter (PDF) when Staff issue a Verification Code | Owner, 2026-12-20 | — |
| 46 | The house number and street are optional | Owner, 2026-12-20 | — |
| 47 | Portal fixes from the UI/UX research | Owner, 2026-12-20 | — |
| 48 | Register without a map pin when the map won't load | Owner, 2026-12-20 | 46 |
| 49 | The portals and the Staff dashboard on a phone | Owner, 2026-12-21 | — |
| 38 | Server setup and data fixes the owner does | Frontend team request A1, A2, A4, A5 | — |

01–05, 07–09, 13, 15, 20 and 22 can start at once (12 tickets). 06 waits for 01 and 05; 10 unlocks 11, 12 and 14; 16 unlocks 17–19; 21 waits for 15 and 20. Of 23–41: 38 is the owner's, 39–41 wait for 37, 35's real provider waits for 38; the rest can start at once.
