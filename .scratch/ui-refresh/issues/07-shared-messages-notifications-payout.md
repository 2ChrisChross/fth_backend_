# 07: Shared Messages, Notifications and Payout number

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** The pieces every portal shares are rebuilt on the shared look. Messages: on a phone the conversation list and a conversation are two screens with a back button; each conversation shows a preview, a time and the Order it's about; the example conversation shows only with DEBUG on. Notifications: tapping one opens the exact Order it's about; unread stands out; notifications are easy to scan, grouped by Order or day. Payout number: shows the current number formatted, with the change form opened only on request and a one-line explanation.

**Blocked by:** 05 (Shared look)

**Status:** ready-for-agent

- [ ] Opening a conversation on a phone shows it full screen with a back button
- [ ] Conversation rows show a preview, a time and the linked Order where there is one
- [ ] "See an example conversation" is absent with DEBUG off
- [ ] Tapping an Order notification opens that Order (in portals already on look D, the Order is selected)
- [ ] Unread and read notifications are visibly different
- [ ] The Payout number panel shows the current number and opens the change form only on request
- [ ] Each portal's Messages, Notifications and Payout number still work (21-flow check)
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
