# 47: Portal fixes from the UI/UX research (accessibility, forms, rating skip, Staff dashboard)

**Source:** Owner, 2026-12-20: "Yes, do portal fixes.", answering the lead's offer after the UI/UX research (`.scratch/capstone-scope/ui-ux-research.md`, "Changes worth making in the web portals and Staff dashboard", items 1–9 and 13). Sources for each item are cited there.

**What to build** (the web portals and the Staff dashboard; no API change):
1. **Field borders reach 3:1** (WCAG 2.2 1.4.11): darken `--fth-grey-line` for form fields, selects and tracker circles (e.g. `#7d8696`); card lines may stay light.
2. **The Verification Code field takes a pasted code:** `maxlength` matches the server's `CODE_INPUT_MAX_LENGTH`, with a hint giving the format ("8 letters and numbers, as on your letter, e.g. ABCD-EFGH; spaces and dashes are fine"), `autocomplete="one-time-code"`, `autocapitalize="characters"`, `spellcheck="false"`. One field, never one box per character (WCAG 3.3.8).
3. **Specific error messages and an error summary** (GOV.UK): one message per field saying what to do, no reliance on the browser's own message; a "There is a problem" summary at the top of a form, linking to each field, focused on submit.
4. **Examples in hints, not placeholders.**
5. **No `type="number"`** for money, kilograms or hectares: `type="text"` with `inputmode="decimal"` or `numeric`, validated the same.
6. **Date of birth as Day, Month and Year fields** (GOV.UK date input), sent to the API as today's ISO date.
7. **The skip-rating confirmation is neutral** (FTC, OECD, EU DSA recital 67): both buttons equal weight; plain wording that says a skip is final and can't be undone; no guilt wording.
8. **Fewer, stronger Staff confirmations:** no confirm dialog on ordinary, undoable edits (adding or editing a crop type, crop name, reference price, calendar season and the like); destructive or irreversible actions (deleting an Account, rejecting, cancelling an Order, closing as Unpaid) keep one, and **deleting an Account makes Staff type its name** to confirm.
9. **An Account timeline:** the Account and Code Request pages show that Account's audit history, newest first, with who and when (MoJ Timeline pattern), only to Staff who may read the audit log.
10. **Help on every portal page:** "Contact Farm to Home" (`_contact.html`) in the shared frame, in the same place on every page (WCAG 3.2.6).

**Out of scope here:** translation markup (research item 14), registration without a map pin (item 15, an owner decision), filters, table captions, column resizing, tab label size, "saved or not" messages (items 10–12, 16, 17).

**Blocked by:** none

**Status:** resolved (branch cap-47-portal-fixes)

- [x] 1 Field border contrast
- [x] 2 Code field
- [x] 3 Error messages and summary
- [x] 4 Hints, not placeholders
- [x] 5 No number inputs
- [x] 6 Date of birth fields
- [x] 7 Neutral skip confirmation
- [x] 8 Staff confirmations
- [x] 9 Account timeline
- [x] 10 Help on every page
- [x] Docs: docs/ARCHITECTURE.md, docs/CHANGELOG.md, dashboard/ADMIN_GUIDE.md (confirmations, timeline)

## Comments

### 2026-12-20, agent

Built test-first on `cap-47-portal-fixes` (from 3ea0fc9). Decisions:

- **1 Borders:** `--fth-grey-line` is `#7d8696` everywhere it is used, not
  only on fields, so dashed empty states and receipt rules are darker too;
  they read well in the screenshots. `shared/test_look.js` computes the
  WCAG ratio against white and every page tint.
- **2 Code field:** one shared partial, `shared/_code_input.html`, for the
  Farmer page and the Buyer/Mover "Trouble signing in?" form.
- **3 Errors:** the summary is on the registration forms (the long,
  multi-field forms). Sign-in, recovery and the dashboard forms keep their
  one message under the form. Messages live in one table, `MISSING` in
  `registration.js`, rather than in template attributes, so ticket 46's
  template changes (which fields are required) merge without conflict; a
  field that becomes optional simply never shows its message. Number
  fields on dashboard forms still show their message in the browser's
  bubble (`setCustomValidity`), but the words are ours.
- **4 Hints:** placeholders that held examples are now "For example …"
  hints; the farm-size placeholders were dropped (the label says hectares).
  Instruction-style placeholders drawn by JS (for example the Ratings
  comment box) were left alone.
- **5 Numbers:** `type="text" data-number` with `inputmode`, and
  `data-min`/`data-max`/`data-places`. Not `data-step`: registration.js
  finds its steps with `[data-step]`, and the first version broke the
  Buyer and Mover steps ("Step 1 of 8"), caught in the screenshots; a test
  now checks each registration page marks only its 4 steps. The server
  still validates every number. The developer simulator and Region III
  picker keep `type="number"`.
- **6 Date of birth:** the Month field also takes a name ("Mar"); the
  hidden `date_of_birth` gets the ISO date, so the API is unchanged.
- **7 Skip:** "A skip is final. You can't rate Order #12 later." Skip and
  Rate now are both plain buttons; Rate now keeps the focus so Enter or
  Escape never skips by accident.
- **8 Staff confirmations:** dialogs removed from Save/Add on crop types,
  categories (also Rename, Retire, Bring back), crop names (also Remove),
  Reference Prices, calendar seasons and weight thresholds (a threshold
  save may announce Ready Loads, but it can be set back). Kept: Delete,
  Reject, Match, Approve of proposals, Reference Price Retire, season and
  threshold delete, Rate Card, Payouts, payout numbers, Order actions,
  Strike/Rating decisions, document revoke, verify by hand, new code. Only
  Farmers have a Staff delete, so "type its name" is on the Farmer page:
  the username, or the full name when there is none, compared ignoring
  capitals and extra spaces; the server refuses a mismatch.
- **9 Timeline:** an inclusion tag (`{% account_timeline user %}`), one
  line in each template, so ticket 45's views and the Code Request action
  partial are untouched. It shows the 50 latest entries and links to the
  Audit log for more. The Code Request pages keep their own "Staff
  activity" list (that request only) above it.
- **10 Help:** in the shared frame's new `help` block (emptied for Staff)
  and at the end of each registration page; `.fth-contact` moved to
  `look.css` so frame pages get it.
- The demo flow "Farmer: Add expense" waited for "Fertiliser" anywhere in
  the dialog, which the new hint now always contains; it now waits for
  "Expense saved".
