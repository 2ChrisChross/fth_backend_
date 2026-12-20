# 27: SMS-only Farmers get every Order text that concerns them

**Source:** Grilling Q5 (owner, 2026-12-20)

**What to build:** An SMS-only Account (Staff-registered, ticket 19) gets by default every Order notification that concerns its Farmer: proposed, withdrawn, cancelled, picked up, completed, and payout sent (plus any new kind added for Farmers later, such as ticket 28's). Farmers with the app keep today's two defaults. The SMS setting stays editable. Each text fits 160 characters (catalogue test).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] SMS-only defaults cover every Farmer Order notification
- [ ] App Farmers' defaults unchanged
- [ ] Tests: an SMS-only Farmer is texted on withdraw, cancel, pickup and completion; an app Farmer is not
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
