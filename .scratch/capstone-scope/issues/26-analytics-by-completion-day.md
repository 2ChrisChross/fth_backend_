# 26: Farmer analytics count sales on the day they complete

**Source:** Grilling Q2 (owner, 2026-12-20)

**What to build:** In `GET /api/farmers/analytics/`, completed revenue and kg sold count in the month (and range) of each Order's `completed_at`, in Manila days. Order counts, `orders_by_status` and estimated revenue stay by the day the Order was proposed. The response says which date each figure uses, and the "Your sales" card's note is updated to match.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Completed figures by `completed_at`; others by proposal day
- [ ] Card copy says which day each figure counts on
- [ ] Tests: an Order proposed in October and completed in January counts its revenue in January; a Manila midnight boundary
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
