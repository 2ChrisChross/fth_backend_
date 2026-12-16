# 34: The "logistics" names that remain

**What to build:** Ticket 06 says that a search for "logistics" finds only the `/api/logistics/` alias, the old migrations and the changelog's history. Three more remain (found in the 2026-12-16 review):
- The Mover app's Django label is still `logistics`. Renaming it relabels its migrations, content types and permissions.
- The stored role name is `Logistics_Manager`, which lives in database rows and existing tokens.
- Mover registration documents are stored under a `logistics` folder in R2. Existing files live there.

This needs a decision:
- **(a) Keep them.** Add them to ticket 06's list of allowed exceptions, and document why.
- **(b) Rename them.** Write data migrations for the label, the role name and the stored files.

Suggested: (a). Each one protects existing data, and none is visible to users.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The choice is recorded on this ticket and in ticket 06.
- [ ] If (a): `docs/ARCHITECTURE.md` lists the three names as deliberate exceptions, with the reason.
- [ ] If (b): each rename has a migration that keeps existing data, tokens and files working, with tests.

## Comments
- 2026-12-17 (user): Decided (a): keep the three names and document them as deliberate exceptions.
