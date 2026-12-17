# 51: No import cycle around `order_flow`

**What to build:** The code review of 2026-12-17 deferred this (docs/ARCHITECTURE.md §20 gap 15). `businesses/order_flow.py` is tied to the modules that build on it through imports inside functions: `withdraw` imports `cancellation.release_delivery`, `mark_paid` imports `completion.complete`, and `mover_data` imports `movers.models`. They are there because `completion`, `cancellation` and, through `cancellation`, `movers.releases` import `order_flow` at the top. Move the shared pieces so the dependencies point one way and these imports can be at the top of the module. Don't create a new cycle, and add a small test that imports the modules in each order. This is a refactor: no behaviour changes.

**Blocked by:** 50, 49 (they touch the same modules; do them first)

**Status:** resolved

- [x] The pieces `order_flow` and the modules it calls share live in a module that imports none of them.
- [x] `order_flow`, `completion`, `cancellation` and `movers.releases` have no imports inside functions.
- [x] The dependencies point one way: nothing `order_flow` imports imports `order_flow` back.
- [x] A test imports these modules fresh, starting from each one in turn, and fails on a cycle.
- [x] No behaviour changes: the existing tests pass unchanged.

## Comments

- 2026-12-17 (implementer, branch `ticket-49-51`): shared pieces moved unchanged to `businesses/order_core.py` (`OrderFlowError`, `money`, totals, `crop_label`, `notify_order`, `locked_terms`, `record`) and `movers/deliveries.py` (`active_delivery`, `release_delivery`). `order_flow` imports `completion`, `movers.deliveries` and `movers.models` at the top; callers import the shared pieces from `order_core` (no re-exports). Also moved to the top: `orders_v3`'s `payments.service` import and `payments.service`'s `payouts` import. New `businesses/test_import_order.py`: no function-level imports in the seven modules, and each imported first in a fresh interpreter pulls in none above it. Not done: `orders_v3.OrderV3UnchosenChoiceView` still imports `movers.releases` in the function (`movers/open_deliveries.py` imports `flow_error_response` from `orders_v3`); it is what remains of ARCHITECTURE §20 gap 15. Existing tests changed only in their import lines. See CHANGES.md "Ticket 51".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3`; 541 tests and 25 portal JS tests pass there.
