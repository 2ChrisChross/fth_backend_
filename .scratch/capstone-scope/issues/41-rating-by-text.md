# 41: Rating and skipping by text

**Source:** Owner grilling R10, R21 and the gentler SMS version (2026-12-20)

**What to build:** SMS-only Farmers rate by text.

**New SMS Commands**, each confirmed with a Confirmation Code:
- `RATE <order> <stars>`: stars only, no comment. On an Order with a Mover, it rates the Buyer; `RATE <order> MOVER <stars>` rates the Mover.
- `SKIP <order>`: the confirmation reply is the "Are you sure?" step: "Ratings help everyone on Farm to Home. Reply YES 4821 to skip Order #12."
- `SKIP ALL`: the same confirmation.

**While a Farmer has Ratings Due (ticket 40):**
- Every command runs as usual, except commands that start new business (`LIST` and listing edits). Those get the rate prompt in place of the usual reply.
- One reminder text a day lists the Orders to rate and how: "Rate Order #12: reply RATE 12 5. Or SKIP 12."

**Texts:** the completion and day-3 texts (tickets 37 and 40) say how to rate by text. Every text is 160 characters or fewer, and HELP lists the new commands.

**Blocked by:** 37, 40

**Status:** ready-for-agent

- [ ] `RATE` (and `RATE … MOVER`), `SKIP`, `SKIP ALL`, each with a Confirmation Code
- [ ] New-business commands get the rate prompt while Ratings Due; others unchanged
- [ ] One reminder text a day while due
- [ ] Catalogue entries of 160 characters or fewer; HELP updated
- [ ] Tests: RATE round trip; MOVER; SKIP and SKIP ALL with the confirmation; LIST blocked while due; YES for an Order still runs while due; one reminder a day
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms
