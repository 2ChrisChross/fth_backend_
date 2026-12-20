# 15: SMS port and SMS notifications

**Paper:** Objective 2, Farmer 2 (notifications), Bulk Buyer 6

**What to build:** Add `shared/sms.py`, an SMS port like `payments/gateway.py`: `send(phone, text) -> message id`, selected by `SMS_PROVIDER` (`fake` in development and tests: it records messages, and a dev page shows them). Add an `SmsChannel` to `NOTIFICATION_CHANNELS` that texts the Account's verified phone for the notification kinds a person opts into (defaults: Order proposed, accepted, payment requested, picked up, arrived, Payout sent). Texts are at most 160 characters, plain ASCII, with the Order number. Accounts get an SMS setting (on, off) in their profile API and portals. Sending happens after commit and a failure never breaks the request (as with email). Record the SMS design in an ADR (two-way, identity by phone, confirmation codes, provider port).

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-15-sms-port)

- [x] Port with a fake provider and settings
- [x] SmsChannel with per-kind opt-in and 160-character templates
- [x] Profile setting in API and portals
- [x] Every text comes from a message catalogue keyed by message id (English only now; each Account has an SMS language, default `en`, so two more languages can be added later as catalogue entries only)
- [x] ADR for SMS
- [x] Tests: opt-in, length, failure isolation
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Built: `shared/sms.py` (port, `send_message`), `shared/fake_sms.py` (fake provider, `OUTBOX`), the Fake SMS page `/api/sms/fake/` (DEBUG and `fake` only), `shared/sms_catalogue.py` (Message Catalogue, English), `shared/sms_notifications.py` (`SmsChannel`, added to the `NOTIFICATION_CHANNELS` default), `{role}/sms-settings/` and a "Text messages" panel on the three portals' Profile, ADR 0008. Migration `api.0025_sms_messages_and_settings` (`SMS_MESSAGES`, `SMS_SETTINGS`).
- Decision: there is no separate "arrived" notification kind; an Arrived Order texts the Buyer `order.payment_requested`, which is on by default. Defaults per role: Farmer `order.proposed`, `payout.sent`; Buyer `order.accepted`, `order.picked_up`, `order.payment_requested`; Mover Manager `payout.sent`. Optional: declined, withdrawn, cancelled, delivery chosen, completed.
- Decision: texts go only to a phone with `PHONE_NUMBERS.is_verified = 1` on a Verified Account. Older Verified Accounts whose phone row was never marked verified get no texts until Staff verify them again; owner to confirm.
- Decision: SMS is off by default for every Account (ticket 19 turns it on for SMS-only Farmers). Dates in texts are MM/DD, the format `ACCEPT` takes, so no month names need translating.
- `payout.sent` notifications now carry `payout_id`, so the text names the right Payout when a Farmer gets two for one Order.
- Deferred: STOP/START by text (a real provider may require it; ticket 21), a retention rule for `SMS_MESSAGES`, and a language choice in the portal panel (shown once there is a second language; the API already takes `language`).

