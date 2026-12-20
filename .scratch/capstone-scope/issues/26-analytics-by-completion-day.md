# 26: Farmer analytics count sales on the day they complete

**Source:** Grilling Q2 (owner, 2026-12-20)

**What to build:** In `GET /api/farmers/analytics/`, completed revenue and kg sold count in the month (and range) of each Order's `completed_at`, in Manila days. Order counts, `orders_by_status` and estimated revenue stay by the day the Order was proposed. The response says which date each figure uses, and the "Your sales" card's note is updated to match.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-23-26-good-until-and-analytics)

- [x] Completed figures by `completed_at`; others by proposal day
- [x] Card copy says which day each figure counts on
- [x] Tests: an Order proposed in October and completed in January counts its revenue in January; a Manila midnight boundary
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Built. Decisions, taken without anyone to ask:
  - "Says which date each figure uses" is a `counted_on` object in the
    answer: `orders`, `orders_by_status` and `estimated_revenue` →
    `proposed_at`; `kg_sold` and `revenue` → `completed_at`.
  - A Completed Order with no `completed_at` (completed before the field
    was recorded) counts its sale on its proposal day, so old sales are not
    dropped from every range.
  - `orders_by_status.completed` stays on the proposal day as the ticket
    says, so it can differ from the Orders behind a month's revenue; the
    docs and the mobile changelog warn not to derive one from the other.
  - Range edges are now Manila midnights explicitly, not the server's
    current zone (the same while `TIME_ZONE` is Asia/Manila).
