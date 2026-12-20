# 29: Staff SMS tester while the fake provider is on

**Source:** Grilling Q9, Q13, Q14 (owner, 2026-12-20: the Render server is for testing only for now)

**What to build:** Staff test two-way SMS on the server before a real provider is chosen. While `SMS_PROVIDER=fake` (DEBUG on or off), Staff with the new permission `shared.test_sms` (in no group) get a dashboard page and JSON endpoints: send a Text as any phone (handled exactly like the inbound webhook), and read the latest Texts sent and received, with Confirmation Codes shown in full. The fake provider keeps the full text of what it sent in a table that only the tester reads, so codes are visible across workers and cron processes; `SMS_MESSAGES` still never stores a code. Every use is audited (who, which phone, not the code). The tester answers 404 once any real provider is set, and the README and ADMIN_GUIDE warn that while it is on, a tester can act as any Farmer by text, so it is for test servers only. The DEBUG-only Fake SMS page can then be retired or kept for local use.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-29-sms-tester)

- [x] Permission `shared.test_sms`, in no group
- [x] Dashboard page and JSON endpoints (send as a phone; latest texts with codes)
- [x] Full outgoing texts kept only while fake, readable only by the tester
- [x] 404 with a real provider; audited
- [x] Tests: permission, 404 cases, a LIST → YES round trip through the endpoints, no code in SMS_MESSAGES
- [x] ADR 0008 amended
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Built 2026-12-20 on branch `cap-29-sms-tester`. Page `/dashboard/sms-tester/` ("SMS tester", menu group Accounts, shown only while the fake provider is on), JSON `POST /dashboard/sms-tester/send/` and `GET /dashboard/sms-tester/texts/?phone=&limit=` ([dashboard/sms_tester.py](../../../dashboard/sms_tester.py)). Migration `api.0029_sms_tester` (after `api.0028`): the `FAKE_SMS_TEXTS` table (`FakeSmsText`) and the permission on `SmsMessage`.
- **Permission name:** the ticket says `shared.test_sms`; the `shared` app's label is `api` (kept for historical migrations), so the permission is `api.test_sms`, like `api.review_payout_number_changes`.
- **Decisions (no one to ask; conservative choices):**
  - 404 comes before the sign-in check, so with a real provider (or SMS off) nobody can tell the tester exists; with the fake provider, no session → sign-in redirect, no permission → 403.
  - The fake provider's copy keeps a day (`KEEP_FOR`), pruned on each fake send, written in a savepoint so a failure never breaks sending. After switching to a real provider, up to a day of old rows stay until deleted (ARCHITECTURE §20 gap 35).
  - Reading is audited too (`SMS_TESTER_READ`, phone filter and count), as "every use". Texting is `SMS_TESTER_TEXTED` with target the Text received and the phone. Neither keeps the text, so a `YES <code>` never reaches the audit log.
  - The tester's message id is `tester-<uuid>`; the text goes through `provider.parse_inbound` and `receive()`, the same path as the webhook (per-phone limit included). The webhook's token and IP throttle are not applied: the session, the permission and the audit stand in for them.
  - Full texts are shown only for rows the log shows as sent by the fake provider, so an inbound message id can never show a sent text.
  - The DEBUG-only Fake SMS page is kept for local use and now reads the same table instead of the in-process `OUTBOX`; `OUTBOX` stays for tests.
  - `farmers/MOBILE_API_CHANGELOG.md` is unchanged: Staff-only dashboard routes, no app change.
