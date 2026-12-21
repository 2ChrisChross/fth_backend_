# 10: SMS ORDERS replies list next steps

**Source:** Architecture walk-through of 2026-12-21, Q10 in `../spec.md`: noted as a possible later ticket, not part of the planned work.

**Status:** resolved (branch arch-10-sms-orders-next-steps)

**Blocked by:** 01

The `ORDERS` reply could list each Order's next commands (e.g. "ACCEPT 12 or DECLINE 12") from the Available Actions. Watch the one-text length and SMS cost (ticket 20 in capstone-scope).

## Comments

- 2026-12-21: Built (the owner asked for it). `ORDERS` ends each Order the
  Farmer can act on by text with the SMS Commands from their Available
  Actions (`farmers/sms_commands.py`: `NEXT_STEPS` maps `accept` →
  `ACCEPT 12 MM/DD`, `decline` → `DECLINE 12`, `picked_up`/`collected` →
  `PICKED 12`; `arrived` and `photo` have no SMS Command and are never
  named). E.g. `FTH Orders: 15 Okra 5.5kg P38.00: ACCEPT 15 MM/DD or DECLINE
  15; 14 Okra 10kg P35.00 pickup 12/24: PICKED 14`. Decisions: a proposed
  Order drops "new" when its commands follow (they say it, and the 4
  characters let a second Order fit more often); `ACCEPT` carries `MM/DD`
  so the Farmer isn't sent the usage text first; the commands are never cut
  nor dropped to fit more Orders, so with many Orders fewer are shown, with
  the count and "More in the app" as before (often one Order per Text when
  crop names are long). Still exactly one reply Text. No deadlines or
  consequences in the reply (no room). Text in `shared/sms_catalogue.py`
  (`orders.item_*_next`, `orders.step_*`, `orders.steps_or`).
