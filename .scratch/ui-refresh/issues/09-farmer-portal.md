# 09: Farmer portal: frame, home, Orders, Profile

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The Farmer portal moves onto the shared frame with icons and its green accent. Home lists proposals to accept and Orders to hand over, with earnings shown once (Paid out, On the way). Orders use look D from the Farmer's side: each Order shows the Buyer's record and the Farmer's own Payout for it, and Accept, Decline, Picked up, Arrived (take photo) and Buyer collected use proper dialogs. Profile shows the phone number and the current Payout number.

**Blocked by:** 06 (Orders in look D), 07 (Shared Messages, Notifications and Payout number)

**Status:** ready-for-agent

- [ ] The Farmer portal uses the shared frame; on a phone at most five bottom tabs, labels unclipped
- [ ] Home lists proposals to accept and Orders to hand over, each linking to the Order
- [ ] Earnings appear once
- [ ] Farmer Orders are look D with the Farmer's own Payout per Order and the Buyer's record
- [ ] Accept, Decline, Picked up, Arrived and Buyer collected confirm in proper dialogs; Decline is not styled as the primary action
- [ ] Profile shows the phone number (not "-") and the current Payout number
- [ ] Glossary words throughout (no "Active sales", "Bulk Buyer", "Alerts" vs "Notifications" mismatch)
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
