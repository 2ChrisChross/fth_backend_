# 16: Inbound SMS, identity and confirmation

**Paper:** Objective 2, Farmer 2

**What to build:** `POST /api/sms/inbound/` receives texts from the provider (authenticated by the provider's token, rate-limited, de-duplicated by provider message id). The sender is the Account whose verified phone matches (one phone per Account is already enforced); an unknown number gets one help text per day. A command parser (case-insensitive, extra spaces ignored) handles `HELP` and `ORDERS` (read-only) in this ticket and routes the rest to tickets 17 and 18. Any command that changes something replies with a summary and a 4-digit confirmation code ("Reply YES 4821 to confirm"), valid 10 minutes; only `YES <code>` from the same phone carries it out. A spoofed sender never sees the code. Every command and outcome is audited.

**Blocked by:** 15

**Status:** resolved (branch cap-16-inbound-sms)

- [x] Webhook with token check, throttle and idempotency
- [x] Sender lookup by verified phone; unknown and unverified senders handled
- [x] Parser with HELP and ORDERS
- [x] Confirmation-code round trip, expiry and one use
- [x] Audit entries
- [x] Tests with the fake provider
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Built: `POST /api/sms/inbound/` (`shared/sms_inbound.py`), the parser (`shared/sms_parser.py`), Confirmation Codes (`shared/sms_confirmations.py`, `SMS_CONFIRMATIONS`), `HELP [command]`, `ORDERS` and `YES <code>` (`farmers/sms_commands.py`), audit entries `SMS_COMMAND`, `SMS_FROM_UNKNOWN_NUMBER`, `SMS_THROTTLED`. Migration `api.0026_sms_confirmations_and_inbound_ids`. Settings `SMS_INBOUND_TOKEN`, `SMS_KEYWORD`, `SMS_TEXTS_PER_HOUR`, throttle `sms_inbound_ip`.
- Coordinator input (provider research): an optional leading service keyword, `SMS_KEYWORD` (default `FTH`, any case, empty means none), so `FTH LIST tomato 100 45` = `LIST tomato 100 45`; tested at the parser seam and over HTTP.
- Decision: the token comes in the `X-SMS-Token` header and the fake provider's body is `{"message_id", "from", "text"}`; ticket 21 maps the real provider's format and token place.
- Decision: an unverified Account's phone is treated like an unknown number (ticket 19 adds `VERIFY` for it). A phone shared by two Accounts (older data) is unknown too.
- Decision: a phone sending more than 30 texts an hour is ignored, with no reply, so a flood costs no texts.
- Decision: three wrong codes in a row cancel every open confirmation of that phone. Expired and wrong codes get different replies; neither reveals anything to a spoofer, since replies go to the real phone.
- The confirmation round trip (code texted, YES carries it out, expiry, one use, wrong codes, another phone) is tested with ticket 17's first commands, since ticket 16 has no command that changes something.
- Commands are for Farmers; Buyers and Mover Managers get a help text pointing to the app.

