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

**Status:** resolved (branch cap-39-rating-moderation)

- [x] `ratings.moderate` permission; dashboard queue for comments and Rating Reviews
- [x] Reject reasons; the writer sees the reason and can rewrite within the window
- [x] Rating Review: once per Rating; remove stars, comment or both; audited
- [x] Needs attention: pending items, and averages below 2.5 across 5 or more
- [x] Tests: unapproved comments hidden; rejected, rewritten and approved; one Rating Review only; removal changes the average; permission denied
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments
- 2026-12-20 (agent, ticket 39 built): decisions taken where the ticket left room, conservatively:
  - **Permission name:** Django permissions are `<app>.<codename>` and Ratings live in `businesses`, so `ratings.moderate` is `businesses.moderate_ratings`, declared on `Rating`, in no group.
  - **Only waiting comments are decided.** An approved comment can't be rejected later; it goes only through a Rating Review the person rated asks for. Staff decide only the text they read: the form carries the comment's `comment_changed_at` and a comment changed meanwhile is refused.
  - **Reasons:** abusive, personal details, not about this Order, other. "Other" needs a note for the writer; the other reasons take an optional one.
  - **Rewriting:** `answer()` still refuses changes after reveal. A rejected comment is rewritten through a new `PUT ratings/given/<id>/comment/` until the Rating's `window_closes_at`, which changes only the comment (not the stars); an empty rewrite removes the comment. Before reveal the usual PUT also works. Any change clears Staff's earlier decision.
  - **Rating Review:** only on a revealed Rating with stars ("No opinion" has nothing to remove), once, with a reason, and with no time limit (the ticket sets none). Keeping needs a note; removing takes an optional one. Removed stars keep their value for Staff (`stars_removed_at`) and leave every average through `scored()`; a removed comment gets the state `removed`.
  - **Who is told:** the writer when their comment is not shown (`rating.comment_not_shown`), the person who asked when a review is decided (`rating.reviewed`), both in the app only (no SMS, no email). The writer is not told when a review removes their stars or comment, and nobody is told of an approval.
  - **Low averages:** "below 2.5" compares the average as shown (one decimal, rounded half up), so 2.45 shows as 2.5 and is not listed. It is a Needs attention queue like the others, so it adds to the badges, but nothing else reads it.
  - **Screens:** one Staff **Ratings** page (Accounts menu) in the Strike Review layout, rather than adding Rating Reviews to the Strike Reviews page, because the permissions differ.
