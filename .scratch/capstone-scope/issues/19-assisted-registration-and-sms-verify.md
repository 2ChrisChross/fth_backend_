# 19: Staff-assisted registration and SMS VERIFY

**Paper:** Farmer 1, Admin 1

**What to build:** Farmers without smartphones are registered by Staff: a dashboard form takes the V2 registration fields and the documents Staff scan or photograph, and marks the Account SMS-only (no app password is shown to the Farmer; they can set one later). Review and the mailed Verification Code work as today (ADR 0001). The Farmer verifies by texting `VERIFY <code>` from the registered phone, which runs the same check as `verify-code/`. Record who registered the Farmer in the audit log.

**Blocked by:** 16

**Status:** ready-for-agent

- [ ] Staff registration form with document upload (permission-guarded)
- [ ] SMS-only flag; SMS turned on by default for these Accounts
- [ ] `VERIFY` command using the existing code check and throttles
- [ ] Tests
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
