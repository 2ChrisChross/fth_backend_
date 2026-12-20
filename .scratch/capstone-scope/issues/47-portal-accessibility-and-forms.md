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

**Status:** ready-for-agent

- [ ] 1 Field border contrast
- [ ] 2 Code field
- [ ] 3 Error messages and summary
- [ ] 4 Hints, not placeholders
- [ ] 5 No number inputs
- [ ] 6 Date of birth fields
- [ ] 7 Neutral skip confirmation
- [ ] 8 Staff confirmations
- [ ] 9 Account timeline
- [ ] 10 Help on every page
- [ ] Docs: docs/ARCHITECTURE.md, docs/CHANGELOG.md, dashboard/ADMIN_GUIDE.md (confirmations, timeline)

## Comments
