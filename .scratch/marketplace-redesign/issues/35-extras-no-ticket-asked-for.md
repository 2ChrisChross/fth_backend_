# 35: Extras no ticket asked for

**What to build:** The 2026-12-16 review found three things built that no ticket asks for. Decide for each whether it stays (and add it to the spec and docs) or goes:
- **Own Payout lists.** Farmers and Mover Managers can list their own Payouts and what they owe (`/api/farmers/payouts/`, `/api/movers/payouts/`). Ticket 19 only asks that Staff can see failed Payouts.
- **Late-Payment refunds.** A Payment that arrives after its Order was cancelled is flagged for refund, and Staff can refund it from the dashboard.
- **User-flow diagrams** in `docs/user-flows/`.

Suggested: keep the Payout lists and the diagrams. Decide on late-Payment refunds after ticket 25, because paying on receipt may make them unnecessary.

**Blocked by:** None (can start immediately). The late-Payment refund decision waits on 25.

**Status:** resolved

- [x] Each extra is either recorded in the spec and documented, or removed together with its tests.

## Comments
- 2026-12-17 (Claude): Ticket 25 decided v3 has no refunds, so late-Payment refunds go (ticket 47). The Payout lists and diagrams are still yours to decide.
- 2026-12-17 (user): Decided: keep the own-Payout lists and the user-flow diagrams, and record them in the spec and docs. Late-Payment refunds are removed by ticket 47, not here.
- 2026-12-17 (Claude): Implemented. The spec has a new section "Built beyond the tickets (kept)" recording the own-Payout lists and the user-flow diagrams, and saying late-Payment refunds go with ticket 47. `docs/ARCHITECTURE.md` notes both kept extras (§10 Payouts, and the related-references list). Late-Payment refunds are untouched here; the criterion is met for them by ticket 47. No code or test change. Details under "Ticket 35" in `.scratch/marketplace-redesign/CHANGES.md`.

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
