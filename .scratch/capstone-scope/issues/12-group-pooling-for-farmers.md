# 12: Group pooling for Farmers

**Paper:** Farmer 6

**What to build:** A Farmer's accepted Order that a Mover will carry shows pooling: how many other Farms nearby (same municipality) ship to the same drop-off area within the same window, and their total kg, as a count, never names or exact places. The Farmer can tick "I'm open to a shared pickup" on the Order, which Consolidation Groups (ticket 10) put first. The Farmer web Order view shows it as a simple "3 nearby Farms are shipping to San Fernando this week" panel.

**Blocked by:** 10

**Status:** ready-for-agent

- [ ] `pooling: {nearby_farms, total_kg, window_start, window_end}` on the Farmer's Order, or `null`
- [ ] Open-to-shared-pickup flag stored per Order and used in group ordering
- [ ] No other Farmer's name, Farm or pin is exposed
- [ ] Farmer web panel
- [ ] Tests including privacy
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
