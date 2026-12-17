# 13: Staff frame and "Needs attention" home

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** Staff get the shared look on a computer-first layout: base styles for tables, forms and badges so no Staff page is unstyled; a menu grouped by job (Accounts, Orders, Money) with badges on queues; a styled sign-in that names Farm to Home Staff; and on a phone, a collapsed menu and tables shown as stacked cards. A new "Needs attention" home lists open problems, flagged Payments, failed Payouts, waiting Code Requests and waiting Payout number changes, each with a count and a link.

**Blocked by:** 05 (Shared look)

**Status:** ready-for-agent

- [ ] Staff sign in on a styled page and land on "Needs attention"
- [ ] Each queue on the home shows its count and links to where it's handled; counts match the queues (Django tests)
- [ ] The menu is grouped Accounts / Orders / Money with badges; it collapses on a phone
- [ ] Every Staff table is readable at 390px (cards) with nothing off-screen
- [ ] No Staff page shows raw browser-default tables or inputs
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
