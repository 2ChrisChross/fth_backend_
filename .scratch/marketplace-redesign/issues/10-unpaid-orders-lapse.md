# 10: Unpaid Orders lapse

**What to build:** An Accepted Order that the Buyer hasn't paid within 24 hours of the Farmer accepting it becomes **Lapsed**, and its held stock is released. This runs on a schedule, using a management command the existing deploy can run periodically. The Buyer and the Farmer are both notified.

**Blocked by:** 09

**Status:** resolved

- [x] Accepted Orders older than 24 hours with no cleared Payment become Lapsed.
- [x] Their stock is released exactly once, even if the command runs twice at the same time.
- [x] Paid Orders are never lapsed.
- [x] The Buyer and Farmer are notified.
- [x] The deploy docs say how often to run the command.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 10" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
