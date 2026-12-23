# 01: A retention schedule: keep what the law needs, anonymise the rest

**Status:** needs-info (owner decisions below; some points for a lawyer)

**Blocked by:** soft-deletes 01 (being built)

**Source:** owner, 2026-12-24: "Yes, but check on the philippine law first" (on blanking a deleted account's personal details after a set time while keeping business data for statistics). Research, with citations: `.scratch/private/data-privacy-retention.md` (research, not legal advice).

## What the law says (short)
- Storing is processing. Personal data may be kept only for its purpose, for legal claims, for a legitimate business purpose, or because a law requires it, and **never "in perpetuity in contemplation of a possible future use yet to be determined"** (RA 10173 s.11(e)-(f); IRR s.19). The NPC expects a written retention policy that users are told about (Circular 2023-06).
- Data is outside the Act only when truly anonymous. **Blanking names but keeping the user id is pseudonymised, still personal data**, all the more because tax records tie that id to a name and TIN.
- Erasure requests: answer within 30 working days (+15 with reasons); may be refused in part for legal obligations or claims, with reasons; reaches backups.
- Laws that make us keep records: tax books and records 5 years from the day after the annual return deadline (NIRC s.235 as amended by RA 11976), about 6½ years: Payments, Payouts, the Order facts behind them, invoices, TINs. Internet Transactions Act (RA 11967) s.21: verify and keep online merchants' (Farmers') identity; claims for 2 years (s.28). Written-contract claims up to 10 years (Civil Code art. 1144).

So soft delete is right as a first step (an undo window, and blocking what the law makes us keep), but the end of each record's life must be anonymise-then-erase, not keep forever.

## Proposed schedule (defaults; owner to confirm)
| Data | Keep identifiable | Then |
|---|---|---|
| Profile, contacts, Farm location, GCash number of a deleted account with nothing owed | an undo window (default 90 days) | blank what no row below needs |
| Same, with an unpaid Payment, Strike or open Problem | until settled + claims window | as above |
| Payments, Payouts, Order money facts, invoices, TINs | tax period (~6½ years), hidden from the app, Staff finance only | anonymise |
| Accepted Farmer's ID and permits | while listed | erase the image 2 years after closure; keep a check record (ID type, date, which Staff; no number) for the tax period |
| Rejected applicants' IDs and permits | 90 days (today) | erase files (today) and blank the rest of the application |
| Accepted Buyers' and Mover Managers' IDs | while active | erase after the undo window |
| Listings, prices, expenses, the Farmer's own sales figures, crop and Farm photos | while active | after the undo window: turn into anonymous aggregates; keep crop-only photos unlinked and with location data stripped |
| Deliveries, Driver details, plates, messages, Problem notes | 2 years after the Order closes (longer if disputed) | anonymise or erase |
| SMS logs, push tokens, sessions | 90 days to 1 year | erase |
| Security and Staff audit logs | 1–2 years (longer for incidents) | erase |
| Backups | rotate within 30–90 days | expire |
| Anonymous aggregate statistics | no limit | — |

## What to build (once confirmed)
- A nightly step in `run_daily_maintenance` that applies the schedule: blanks identifiers, breaks the link to the user id, erases R2 files, never copies personal data into its log, statistics tables or exports; dry-run mode like the existing steps.
- Anonymous aggregate statistics tables filled before raw rows are anonymised, so statistics survive.
- A Staff route to answer an erasure request: block now, erase what the law doesn't need, record the request and reply.
- The privacy notice wording (purposes incl. statistics, the retention periods): for the owner and a lawyer.

## Decisions needed from the owner
See the questions put on 2026-12-24.

## Open questions for a lawyer
Which records count as accounting records under s.235; tax period vs 10 years for transaction records; how long to keep ID evidence for the Internet Transactions Act's good-faith defence (its IRR couldn't be opened); whether Movers are online merchants; whether our anonymisation passes the NPC's test; who controls Drivers' data; whether "block now, anonymise at the end of the tax period" answers an erasure request.

## Comments
