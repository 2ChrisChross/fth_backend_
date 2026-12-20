# 29: Staff SMS tester while the fake provider is on

**Source:** Grilling Q9, Q13, Q14 (owner, 2026-12-20: the Render server is for testing only for now)

**What to build:** Staff test two-way SMS on the server before a real provider is chosen. While `SMS_PROVIDER=fake` (DEBUG on or off), Staff with the new permission `shared.test_sms` (in no group) get a dashboard page and JSON endpoints: send a Text as any phone (handled exactly like the inbound webhook), and read the latest Texts sent and received, with Confirmation Codes shown in full. The fake provider keeps the full text of what it sent in a table that only the tester reads, so codes are visible across workers and cron processes; `SMS_MESSAGES` still never stores a code. Every use is audited (who, which phone, not the code). The tester answers 404 once any real provider is set, and the README and ADMIN_GUIDE warn that while it is on, a tester can act as any Farmer by text, so it is for test servers only. The DEBUG-only Fake SMS page can then be retired or kept for local use.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Permission `shared.test_sms`, in no group
- [ ] Dashboard page and JSON endpoints (send as a phone; latest texts with codes)
- [ ] Full outgoing texts kept only while fake, readable only by the tester
- [ ] 404 with a real provider; audited
- [ ] Tests: permission, 404 cases, a LIST → YES round trip through the endpoints, no code in SMS_MESSAGES
- [ ] ADR 0008 amended
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
