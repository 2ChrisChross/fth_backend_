# 18: Consistency gaps found by the final check

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The ticket 17 screenshot pass (every page of the four portals at 390 px and 1366 px) found these gaps. None breaks a flow; each makes the portals feel less like one product. Some need a decision from the owner first (marked **decide**).

**Blocked by:** 17

**Status:** needs-triage

- [ ] **Status colours (decide).** The same state is drawn in different tones:
  - "Arrived" is amber (waiting) in the Mover's Mine list and the Staff Orders list, but green (done) on a Mover's Trip stops.
  - "Closed as Unpaid" is grey (ended) for the Farmer, while Staff show "Unpaid" in red (it blocks the Buyer).
  Decide per state, from whose point of view, and apply it in the view-model and on Staff pages.
- [ ] **Farmer accent vs "done" green (decide).** On Farmer Home and Orders, "Accept or decline" (your move, in the accent) is light green, close to the green "Completed" badge. Consider a darker or outlined `tone-you` for the Farmer.
- [ ] **Profile pages differ between portals:**
  - an empty value reads "Not set" (Buyer), "Not on file" (Farmer, Mover) or "Not given" (Staff);
  - Strikes are a badge (Buyer), a sentence (Mover), or not shown (Farmer);
  - Sign out is a link (Buyer), in a card (Farmer) or a full-width button (Mover), and the Mover's computer page shows it twice (sidebar and page);
  - Farmer Profile has no one-line lead and shows the phone number twice.
- [ ] **Phone top bar:** the Buyer has a bell with the unread count; the Farmer and Mover keep Notifications under More with no bell.
- [ ] **Staff sign-in** has no show-password button, unlike the three portals' sign-in.
- [ ] **Staff tables:** cell text sits at the top of a row while buttons are centred (Orders "Settle"/"Open" rows, Rate Card, a Mover's Vehicles); the last row of each Account page fact card keeps its bottom border.
- [ ] **Staff Orders:** "Recent Buyer Strikes" is a plain `<details>` without the chevron the other disclosures have; Order History shows "-" for an empty note.
- [ ] **Words and capitals:** "Add to trip" (button) vs "Add to a Trip" (badge); "Older deliveries" vs "Open Deliveries" and "My Deliveries"; Staff History "Picked Up" vs "Picked up" elsewhere.
- [ ] **Mover Trips:** a Trip with no Pickup Date has a narrower label column, so its facts don't line up with the other Trip cards.
- [ ] **Computer layout:** Farmer Home's "Proposals to accept" card stretches to its neighbour's height with empty space; Mover Vehicles and Drivers cards differ in height; Marketplace cards differ in height so their buttons don't line up.
- [ ] Meets the spec's quality bar; before/after screenshots of every touched page at 390 px and 1366 px; Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated.

## Consciously left by ticket 17

- **Orders list pane on a computer** scrolls inside its column beside the open Order. This is look D as chosen in the prototype (`prototype/buyer-orders-look`: `.pv-c-rows { max-height: 75vh; overflow: auto }`), not a stray scroll box.
- **Fake GCash pages** (`/api/payments/fake-gcash/…`) keep their plain development look: 27 px buttons, raw `+63…` numbers, a table wider than a phone. They stand in for GCash, only with DEBUG on, and are not part of any portal.
- **Day boundaries in UTC** (ARCHITECTURE §20 item 14): awaiting the owner's decision on `TIME_ZONE`.
