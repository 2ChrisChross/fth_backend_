# 03: DA Reference Prices

**Paper:** Farmer 4, Admin 3 (reference prices)

**What to build:** Staff record Reference Prices per crop type: a low and high price per kg, the market or area, the date observed and the source (for example the Department of Agriculture's Bantay Presyo price monitoring, entered by hand; there is no DA API). The Farmer's pricing response (`GET listings/{id}/pricing/`) and the Listing form show the latest Reference Price for the Crop's type beside the cost-based suggestion, with its date and source, or nothing when none exists. A Reference Price older than 14 days (a setting) is shown as old. Copy says it is a reference, not a set price: Farm to Home does not set or enforce prices (Price Act, paper Chapter II).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Staff create, edit and retire Reference Prices (permission-guarded, audited), with history kept
- [ ] `reference_price` in the pricing response: `{low, high, market, observed_on, source, is_old}` or `null`
- [ ] Farmer web pricing panel and Listing form show it with the reference wording
- [ ] Tests: latest wins, old flag, none
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
