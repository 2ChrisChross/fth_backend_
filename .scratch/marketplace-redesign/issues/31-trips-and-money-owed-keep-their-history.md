# 31: Trips and money owed keep their history

**What to build:** Two places in the redesign delete domain rows outright, against the project rule that domain rows are soft-deleted (fth-add-endpoint). Found in the 2026-12-16 review:
- A Trip is deleted once it no longer has any Deliveries.
- A Farmer's owed amount is deleted once it is settled, which loses the record of what they owed and when it was paid back.

**Blocked by:** None (can start immediately). If ticket 25 removes owed amounts entirely, drop the second part.

**Status:** ready-for-agent

- [ ] A Trip that ends up empty is marked as such rather than deleted, and no longer appears in the Mover's lists.
- [ ] A settled owed amount stays on record as settled, and Staff can see it.
- [ ] Existing lists and totals leave out these rows as they do today.

## Comments
- 2026-12-17 (Claude): Ticket 25 drops amounts owed entirely (ticket 47 deletes them), so only the Trip part of this ticket remains.
