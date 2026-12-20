# 36: Unsend a chat message

**Source:** Frontend team request C2 (2026-12-20, nice to have)

**What to build:** `DELETE …/conversations/{id}/messages/{message_id}/` by the sender only, within 15 minutes of sending (a setting, `MESSAGE_UNSEND_MINUTES`). The message is kept for Staff and reports but shown to both people as "Message unsent"; its text and attachment are no longer served. A message already reported to Staff can still be unsent, and the report keeps its copy. 403 for the other person, 409 after the limit.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Endpoint for each role's conversations
- [ ] Unsent messages served as "Message unsent" with no text
- [ ] Reports keep their copy
- [ ] Tests: sender within the limit, after it, the other person, a reported message
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
- 2026-12-20 (lead): 15 minutes is a default the owner can change.
