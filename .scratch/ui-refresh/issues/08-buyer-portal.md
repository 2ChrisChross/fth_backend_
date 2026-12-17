# 08: Buyer portal

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The rest of the Buyer portal moves onto the shared look. Home shows Orders to pay and Orders waiting on the Buyer. Marketplace cards lead with the crop name, a prominent price per kg, a photo or placeholder, the Farm's area, and "Preorder" once as a badge; the Buyer can search and filter by crop, Farm, and in stock vs Preorder. The Propose dialog shows the price as a short receipt (produce, Delivery Fee, total) with the map credit kept small. Profile shows the Buyer's Strikes and any Unpaid block; phone Sign out is a quiet button.

**Blocked by:** 06 (Orders in look D), 07 (Shared Messages, Notifications and Payout number)

**Status:** ready-for-agent

- [ ] The Buyer portal opens on its home, which lists Orders to pay and Orders waiting on the Buyer, each linking to the Order
- [ ] Marketplace search and filters work and keep working with no photos
- [ ] The Propose dialog shows produce, Delivery Fee and total as a receipt
- [ ] Profile shows Strikes and an Unpaid block when present
- [ ] Page intros are one line, with "How this works" where rules are needed
- [ ] Glossary words throughout (no "Bulk Buyer", no "delivery partners")
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
