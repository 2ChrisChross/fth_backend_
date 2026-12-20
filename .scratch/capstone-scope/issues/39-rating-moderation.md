# 39: Staff moderate Rating comments and Rating Reviews

**Source:** Owner grilling R5–R7, R9, R11, R15 (2026-12-20)

**What to build:**

**Permission:** a new Staff permission, `ratings.moderate`, in no group and granted person by person.

**Comment approval:**
- Every Rating comment waits for Staff approval before anyone but its writer sees it. The stars count straight away once the Rating is revealed.
- **Approve:** the comment is shown to the person rated and beside the average.
- **Reject:** Staff pick a reason (abusive, personal details, not about this Order, other):
  - the writer sees "Not shown" and the reason;
  - within the 7 days the writer can rewrite it, and it goes back for approval;
  - the person rated never sees a rejected comment.

**Rating Review:**
- The person rated can ask once per Rating, giving a reason.
- Staff can remove the stars, the comment or both, or keep the Rating, with a note.
- The person who asked sees the outcome.
- The screens reuse the Strike Review screens.

**Needs attention** lists:
- comments waiting for approval;
- open Rating Reviews;
- anyone whose average is below 2.5 across at least 5 revealed Ratings. This is information only: nothing happens automatically.

**Audit:** every approval, rejection and removal is audited.

**Blocked by:** 37

**Status:** ready-for-agent

- [ ] `ratings.moderate` permission; dashboard queue for comments and Rating Reviews
- [ ] Reject reasons; the writer sees the reason and can rewrite within the window
- [ ] Rating Review: once per Rating; remove stars, comment or both; audited
- [ ] Needs attention: pending items, and averages below 2.5 across 5 or more
- [ ] Tests: unapproved comments hidden; rejected, rewritten and approved; one Rating Review only; removal changes the average; permission denied
- [ ] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms
