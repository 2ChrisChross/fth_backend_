# 28: Shared pickup: the nudge and SHARE by text

**Source:** Grilling Q7, Q11, Q12 (owner, 2026-12-20)

**What to build:** Farmers learn that saying yes to Shared pickup helps: Orders open to it are shown to Movers first. The Shared pickup panel on the Farmer's Order says "Orders open to shared pickup are shown to Movers first, so yours may be picked up sooner." (never a promise). One notification, `order.shared_pickup_suggested` (app, and a text for SMS-only Farmers), goes once per Order when it is Accepted, a Mover will carry it, other Farms nearby ship to the same drop-off area in its window (ticket 12's count is above 0), and the Farmer has not said yes. New SMS Commands `SHARE <order>` and `NOSHARE <order>`, each confirmed with a Confirmation Code, set the same flag as `PUT …/shared-pickup/`, with the same rules (409 cases become replies).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Panel copy, honest wording
- [ ] One notification per Order, only when nearby Farms exist and the Farmer hasn't said yes
- [ ] `SHARE` / `NOSHARE` with Confirmation Codes, catalogue texts ≤ 160 characters, HELP updated
- [ ] Tests: notified once, not when no nearby Farms, not after yes; SHARE round trip; NOSHARE; refused when not Accepted or not Mover-carried
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
