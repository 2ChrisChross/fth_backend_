# 35: Push notifications to phones (FCM)

**Source:** Frontend team request C1 (2026-12-20, nice to have)

**What to build:** Phones ring when the app is closed. Follow the SMS port pattern (ADR 0008): a push port with a `fake` provider and an FCM adapter, a channel in `NOTIFICATION_CHANNELS`, device tokens registered per Account (`POST/DELETE …/devices/`, one row per token, removed when FCM says it is invalid), and a per-Account switch. The FCM credentials come from the owner's Firebase project (ticket 38); without them push is off and logged, never an error.

**Blocked by:** 38 for the real FCM credentials (the code and fake provider can start now)

**Status:** ready-for-agent

- [ ] Push port, fake provider, FCM adapter
- [ ] Device token endpoints for each role
- [ ] Channel wired into notifications; per-Account switch
- [ ] Tests with the fake provider; invalid tokens removed
- [ ] ADR for push
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
