# 12: Mover Trips, Vehicles and Drivers

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** Trips read as run sheets: Vehicle plate, Driver, stops in order with their areas, total kg and Pickup Date; in-transit Trips come before completed ones. The Driver and Vehicle pickers mark who is already on an active Trip. Arrived (take photo) shows upload progress and buttons can't be tapped twice while working. Vehicles and Drivers are tidy lists with add forms; Remove is destructive and confirmed. A failed Payout is explained with its next step.

**Blocked by:** 11 (Mover portal: frame, home, Open and My deliveries)

**Status:** ready-for-agent

- [ ] Trip cards show plate, Driver, stops, total kg and Pickup Date; no unexplained "load 2%"
- [ ] Busy Drivers and Vehicles are marked in the pickers
- [ ] Buttons disable with progress during work; a double tap sends once
- [ ] Remove Vehicle / Driver is red and confirmed
- [ ] A failed Payout on the Mover's profile says what happened and what happens next
- [ ] Glossary words (Vehicle, Driver, Trip, Pickup Date; no "Truck", no "Delivery date")
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
