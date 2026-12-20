# 18: SMS Orders

**Paper:** Farmer 2 (order notifications and replies)

**What to build:** Farmers answer proposals by text: `ORDERS` lists proposed and accepted Orders (number, crop, kg, Agreed Price, Pickup Date), `ACCEPT <order no.> <pickup date>` and `DECLINE <order no.> [reason]` go through the confirmation code, and `PICKED <order no.>` marks a Buyer Pickup or a Farmer-delivered Order Picked Up. `ARRIVED` stays app-only because it needs a photo. The proposal notification text already tells the Farmer how to answer.

**Blocked by:** 16

**Status:** ready-for-agent

- [ ] Commands using `order_flow`, the same rules as the API
- [ ] Dates accepted as `12/24` or `2026-12-24`, in Philippine time
- [ ] Tests including wrong-status and wrong-Farmer cases
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
