# 11: Weight thresholds and Ready Loads

**Paper:** Logistics 3 (scheduled trucking with weight thresholds), Admin 3

**What to build:** Staff set weight thresholds: the kg at which a Consolidation Group is worth dispatching, one value per destination province, with a default. A group at or over its threshold is a Ready Load: it is marked in the groups list and Movers whose saved filters (ticket 09) match get one `load.ready` notification per group (not again unless it changes). A group under the threshold shows how many kg it still needs. Below-threshold groups can still be chosen; the threshold is a signal, not a lock.

**Blocked by:** 10

**Status:** ready-for-agent

- [ ] Staff threshold editor (permission-guarded, audited)
- [ ] `ready` and `kg_to_threshold` on each group
- [ ] `load.ready` notification, de-duplicated
- [ ] Tests
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
