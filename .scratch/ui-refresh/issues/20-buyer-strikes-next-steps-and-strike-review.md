# 20: Buyers see why they got a Strike, what to do next, and can ask for a Strike Review

**What to build:** A Buyer who gets a Strike understands their mistake and has a chance to right it (owner, 2026-12-18). See **Strike** and **Strike Review** in `GLOSSARY.md`.

1. **Clear next steps.** On the Buyer's Profile (and in the Strike notification), each Strike shows:
   - what happened, in plain words, from its reason, with the Order it belongs to (linked);
   - the note Staff wrote, when there is one (`GET /api/businesses/strikes/` already returns it);
   - what to do now, per reason. For example, late payment: "Pay within 24 hours of the Payment request on your next Orders"; late withdrawal: "Withdraw at least 24 hours before the Pickup Date"; never collected: "Collect Buyer Pickups within 3 days"; an Unpaid block: "Contact Farm to Home to settle it", with the `CONTACT_PHONE` / `CONTACT_EMAIL` settings.
   - Tone: firm but kind and human, not scolding.
2. **Strike Review.** Under each Strike: "This was a mistake? Ask for a review", with a short required reason (max ~500 chars).
   - One review per Strike, within 30 days of the Strike (owner may change these numbers later; keep them in one place).
   - The request appears on Staff's **Needs attention** home as a new queue ("Strike Reviews"), and on the Buyer's Staff Account page next to their Strikes.
   - Staff either **remove** the Strike (it no longer counts: not in the Buyer's count, not toward suspension judgement, still visible to Staff in the history, marked removed with who and when) or **keep** it with a reply that the Buyer reads.
   - The Buyer is notified of the outcome (in-app; email like other review decisions).
   - The Buyer sees the review's state on the Strike: "Review asked on …", "Removed after review", or "Kept: <Staff reply>".
   - Every Staff decision goes in the audit log, like other Staff actions.
   - Permissions: reuse the Staff permission style already used for Order decisions (e.g. a `review_strikes` permission, like `lift_unpaid_block`).
3. Mover Strikes are out of scope for now (note it in Further Notes / ARCHITECTURE as a likely follow-up).

**Blocked by:** None (can start immediately). Ticket 18's Profile clean-up waits for this ticket.

**Status:** resolved (merge 803718f)

- [x] Buyer Profile shows each Strike: what happened, the Order, the Staff note, what to do now
- [x] Buyer can ask for a review once per Strike within 30 days, with a reason; later or repeated requests are refused with a clear message
- [x] Staff see open Strike Reviews on Needs attention and on the Buyer's page; can remove or keep with a reply; audit-logged; permission-gated
- [x] A removed Strike stops counting everywhere a Buyer's Strike count is used, and Staff still see it marked removed
- [x] Buyer notified of the outcome and sees the review state on the Strike
- [x] Tests at the API seam (Buyer and Staff endpoints) and Staff page; migration included; demo seed has a Buyer with a Strike so it can be seen
- [x] ARCHITECTURE and CHANGELOG updated
