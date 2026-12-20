# 35: Push notifications to phones (FCM)

**Source:** Frontend team request C1 (2026-12-20, nice to have)

**What to build:** Phones ring when the app is closed. Follow the SMS port pattern (ADR 0008): a push port with a `fake` provider and an FCM adapter, a channel in `NOTIFICATION_CHANNELS`, device tokens registered per Account (`POST/DELETE …/devices/`, one row per token, removed when FCM says it is invalid), and a per-Account switch. The FCM credentials come from the owner's Firebase project (ticket 38); without them push is off and logged, never an error.

**Blocked by:** 38 for the real FCM credentials (the code and fake provider can start now)

**Status:** resolved (branch cap-35-push)

- [x] Push port, fake provider, FCM adapter
- [x] Device token endpoints for each role
- [x] Channel wired into notifications; per-Account switch
- [x] Tests with the fake provider; invalid tokens removed
- [x] ADR for push
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent, branch cap-35-push): built. Port `shared/push.py`
  (`PushChannel`), fake provider `shared/fake_push.py`, FCM HTTP v1 adapter
  `shared/fcm.py` (urllib; signs the service-account JWT itself), endpoints
  `shared/push_api.py` (`devices/`, `push-settings/` under each role),
  migration `api.0030_push_devices_and_settings`, ADR 0010. Decisions made
  without anyone to ask, each the conservative choice:
  - **`cryptography` is not added to requirements.txt.** RS256 needs an RSA
    library and none is in requirements.txt (the venv has `cryptography`
    only because test tools bring it). The adapter is complete and tested,
    but imports it lazily and refuses to start without it: push stays off
    with a WARNING. Ticket 38 must add `cryptography` (one line; the venv
    has 51.0.1) with the service account. Hand-written RSA was rejected (not
    timing-safe, nobody to review it). The adapter's tests skip where the
    library is missing, which includes CI's unit job today.
  - `PUSH_PROVIDER` defaults to `fcm` in production (so ticket 38 is only
    the key and the library), `fake` with DEBUG and in tests.
  - Push is **on by default** per Account (no row = on): only phones that
    registered after the OS permission prompt get anything. One switch, no
    per-kind choice; every notification kind is pushed.
  - A token registered again by another Account **moves** to it (the phone
    changed hands); `DELETE` answers 204 even for another Account's token
    and changes nothing then. At most 10 phones per Account (the least
    recently seen is dropped).
  - Tokens removed on `UNREGISTERED`, `SENDER_ID_MISMATCH`, and
    `INVALID_ARGUMENT` only when FCM names `message.token`; any other
    failure keeps the token (logged, no retry).
  - No web-portal change: the portals get no push (web push needs a service
    worker and VAPID keys), so they show no switch.
  - Unrelated, seen while running `shared`: `shared.test_sms_only_texts`
    `test_the_sms_setting_of_an_sms_only_account_stays_editable` fails on
    0c90c45 because ticket 37 added `order.rate_requested` to the Farmer
    kinds and that test's `FARMER_KINDS` list was not updated. Not touched
    here.

