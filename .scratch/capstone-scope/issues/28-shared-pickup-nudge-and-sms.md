# 28: Shared pickup: the nudge and SHARE by text

**Source:** Grilling Q7, Q11, Q12 (owner, 2026-12-20)

**What to build:** Farmers learn that saying yes to Shared pickup helps: Orders open to it are shown to Movers first. The Shared pickup panel on the Farmer's Order says "Orders open to shared pickup are shown to Movers first, so yours may be picked up sooner." (never a promise). One notification, `order.shared_pickup_suggested` (app, and a text for SMS-only Farmers), goes once per Order when it is Accepted, a Mover will carry it, other Farms nearby ship to the same drop-off area in its window (ticket 12's count is above 0), and the Farmer has not said yes. New SMS Commands `SHARE <order>` and `NOSHARE <order>`, each confirmed with a Confirmation Code, set the same flag as `PUT …/shared-pickup/`, with the same rules (409 cases become replies).

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-27-28-farmer-texts-and-shared-pickup)

- [x] Panel copy, honest wording
- [x] One notification per Order, only when nearby Farms exist and the Farmer hasn't said yes
- [x] `SHARE` / `NOSHARE` with Confirmation Codes, catalogue texts ≤ 160 characters, HELP updated
- [x] Tests: notified once, not when no nearby Farms, not after yes; SHARE round trip; NOSHARE; refused when not Accepted or not Mover-carried
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Built. The rule lives once in `farmers/shared_pickup.py` (`set_shared_pickup`), used by the PUT and by `SHARE` / `NOSHARE`; the nudge is sent after the acceptance commits, from the `delivery_opened` signal the farmers app now connects. No migration: an existing `order.shared_pickup_suggested` notification for the Order is the "once" record, checked with the Order row locked.
- Decision (no one to ask): "when it is Accepted" is read as checked when a Farmer accepts an Order a Mover carries, for that Order and for the nearby Open Deliveries it now pools with. Otherwise the first Farm to accept would never hear of the Farms that accept after it. Each Order still gets the nudge once at most.
- Decision: only Orders that are still Open Deliveries are nudged (not once a Mover chose them, since being shown first no longer helps then).
- Decision: `SHARE` on an Order already open (or `NOSHARE` on one not open) replies that it is already so, without a Confirmation Code, because nothing would change. Every real change is confirmed.
- Decision: the nudge is an SMS kind for Farmers, off by default for Farmers with the app and on for SMS-only Accounts (ticket 27).
- Known gaps (in ARCHITECTURE §20): an Order that gains nearby Farms only through a Delivery being given back is not nudged then; a Farmer who said no before any nearby Farm shipped can still be nudged once, since only "yes" is stored. HELP now uses 151 of 160 characters; ticket 41's new commands will need a shorter HELP.
- Reminder for the owner: tell the mobile app developers to show the panel line exactly and to open the Shared pickup panel from the new notification (farmers/MOBILE_API_CHANGELOG.md, "Shared pickup nudge and SHARE by text").
