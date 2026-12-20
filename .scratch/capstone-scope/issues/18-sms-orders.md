# 18: SMS Orders

**Paper:** Farmer 2 (order notifications and replies)

**What to build:** Farmers answer proposals by text: `ORDERS` lists proposed and accepted Orders (number, crop, kg, Agreed Price, Pickup Date), `ACCEPT <order no.> <pickup date>` and `DECLINE <order no.> [reason]` go through the confirmation code, and `PICKED <order no.>` marks a Buyer Pickup or a Farmer-delivered Order Picked Up. `ARRIVED` stays app-only because it needs a photo. The proposal notification text already tells the Farmer how to answer.

**Blocked by:** 16

**Status:** resolved (branch cap-18-sms-orders)

- [x] Commands using `order_flow`, the same rules as the API
- [x] Dates accepted as `12/24` or `2026-12-24`, in Philippine time
- [x] Tests including wrong-status and wrong-Farmer cases
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Built 2026-12-20. `ORDERS` was built in ticket 16; this ticket adds `ACCEPT`, `DECLINE` and `PICKED` and refuses `ARRIVED` with a pointer to the app. The `order.proposed` text already says "Reply ACCEPT <order> MM/DD (pickup date) or DECLINE <order>".
- Dates: `MM/DD` (or `M/D`) and `YYYY-MM-DD` only; Filipinos write month first, so `DD/MM` is not tried. A month/day takes the year that puts it nearest today in Philippine time: on 12/20 `01/05` is next January and `12/19` is yesterday (refused as past). The confirmation text shows the full `MM/DD/YYYY` so the Farmer sees the year before replying YES.
- Before asking for a code the handler checks the Order is the sender's and in the needed status, and that the date is not past (`order_flow.check_pickup_date`, extracted from `accept`), so a Farmer doesn't pay for a round trip that must fail. Everything else (Preorder harvest window and 80% cap, stock, a status change in between) is order_flow's check at `YES`, answered `reply.not_done` with its message.
- Another Farmer's Order number is answered exactly like a missing one.
- `PICKED` on a Mover-carried Order is refused (`reply.mover_picks_up`); the API gives 404 there too.
- `farmer_picked_up` (farmers/orders_v3.py) now holds the picked-up rule for both the API view and SMS; the view's response is unchanged.
