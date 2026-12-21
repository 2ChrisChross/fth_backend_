# 08: A text command to take a Listing down

**Source:** Architecture walk-through of 2026-12-21, Q32 in `../spec.md`: noted as a possible later ticket, not part of the planned work.

**Status:** resolved (branch arch-08-sms-take-down)

**Blocked by:** 05

An SMS-only Farmer can't take a Listing down by text today; they have to ask Staff. Possible command: `OFF 12`. Needs reply texts in the catalogue (and translations later). Taking down is never gated (Q20).

## Comments

- 2026-12-22: Built (the owner asked for it). `OFF <listing>` checks the
  Listing is the sender's (`reply.listing_unknown` otherwise, as STOCK and
  PRICE), says so with no code if it is already off sale
  (`reply.off_already`), else asks for a code (`confirm.off`: "FTH: Take
  Listing 12 Tomato off sale? Buyers can't order it then. Reply YES 4821
  within 10 min to confirm. Not you? Ignore this."); `YES` runs
  `listings.take_down` (`done.off`: "FTH: Listing 12 Tomato is off sale.
  Orders already made carry on. To sell it again, put it on sale in the
  app or send LIST for a new Listing."). Never gated (Q20): no
  `refuse_if_waiting`, and `TAKE_DOWN` skips the gate at `YES`. Decisions:
  the replies point to the app to put it back, because no SMS Command shows
  a hidden Listing again (`STOCK`/`PRICE` leave it hidden; `LIST` makes a
  new Listing on a new Crop); `OFF` joins the `HELP` list after PRICE (153
  of 160 characters); `HELP OFF` is `usage.off`; `NEXT_STEPS` (ticket 10)
  doesn't name it, as it isn't an Order action. Left open: an `ON <listing>`
  command, and `done.stock` saying "for sale" for a hidden Listing (§20
  item 43). Tests: `farmers/test_sms_take_down.py`.
