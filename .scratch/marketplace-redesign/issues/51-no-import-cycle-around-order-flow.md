# 51: No import cycle around `order_flow`

**What to build:** The code review of 2026-12-17 deferred this (docs/ARCHITECTURE.md §20 gap 15). `businesses/order_flow.py` is tied to the modules that build on it through imports inside functions: `withdraw` imports `cancellation.release_delivery`, `mark_paid` imports `completion.complete`, and `mover_data` imports `movers.models`. They are there because `completion`, `cancellation` and, through `cancellation`, `movers.releases` import `order_flow` at the top. Move the shared pieces so the dependencies point one way and these imports can be at the top of the module. Don't create a new cycle, and add a small test that imports the modules in each order. This is a refactor: no behaviour changes.

**Blocked by:** 50, 49 (they touch the same modules; do them first)

**Status:** ready-for-agent

- [ ] The pieces `order_flow` and the modules it calls share live in a module that imports none of them.
- [ ] `order_flow`, `completion`, `cancellation` and `movers.releases` have no imports inside functions.
- [ ] The dependencies point one way: nothing `order_flow` imports imports `order_flow` back.
- [ ] A test imports these modules fresh, starting from each one in turn, and fails on a cycle.
- [ ] No behaviour changes: the existing tests pass unchanged.

## Comments
