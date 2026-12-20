# 16: Inbound SMS, identity and confirmation

**Paper:** Objective 2, Farmer 2

**What to build:** `POST /api/sms/inbound/` receives texts from the provider (authenticated by the provider's token, rate-limited, de-duplicated by provider message id). The sender is the Account whose verified phone matches (one phone per Account is already enforced); an unknown number gets one help text per day. A command parser (case-insensitive, extra spaces ignored) handles `HELP` and `ORDERS` (read-only) in this ticket and routes the rest to tickets 17 and 18. Any command that changes something replies with a summary and a 4-digit confirmation code ("Reply YES 4821 to confirm"), valid 10 minutes; only `YES <code>` from the same phone carries it out. A spoofed sender never sees the code. Every command and outcome is audited.

**Blocked by:** 15

**Status:** ready-for-agent

- [ ] Webhook with token check, throttle and idempotency
- [ ] Sender lookup by verified phone; unknown and unverified senders handled
- [ ] Parser with HELP and ORDERS
- [ ] Confirmation-code round trip, expiry and one use
- [ ] Audit entries
- [ ] Tests with the fake provider
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
