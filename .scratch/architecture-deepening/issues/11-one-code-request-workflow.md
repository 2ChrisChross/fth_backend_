# 11: One Code Request workflow

**Source:** Architecture walk-through of 2026-12-21, Q41 in `../spec.md`: noted as a possible later ticket, not part of the planned work.

**Status:** resolved (branch arch-11-one-code-request-workflow)

**Blocked by:** none

`farmers/workflows.py` (Farmer Code Requests) and `shared/code_workflows.py` (other roles) are near-copies of review, issue, mark mailed and verify by hand; ticket 45 had to change both, and `dashboard/verification_views.py` branches on the model. ADR 0001 and ADR 0011 stay.

## Comments

- 2026-12-21 Built on branch `arch-11-one-code-request-workflow`, as the owner asked. One module, `shared/code_requests.py`, runs review, issue (and reissue), mark mailed and verify by hand for both tables, with the code lifetime, the encrypted copy and showing it again, and the letter (`dashboard/issued_codes.py` moved into it). Both tables stay, with no migration: a kind (`FARMERS`, `BUSINESSES`, `MOVERS`) is the interface over them and holds what differs. `farmers/workflows.py` and `shared/code_workflows.py` keep their function names as entry points, and their error classes are the module's. The queue and Show code / Download letter no longer branch on the model; the per-kind detail pages and URLs stay. Kept as before: a Farmer is not refused a code for `USERS.deleted_at` (no page sets it); Buyers and Mover Managers are. Redeeming a code stays per role (`farmers/verification.py`, `verify_account_code`); merging those is left for later. ADR 0001 and ADR 0011 hold.
