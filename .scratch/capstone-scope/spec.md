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

01–05, 07–09, 13, 15, 20 and 22 can start at once (12 tickets). 06 waits for 01 and 05; 10 unlocks 11, 12 and 14; 16 unlocks 17–19; 21 waits for 15 and 20.
