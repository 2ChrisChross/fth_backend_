# 03: Bug fixes for Buyer, Mover and Staff

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The verified audit bugs outside the Farmer portal are fixed, ahead of the redesign. Buyer: the confirmation after proposing an Order stays visible; Withdraw and Report a problem look destructive. Mover: Open deliveries show From and To; Trips show Vehicle plates, not "#2"; no message asks for a "paid delivery"; the Refrigerated checkbox is a normal checkbox; the "Order completed" notification leads somewhere that shows the Order. Staff: Reports counts Vehicles and pending Farmers correctly; each flash message appears once.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] After "Propose order" the Buyer sees "Order #N proposed…" on the Orders page, and a pending-proposal error is not wiped by switching tabs
- [ ] Withdraw and Report a problem are styled as destructive in the Buyer portal
- [ ] Open deliveries show the pickup and drop-off areas (or "Not set" when blank, never an empty "From:")
- [ ] Trips name each Vehicle by plate without first visiting the Vehicles tab
- [ ] Trip creation errors no longer mention paid deliveries
- [ ] The Refrigerated checkbox renders at checkbox size next to its label
- [ ] A completed-Order notification opens a view where that Order is listed
- [ ] Reports shows Vehicle condition counts that add up to the Vehicle total, and pending Farmers counted correctly when the flag is empty
- [ ] Rate Card, Payouts, Payout Numbers, Marketplace Orders and Order detail show each message once
- [ ] Django tests cover the Reports counts and single flash messages
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
