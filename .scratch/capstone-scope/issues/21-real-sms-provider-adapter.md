# 21: Real SMS provider adapter

**Paper:** Objective 2

**What to build:** Implement the provider chosen in ticket 20 behind the SMS port: sending, delivery receipts if offered, and the inbound webhook's request format and token check. `SMS_PROVIDER=<name>` switches to it. Tests use recorded responses; no real texts in CI. A management command sends one test text to a given number.

**Blocked by:** 15, 20

**Status:** ready-for-agent

- [ ] Adapter for send and inbound
- [ ] Delivery receipts mapped to message status where offered
- [ ] Test-text command
- [ ] Tests with recorded payloads
- [ ] ARCHITECTURE env table and ADMIN_GUIDE setup steps
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- From tickets 15-16 (2026-12-20): the adapter is a provider class returned by `shared.sms.get_provider()` with `name`, `send(phone, text) -> provider message id` and `parse_inbound(data) -> InboundSms or None`. The webhook checks `SMS_INBOUND_TOKEN` in the `X-SMS-Token` header today; if the provider can't send that header, change `token_ok` in `shared/sms_inbound.py` (never take the token from the query string, which reaches access logs).
- The parser already accepts the optional leading keyword `SMS_KEYWORD` (default `FTH`) that a shared provider number may require for a farmer's first text; set it to the keyword registered with the provider, or empty with a dedicated number.
- The `process_order_deadlines` cron job sends notifications too, so it needs `SMS_PROVIDER` and the provider's credentials on Render as well.

