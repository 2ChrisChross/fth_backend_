# 16: Legal opinion on BSP registration

**What to build:** A Philippine lawyer's written opinion on whether Farm to Home must register with the Bangko Sentral ng Pilipinas (BSP), as an Operator of Payment Systems or under the merchant-acquisition rules, to collect Buyers' Payments and send Payouts (ADR 0002). The key question: if the gateway's split feature (Xendit xenPlatform or PayMongo) settles shares directly to Farmers' and Movers' sub-accounts, so the money never passes through Farm to Home's own bank account, does Farm to Home fall outside the rules? Holding the Delivery Fee until the Order completes, and the Preorder Farmer Payout until Ready for Delivery, are part of the question.

**Blocked by:** None (can start immediately)

**Status:** ready-for-human

- [ ] Written opinion received.
- [ ] Any required registration or design change is recorded as an ADR.
- [ ] Real (non-sandbox) Payments are allowed only after this ticket is resolved.

- 2026-12-17 (Claude): A brief for the lawyer is drafted: `.scratch/private/bsp-legal-brief.md` (git-ignored, because the repo is public). The question has changed since this ticket was written: under ADR 0005 Buyers pay on receipt, nothing is held until delivery or harvest, and the code uses one ordinary Xendit account in Farm to Home's name, not xenPlatform sub-accounts or split settlement, so Buyer money does sit in Farm to Home's Xendit balance until the Payouts go out. Section 5 of the brief lists ten facts the owner confirms before sending.
