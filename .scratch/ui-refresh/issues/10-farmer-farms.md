# 10: Farmer Farms: Crops and Listings

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The Farms page uses the glossary's Crop and Listing: each Crop card shows its stock and a "For sale" part listing its Listings with price per kg, Listed/Hidden and whether the Farmer delivers, built on ticket 02's controls. Main actions stay on the card; rarely used ones (calendar, expenses, growth photos, crop photo) go under "More". The suggested price is explained in one line and can be applied to a Listing. The page scrolls as a normal page.

**Blocked by:** 02 (Farmer can sell from the website), 09 (Farmer portal: frame, home, Orders, Profile)

**Status:** ready-for-agent

- [ ] Crop cards show stock; each Listing shows price, Listed/Hidden and delivery, editable in place
- [ ] "Add crop" leads straight to setting stock and price
- [ ] Rare actions are under "More"; a Crop card fits without three rows of buttons on a phone
- [ ] The suggested price can be applied to a Listing; no "Saved" text shows before anything is saved
- [ ] The farm list is not a scroll box inside the page
- [ ] No "Delivery date" in the calendar dialog (glossary: Pickup Date)
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
