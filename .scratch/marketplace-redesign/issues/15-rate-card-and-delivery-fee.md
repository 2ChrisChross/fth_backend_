# 15: Rate Card and Delivery Fee

**What to build:**
- Staff can view and edit the **Rate Card** on the dashboard: weight bands, each with a base fee and a per-km rate, starting from the rates in ADR 0004.
- When a Buyer enters a quantity on a Listing and chooses Delivery, they see the full total: produce at the Agreed Price plus the Delivery Fee, which is the band's base fee plus the per-km rate times the road distance.
- The Delivery Fee and distance are fixed on the Order when the Farmer accepts.
- An Order heavier than the largest band can't be proposed for Delivery.

**Blocked by:** 12, 13

**Status:** resolved

- [x] The Rate Card starts with the ADR 0004 rates.
- [x] Only Staff can edit the Rate Card, and each change is audited.
- [x] Buyers can get a quote (total with Delivery Fee) before proposing.
- [x] Accepting an Order fixes its Delivery Fee and distance; later Rate Card edits don't change it.
- [x] Buyer Pickup Orders show no Delivery Fee.
- [x] Orders above the largest band get a clear message.

## Comments

- 2026-12-15 (Claude): Implemented. Details, files, migrations and tests are under "Ticket 15" in `.scratch/marketplace-redesign/CHANGES.md`. Not committed.
