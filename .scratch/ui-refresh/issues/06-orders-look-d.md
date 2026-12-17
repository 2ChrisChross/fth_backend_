# 06: Orders in look D

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The Buyer's Orders page becomes look D (prototype branch `prototype/buyer-orders-look`, the primary source). A shared Order view-model gives, for an Order and a role, its bucket (needs you, waiting, past), stage, headline, tone, tracker steps, next-step sentence and allowed actions; a shared Orders list component draws look D from it for any role. On a computer: a searchable list (crop, Farm, Order #) sorted with what needs you first, each row showing crop · kg, # and Farm, a headline badge, the total and a small tracker; the chosen Order in full on the right. On a phone the list fills the screen and an Order opens full screen with "← All orders". The stage filter is a drop-down arrow at the right of the search box.

Tracker (from the prototype): delivered Order Ordered → Accepted → On the way → Arrived → Paid; Buyer Pickup Ordered → Accepted → Collected → Paid; each step done / now / todo / off, with the day it happened.

**Blocked by:** 04 (Farm name on every Order), 05 (Shared look)

**Status:** ready-for-agent

- [ ] The stage menu lists All, Needs you, Proposed, Accepted, Picked up, Arrived, Completed, Ended with counts; empty stages hidden; current ticked; while filtered the arrow takes the accent and the placeholder reads "Search <stage> orders"; All clears it
- [ ] The detail shows a coloured headline card, the full tracker with days, one next-step sentence, one filled main button, destructive buttons in red, and Details and Timeline (side by side on a computer, stacked on a phone)
- [ ] Every row and detail names the Farm from the Order's own data
- [ ] Next-step sentences use the format helper (no "12/18/2026, 8:43:28 PM")
- [ ] The view-model is covered by Node tests (bucket, stage, headline, tone, tracker for delivered and Buyer Pickup, actions with kinds, ended Orders)
- [ ] Pay, Withdraw, Report a problem, Cancel or collect it, Arrival photo and Message buttons all still work (21-flow check)
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
