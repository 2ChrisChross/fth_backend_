# 05: Listings: app and SMS share the rules (candidate E)

**Source:** Architecture review of 2026-12-21 (candidate E), decisions Q28–Q32 in `../spec.md`.

**Status:** ready-for-agent

**Blocked by:** 03 (stock entry calls the lifecycle); 02 (the gate inside the Listing operations)

## Problem

`create_listing` and `update_listing` in `farmers/marketplace.py` raise DRF `ValidationError` and `Http404`, so the SMS adapter (`farmers/sms_commands.py`) pre-validates with `CropListingInput`, translates DRF exceptions, keeps its own map-pin check (`has_pin`, vs `refuse_unpinned`) and re-wraps the Crop Type check. `update_listing` reaches `businesses.order_flow.enter_stock` by a function-local import.

## What to build

- A Listing module (post, change price or stock, take down) that refuses in plain terms with a code and the field it is about, e.g. `price_not_positive`, `farm_no_pin`, `crop_type_not_supported`, `stock_below_ordered` (Q28).
- Each adapter checks only its own format (SMS parser; app JSON); every rule lives in the Listing module (Q29). The app renders today's JSON field errors; SMS renders its catalogue reply.
- One map-pin rule: a visible Listing needs a pinned Farm; a hidden one may wait (SMS `LIST` is always visible, so refused until pinned, as today) (Q30).
- Adding stock calls the Order lifecycle (03) openly so Preorders take their share first (Q31).
- No SMS take-down command here (Q32; ticket 08).

## Tests

- Listing module tests without the API client, one per rule and code.
- One HTTP and one SMS test per refusal that each adapter renders it as today.

## Checklist

- [ ] Listing module with coded refusals
- [ ] HTTP and SMS adapters only translate; SMS copies of checks deleted
- [ ] Stock entry through the lifecycle
- [ ] Tests at the agreed seams
- [ ] Docs: API_GUIDE, farmers/MOBILE_API_CHANGELOG.md (add-only codes), docs/ARCHITECTURE.md, docs/CHANGELOG.md

## Comments
