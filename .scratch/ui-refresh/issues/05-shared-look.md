# 05: Shared look

**Spec:** [../spec.md](../spec.md) · decisions in [../decisions.md](../decisions.md)

**What to build:** All portals can now share one design system: design settings for colour, type and spacing, with each portal supplying its own accent (Farmer green, Buyer orange-brown, Mover blue, Staff navy) and shared status colours (red destructive, amber waiting, green done); Lucide icons stored in the repo; one page frame (sidebar on a computer; top bar and at most five bottom tabs with "More" on a phone); buttons, badges, cards, the empty state and the "How this works" disclosure; a confirm dialog that replaces `window.confirm()`; and one format helper for dates, times, money and weights. The Buyer portal's frame moves onto it first, so Buyer menu icons are fixed. Old stylesheets stay in place (removed in ticket 17) so the Farmer and Mover portals keep working.

**Blocked by:** 01 (Demo and browser check in the repo)

**Status:** ready-for-agent

- [ ] The Buyer portal uses the shared frame, with an icon on every menu item and its accent colour; other portals look unchanged
- [ ] A portal's accent never overrides red on destructive actions
- [ ] The format helper gives "Today", "Tomorrow", "Thu, Dec 19" within a week, "Dec 19, 2026" otherwise, "2:30 PM", "₱16,000.00" and "20 kg" (".00" only for fractions), with Node tests
- [ ] The confirm dialog names the Order and the consequence, is keyboard and screen-reader usable, and returns the user's choice; the Buyer's Withdraw uses it
- [ ] Icons are local SVG files; nothing is loaded from other sites
- [ ] No React, Tailwind or build step is added
- [ ] Meets the spec's quality bar: typed text ≥16px, tap targets ≥44px, WCAG AA contrast, destructive actions red and confirmed in a proper dialog (never `window.confirm()`)
- [ ] Before/after screenshots of every touched page at 390px and 1366px, and the 21-flow browser check passes
- [ ] Django suite, Node tests and lint green; docs/ARCHITECTURE.md and docs/CHANGELOG.md updated
