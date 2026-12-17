# 11: Mover portal: frame, home, Open and My deliveries

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The Mover portal moves onto the shared frame with icons and its blue accent: four tabs (Open, Mine, Trips, Messages) with Vehicles, Drivers, Notifications and Profile under "More" on a phone. Home shows today's pickups and deliveries. Open deliveries show From and To areas, Pickup Date, distance and a prominent Delivery Fee. My deliveries are grouped into To do, On the road and Done, each saying plainly that it goes on a Trip before pickup, with "Add to trip" beside it; the trip form appears only when something can be added. Addresses open in Maps and phone numbers are tap-to-call. The old Deliveries tab appears only when the Mover has old v1/v2 deliveries.

**Blocked by:** 06 (Orders in look D), 07 (Shared Messages, Notifications and Payout number)

**Status:** ready-for-agent

- [ ] On a phone the bottom bar has at most five items with unclipped labels
- [ ] Home lists today's pickups and deliveries
- [ ] My deliveries are grouped To do / On the road / Done, with the next step stated
- [ ] Addresses link to Maps; phone numbers are tel: links
- [ ] The legacy Deliveries tab is hidden for a Mover with no old deliveries and shown for one with
- [ ] Choose this delivery and Give back confirm in proper dialogs that state any Strike
- [ ] Results and errors appear next to the action, not only in a top banner
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
