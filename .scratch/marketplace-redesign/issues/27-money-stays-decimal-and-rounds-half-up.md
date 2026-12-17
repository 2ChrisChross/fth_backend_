# 27: Money stays Decimal and rounds half-up

**What to build:** Fix every place in the redesign that breaks the project's money rules ("Decimal, never float; rounded half-up to 0.01"; money changes take row locks inside a transaction). Found in the 2026-12-16 review:
- The Farmer's and Mover Manager's own Payout lists return amounts, deductions and totals as floats, while every other money field in the API is a Decimal.
- Amounts sent to Xendit are converted to float on the way out.
- The Staff Rate Card rounds with Python's default (half-even) mode, so 49.125 is saved as 49.12.
- Saving the Rate Card reads its bands without a lock and outside its transaction. Two Staff saving at once can overwrite each other, and the audit entry's "before" values can be stale.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Payout lists return amounts, deductions and totals in the same Decimal form as every other money field.
- [x] The amount sent to the gateway equals the stored amount exactly and is never built from a float.
- [x] Rate Card values round half-up to 0.01; a test saves 49.125 and gets 49.13.
- [x] A Rate Card save locks the bands inside its transaction, and the audit entry records the values it actually replaced.
- [x] The Payout amount type change is noted in `API_GUIDE.md` and the mobile API changelog.

## Comments

- 2026-12-17 (implementer, branch `ticket-27`): Done. Payout lists return Decimals rounded half-up (`payments/my_payouts.py`); because DRF writes Decimals as JSON numbers, the wire format is unchanged and the API guide and mobile changelog say so. Xendit amounts go out exactly as stored via `exact_amount()` and `json_body()` in `payments/xendit.py`, and a float amount is refused. The Rate Card rounds half-up and a save locks its bands inside one transaction (`dashboard/rate_card.py`). No migrations. See CHANGES.md "Ticket 27".

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
