# 11: One Code Request workflow

**Source:** Architecture walk-through of 2026-12-21, Q41 in `../spec.md`: noted as a possible later ticket, not part of the planned work.

**Status:** needs-triage

**Blocked by:** none

`farmers/workflows.py` (Farmer Code Requests) and `shared/code_workflows.py` (other roles) are near-copies of review, issue, mark mailed and verify by hand; ticket 45 had to change both, and `dashboard/verification_views.py` branches on the model. ADR 0001 and ADR 0011 stay.

## Comments
