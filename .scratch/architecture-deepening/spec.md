# Architecture deepening: spec (walk-through of 2026-12-21)

Status: ready-for-agent (walk-through finished 2026-12-21; tickets in `issues/`)

Source: the architecture review of 2026-12-21 (fth-web-v3 @ a2da918), candidates
A–G, walked through alphabetically with the owner. Q12: design all seven first,
then write tickets; the owner decides what to build and when.

Glossary terms added (GLOSSARY.md): **Available Action**,
**New Commitment** (replaces "new business", which clashed with **Business**).

## A. Write each Order rule once (the Order policy) — settled

- Q1 The server decides every action on an Order, for every party (Buyer, Farmer, Mover).
- Q2 It also sends actions that are only briefly out of reach, with the reason (payment in progress, Ratings Due, overdue Payment); permanent "no" is left out.
- Q3 Keep the server's rule: no Problem report while a Payment is in progress. The portal test asserting otherwise (shared/test_orders_v3.js:25) is replaced.
- Q4 Every deadline comes from the server, attached to its action (pay by, free withdraw until, collect by, give back without a Strike until, choice open until).
- Q5 The Staff dashboard's buttons use the same rules (Cancel and Close as Unpaid show "payment in progress").
- Q6 Add-only: the four existing hints stay; marked "use actions instead" in the API guide; v1/v2 untouched.
- Q7 Term: **Available Action**.
- Q8 An action carries its consequence ("gives a Strike from <time>"); screens choose colour and warning.
- Q9 Reasons are a code plus English text (`payment_in_progress`, `ratings_due`, `payment_overdue`).
- Q10 SMS `ORDERS` replies don't list next steps (follow-up idea only).
- Q11 Test seams: (1) table tests on the rules module given Order, viewer, now; (2) HTTP tests that projections carry them; (3) JS tests fed real server output.

## B. One place moves an Order from step to step (Order lifecycle) — settled

- Q13 One fixed checklist for every ending: stock, Delivery, status + cause, Strike, audit, notices.
- Q14 The switch to Buyer Pickup is recorded in the Order's history.
- Q15 Trips advance automatically when a Delivery on them is marked, from anywhere.
- Q16 DONE 2026-12-21: a deleted Order can't be chosen as an Open Delivery (commit 6662384, merged 291ca06, not pushed).
- Q17 Each action takes "now" once; tests state the time instead of faking the clock.

## C. One check for New Commitments — settled

- Q18 Term **New Commitment**; the list stays as today (see GLOSSARY). Accepting/declining Orders is not one.
- Q19 One gate for Ratings Due, overdue Payment and Unpaid block, each with a reason code.
- Q20 Taking a Listing down never asks the gate (rule of the operation, not one screen).
- Q21 Demo/seed tools build data that never trips the gate; a demo-only bypass only if that proves awkward.
- Q22 Tests: per operation; every screen/SMS command renders a refusal correctly; a few screen tests kept.
- Q23 Add-only refusals: same HTTP status and messages, plus codes `payment_overdue`, `unpaid_block`.
- Rename code names `new_business` → New Commitment wording during the build.

## D. Tidy up Trips (Trip module) — settled

- Q24 One weight rule, `movers/vehicle_fit.py` (weight only).
- Q25 One Trip module behind both Trip routes; both addresses keep working.
- Q26 Keep `/api/movers/trips/` (v1) as a thin front; ask the mobile developers, retire later.
- Q27 Coded refusals (`over_weight`, `not_your_delivery`, `already_on_trip`, `carrier_not_yours`), same English, HTTP 400.

## E. Listings: app and SMS share the rules (Listing module) — settled

- Q28 Listing rules raise plain refusals with code + field; the app renders today's JSON, SMS its message.
- Q29 Each side checks only its own format; every rule lives in the Listing module.
- Q30 One rule: a visible Listing needs a pinned Farm (SMS `LIST` is always visible).
- Q31 Adding stock calls the Order lifecycle openly so Preorders take their share first.
- Q32 No SMS take-down command now (possible follow-up ticket, e.g. `OFF 12`).

## F. One list of who gets told what (Order notices) — settled

- Q33 One table per Order event: who is told, in-app wording, SMS wording, default.
- Q34 Text the 7 events with no SMS today (lapsed; problem reported; problem settled; closed Unpaid; Delivery given back; no Mover chose it; Preorder short). Defaults: SMS-only Accounts get all; app users off, except "no Mover chose the Delivery" on for Buyers.
- Q35 In-app wording moves into the SMS message catalogue (English only for now).
- Q36 Events hand over their details; no re-reading the Order after commit.
- Q37 One exhaustive test of the table (wording per party, 160 characters, every event covered).

## G. One Strike module — settled

- Q38 Movers may ask for a Strike review like Buyers: within 30 days, once per Strike, Staff with the review permission remove or keep it with a reply; a removed Strike stops counting.
- Q39 Checked: no fix needed. A Mover Strike comes only with releasing the Mover's Delivery, so a repeat no-show is already refused (movers/test_releases.py:111-113). A second Strike on the same Order needs a new failure after choosing it again; that is correct.
- Q40 One Strike module gives, counts, removes and reviews Strikes for Buyers and Movers; Staff pages and portals read from it. Both tables stay; Mover Strikes gain removal (a migration).
- Q41 The two Code Request workflows (farmers/workflows.py, shared/code_workflows.py): a possible later ticket, not part of G.

## Tickets

Suggested build order: 01, 02, 03, then 04, 05, 06; 07 any time. Each waits for the owner to say which to start.

| Ticket | Candidate | Blocked by |
|---|---|---|
| [01 Available Actions](issues/01-order-policy-available-actions.md) | A | none |
| [02 New Commitment gate](issues/02-new-commitment-gate.md) | C | 01 |
| [03 Order lifecycle](issues/03-order-lifecycle.md) | B | 01 |
| [04 Trip module](issues/04-trip-module.md) | D | 03 |
| [05 Listing module](issues/05-listing-module.md) | E | 02, 03 |
| [06 Order notices](issues/06-order-notices.md) | F | 03 |
| [07 Strike module, Mover reviews](issues/07-strike-module-and-mover-reviews.md) | G | none |
| [08 SMS take-down command](issues/08-sms-take-down-command.md) | follow-up (Q32) | 05 |
| [09 Retire v1 Trips](issues/09-retire-v1-trips.md) | follow-up (Q26) | 04 |
| [10 SMS ORDERS next steps](issues/10-sms-orders-next-steps.md) | follow-up (Q10) | 01 |
| [11 One Code Request workflow](issues/11-one-code-request-workflow.md) | follow-up (Q41) | none |
| [12 SMS follow-ups](issues/12-sms-follow-ups.md) | follow-up (08, 10) | 08, 10 |

## Built (2026-12-22)

The owner asked to build every ticket without pushing. Built and merged into
fth-web-v3 (local, not pushed): 01, 02, 03, 04, 05, 06, 07, 08, 10, 11 (each
ticket file has its decisions under Comments). Not built: **09** (retire v1
Trips) waits for the mobile developers to confirm they use `v3/trips/` only
(Q26). Final check on 8c8fc88: 1,758 Python tests, 316 portal tests, 26
browser flows, ruff and makemigrations clean.

Follow-ups found while building, now built as
[12 SMS follow-ups](issues/12-sms-follow-ups.md) (2026-12-24, branch
sms-follow-ups, not merged):
- Built: `ON <listing>` puts a Listing back on sale by text, through the same
  `listings.change` as the app (waits while Ratings Due); ARCHITECTURE §20
  item 43 updated.
- Built: `STOCK` on a Listing that is off sale says the stock is saved and it
  is still off sale (`ON <id>` to sell it).
- Built: SMS `ORDERS` pages, `ORDERS 2`, `ORDERS 3`…; a page ends "More:
  ORDERS <n+1>" instead of "More in the app".
- Decisions to confirm: Movers told in the app of a no-show Strike (07);
  v1/v2 proposals now refused while a Payment is overdue or Unpaid (02);
  `carrier_not_yours` kept at 404 rather than 400 (04); price/stock 0 still
  allowed (05). (Issuing a code to a deleted Farmer, raised in 11, is now
  refused: soft deletes 01, 2026-12-24.)
