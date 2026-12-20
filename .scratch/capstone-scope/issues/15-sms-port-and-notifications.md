# 15: SMS port and SMS notifications

**Paper:** Objective 2, Farmer 2 (notifications), Bulk Buyer 6

**What to build:** Add `shared/sms.py`, an SMS port like `payments/gateway.py`: `send(phone, text) -> message id`, selected by `SMS_PROVIDER` (`fake` in development and tests: it records messages, and a dev page shows them). Add an `SmsChannel` to `NOTIFICATION_CHANNELS` that texts the Account's verified phone for the notification kinds a person opts into (defaults: Order proposed, accepted, payment requested, picked up, arrived, Payout sent). Texts are at most 160 characters, plain ASCII, with the Order number. Accounts get an SMS setting (on, off) in their profile API and portals. Sending happens after commit and a failure never breaks the request (as with email). Record the SMS design in an ADR (two-way, identity by phone, confirmation codes, provider port).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Port with a fake provider and settings
- [ ] SmsChannel with per-kind opt-in and 160-character templates
- [ ] Profile setting in API and portals
- [ ] Every text comes from a message catalogue keyed by message id (English only now; each Account has an SMS language, default `en`, so two more languages can be added later as catalogue entries only)
- [ ] ADR for SMS
- [ ] Tests: opt-in, length, failure isolation
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
