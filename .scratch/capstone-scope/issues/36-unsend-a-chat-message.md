# 36: Unsend a chat message

**Source:** Frontend team request C2 (2026-12-20, nice to have)

**What to build:** `DELETE …/conversations/{id}/messages/{message_id}/` by the sender only, within 15 minutes of sending (a setting, `MESSAGE_UNSEND_MINUTES`). The message is kept for Staff and reports but shown to both people as "Message unsent"; its text and attachment are no longer served. A message already reported to Staff can still be unsent, and the report keeps its copy. 403 for the other person, 409 after the limit.

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-36-unsend-message)

- [x] Endpoint for each role's conversations
- [x] Unsent messages served as "Message unsent" with no text
- [x] Reports keep their copy
- [x] Tests: sender within the limit, after it, the other person, a reported message
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
- 2026-12-20 (lead): 15 minutes is a default the owner can change.
- 2026-12-20 (agent): built. Decisions taken without the owner, each the conservative reading:
  - Nothing is deleted: `unsent_at` on the message. Reports are per conversation and Staff read the live messages, so "the report keeps its copy" means Staff's report page still shows the stored text and images, marked "Unsent by the sender". No separate snapshot table.
  - Unsending one already unsent answers 200 again (even after the limit), so a retried DELETE is safe. Allowed while the conversation is blocked (it only removes content). No notification to the other person.
  - The API serves `body: ""` and `unsent: true`, not the words "Message unsent", so apps can tell an unsent message from one that says those words; apps show the words. Messages add `unsend_until` so apps know when to stop offering Unsend.
  - Unsent images stay in R2 for Staff; both people get 404 on their image route.
  - Left as a gap (ARCHITECTURE §20): the other person sees the change only on reloading the conversation (`after=` cursor), and a mock buyer still answers a message unsent within its 10-second wait.
