# 15: Staff Accounts pages and Reports

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The Farmer, Buyer and Mover lists, Verification Requests, Audit logs and Reports are rebuilt on the Staff look. Movers are listed by name with their Vehicles inside (Vehicle condition, not "Stage"). Buyers are "Buyers", verification uses "Verified" and Code Request consistently. Verification Requests open on the pending ones and are acted on from the request's detail page after viewing the documents. Audit logs show plain names with links to the Order or Account. Filters work the same way on every list, with search and status visible and the rest behind "Filters".

**Blocked by:** 13 (Staff frame and "Needs attention" home)

**Status:** ready-for-agent

- [ ] The Movers list has one row per Mover, named, with its Vehicles
- [ ] No "Bulk Buyer", "Registered"/"Approved" for Verified, or "Stage" for Vehicle condition
- [ ] Verification Requests default to pending; approve/reject happen on the detail page
- [ ] Audit log entries show readable names and link to their target
- [ ] Lists show Created dates (no "-" on every row) and names link to the Account
- [ ] Reports shows only meaningful counts, each linking to its list
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
