# 14: Staff Orders and Money pages

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** Marketplace Orders, Order detail, Payouts, Payout numbers and the Rate Card are rebuilt on the Staff look. Policy text collapses into one line per section plus "How this works". The hand-typed Cancel and No-show forms are removed from Marketplace Orders (both actions stay on Order detail, with the Order in view). People show by name linked to their Account, and Order numbers link to the Order everywhere. Approving a Payout number change shows the number to call and asks for confirmation. Destructive actions (Close as Unpaid, Cancel Order, Retry) are grouped under a heading, red where destructive, and confirmed; explanations come before their buttons.

**Blocked by:** 13 (Staff frame and "Needs attention" home)

**Status:** ready-for-agent

- [ ] Marketplace Orders has no free-typed Order number forms (Django test)
- [ ] Every Order number and person on these pages is a link
- [ ] Approve on a Payout number change shows the number to call and confirms
- [ ] Rate Card changes (edit, delete, add band) are confirmed and show an example fee
- [ ] Each page's visible help is at most one line per section; the rest is under "How this works"
- [ ] No developer wording ("v3", "Xendit dashboard", repo paths)
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
