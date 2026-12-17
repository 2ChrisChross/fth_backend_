# 17: Retire the old stylesheets and run the final check

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** Once every portal is on the shared look, the old Farmer-based base stylesheet and the Buyer and Mover recolourings are deleted, along with any CSS or markup nothing uses any more. Then the full screenshot pass and the 21 flows run across every portal, and anything still inconsistent with the spec is fixed or ticketed.

**Blocked by:** 08, 09, 10, 11, 12, 14, 15, 16

**Status:** ready-for-agent

- [ ] No page loads the old portal stylesheets; they are deleted
- [ ] A screenshot pass of every page at 390px and 1366px shows one consistent design with each portal's accent
- [ ] The 21 flows pass
- [ ] Remaining gaps against the spec are listed as new tickets
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
