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
