# 16: Sign-in and step-by-step registration

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** All three login pages (Farmer, Buyer, Mover) use their portal's colour and show Sign in, Register and one "Trouble signing in?" link that opens the recovery options (mailed code, another review, replacing documents) in plain words plus "Contact Farm to Home"; a show-password toggle. Registration for all three is one shared step-by-step form: 1 Account, 2 Where you live, 3 Farm or business (map pin), 4 Documents, with a working progress bar, errors next to their fields, password rules shown, each document saying what counts and why, latitude and longitude behind "Enter coordinates instead", and a way back to sign in on a phone. The testing banner and PREVIEW show only with DEBUG on.

**Blocked by:** 05 (Shared look)

**Status:** ready-for-agent

- [ ] Each login page is in its portal's colour with exactly Sign in, Register and "Trouble signing in?"
- [ ] Recovery options are worded without staff jargon (no "purged", no "mailed code")
- [ ] Registration moves through four steps with a progress bar that reflects the current step, on all three portals
- [ ] Server errors appear next to the field they're about
- [ ] Coordinates are hidden unless the user asks to enter them
- [ ] The testing banner and PREVIEW are absent with DEBUG off (Django test)
- [ ] Glossary words (Buyer, not "Bulk buyer"; Verified)
- [ ] Registering a Farmer, a Buyer and a Mover still succeeds end to end
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
