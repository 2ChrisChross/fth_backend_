# 02: Farmer can sell from the website

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** A Farmer can put a Crop on sale from the website: for each Listing they set the stock, the price per kg and Listed or Hidden, using the server's existing Listing update. Today "Add crop" leaves a Listing at 0 kg, ₱0 and Hidden with no way to change it. Also: after accepting an Order the Farmer is told the Buyer pays on receipt (not "24 hours to pay"), and the registration headline no longer reads "farmto" on a phone.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] From the Farms page a Farmer can set a Listing's stock, price per kg and Listed/Hidden, and the Marketplace shows the change
- [ ] Invalid values (negative, not a number) are refused with a message next to the field
- [ ] Accepting an Order says the Buyer pays once they have the produce; no screen says the Buyer has 24 hours to pay after acceptance
- [ ] The registration headline reads "From your farm to more homes." at every width
- [ ] Node tests cover the corrected acceptance wording
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
