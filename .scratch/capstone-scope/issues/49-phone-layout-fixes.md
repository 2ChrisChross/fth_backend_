# 49: The portals and the Staff dashboard on a phone

**Source:** Owner, 2026-12-21: "Could you check the web dashboard but on a mobile viewport? Features such as being able to scroll through the menu items when pressing the three dots in the bottom right in my phone doesn't work."

**What to build:** Fix the More menu on a phone, test-first. Then check every page of the Farmer, Buyer and Mover portals and the Staff dashboard at phone sizes (360×640, 390×844 and 740×360 sideways, with touch) and fix what is broken. Things to look for: content cut off or hidden behind the top bar or the tab bar, pages that scroll sideways, menus, dialogs and sheets taller than the screen that can't scroll, touch targets under 24×24 px (WCAG 2.5.8), and text that overlaps. Keep the look (`look.css` tokens) and fix in shared CSS where possible.

**Blocked by:** none

**Status:** resolved (branch mobile-viewport-fixes)

- [x] More menu: reaches its first and last items by touch scrolling (root cause below)
- [x] Audit of every page and dialog at 360×640, 390×844 and 740×360; screenshots looked at
- [x] Fixes for what was broken, each with a test (browser flow or CSS/JS test) where practical
- [x] Docs: docs/ARCHITECTURE.md (the frame's phone layout, the flows), docs/CHANGELOG.md. dashboard/ADMIN_GUIDE.md: no change, since Staff use the pages the same way.

## Comments

### 2026-12-21, agent

Built test-first on `mobile-viewport-fixes` (from 198ea2e, the tip of `fth-web-v3`).

**Root cause of the More menu bug.** `.fth-more` in `shared/static/shared/look.css` is `position: fixed`, anchored 8 px above the tab bar. It had no `max-height` and no `overflow`. The Staff dashboard's More holds 18 items (about 1,140 px), so at 360×640 the panel's top sat at −576 px. A fixed box does not scroll with the page, and a touch on it scrolled the page behind instead, so the first items could not be reached. The Farmer and Buyer (2 items) and Mover (6 items) panels fit, but the Mover's had only 14 px to spare sideways. **Fix:** `max-height: calc(100dvh - var(--fth-tabbar) - 16px - safe areas)` with a `100vh` fallback, `overflow-y: auto` and `overscroll-behavior: contain`. Checked with real touch events (CDP `Input.dispatchTouchEvent`; headless Chromium ignores a synthesized touch scroll gesture) on every portal at all three sizes. Both ends are reached, the page behind does not move, and focus stays in view inside the panel.

**Found and fixed:**

| Page | Size | Problem | Fix | Test |
|---|---|---|---|---|
| More menu, Staff (every portal checked) | all three | Panel taller than the screen, can't scroll | max-height + overflow (above) | flow "Phone: More menu scrolls to its first and last items"; `shared/test_look.js` |
| Every framed page (e.g. Staff Farmers, Farmer Farms) | 360×640 | An item reached with Tab was hidden under the sticky top bar or the fixed tab bar (WCAG 2.4.11) | `html:has(> body > .fth-frame)` scroll padding below 900 px: 72 px top, 80 px + safe area bottom | flow "Phone: Tab never hides the focused item behind the bars" |
| Farmer, Crop calendar dialog | 360×640 | Start and End date fields side by side overlapped and stuck 45 px out of the dialog (a date field won't shrink below about 150 px) | `.farms-dates` stacks below 520 px | flow "Phone: the Crop calendar's fields fit the screen" |
| Buyer, bottom tabs | 360×640 (and 320) | "Marketplace" broken mid-word ("Marketplac / e"): a 68 px word in 66 px | Tabs give the label their full width (`padding: 4px 0`); `hyphens: auto` for narrower screens | flow "Phone: tab labels are never cut mid-word" |
| Staff, Code Request just after Issue code | 360×640 | The Download letter button beside the "Mail this Verification Code" words squeezed them to one word a line, with the code sticking out | `.staff-code` is a grid: icon, then words with the button under them | `dashboard/test_staff.js` |
| Staff lists (Farmers, Buyers, Movers), Columns menu | 740×360 | The menu ran under the tab bar and against the right edge | `columns.js` keeps it 8 px inside, between the top bar and the tab bar, and caps its height | flow "Phone sideways: the Columns menu stays between the bars" |
| Every dialog | phones | `max-height: 100vh - 32px` can be taller than a phone's visible screen when the address bar shows | adds `100dvh - 32px` after the fallback | `shared/test_look.js` |
| Orders lists, Farmer Home | 360×640 | Wrapped badges ("Santos Fresh Market collects Wed, Dec 23") were drawn as stadiums, with the words pressed into the curves | badge radius 14 px (a one-line badge is still a pill) | screenshots |
| Registration, map pin | 740×360 | A 280 px map filled 78% of a phone held sideways, leaving little page to touch and scroll past it | `height: min(280px, 60vh)` | none (the map can't be drawn locally, see below) |
| Fake GCash Payouts (development only) | 360×640, 390×844 | The Waiting table (588 px) stuck out of the page, so the phone zoomed the whole page out to 588 px and every word got small | Each table scrolls sideways in its own box (`.table-wrap`) | none (a development-only page); before/after screenshots |

Also checked, with no problem found: no horizontal page overflow (`scrollWidth > innerWidth`) on any of the 207 page × size combinations (sign-in, recovery open, the four registration steps with "Can't use the map?" open, every portal tab, Order details, all Staff pages and detail pages). That measure missed the Fake GCash page above: a phone widens the page to fit what sticks out, so `scrollWidth` and `innerWidth` were both 588; it was found by an element sticking out of its box. Nothing else sticks out of its box on any page or in any dialog except the Crop calendar. The map pin banner and its form fit, for the Farmer and Buyer and, after giving the demo Mover a company address with no pin, for the Mover too, at all three sizes. The Ratings Due dialog with an Order to rate (a Completed Order moved 4 days back in the demo) fits every size for the Farmer, Buyer and Mover: 16 px from the screen's edges, scrolls inside to Save Ratings, Skip all and Later, and its star choices are 44 px tall labels. Staff tables become cards below 720 px and fit at 740 px. Filters open without overflow. The Staff confirm dialog fits. Show code and Download letter (a PDF downloads) work at 360×640. The Farmer's crop More menu fits.

**Not fixed (findings left as they are):**
- **Staff column-resize handle** (`.column-resize`, 10×40 px) is shown from 720 px, so on a phone held sideways too. It is under 24 px wide and drag-only (WCAG 2.5.8, 2.5.7). It was already flagged in the UI/UX research and needs a non-drag width choice in the Columns menu.
- **Staff Marketplace Orders "#1" links** are 17×47 px. They are under 24 px wide but meet the 2.5.8 spacing exception (a lone link in its cell).
- **Registration document inputs** measure 1×1 px. They are visually hidden on purpose, and their label is the target.
- **Tab labels at 320 px:** "Marketplace" hyphenates only where the browser has an English dictionary (Chrome on Android does). Elsewhere it still breaks anywhere. Fixed from 360 px.
- **Tab bar height:** two-line labels (Staff "Needs attention", "Code Requests") make the bar 68 px, against the 64 px `--fth-tabbar` token. Nothing is hidden because `main` has 32 px to spare, but the More panel's gap above the bar is 4 px, not 8 px.
- **Sideways (740×360):** the top bar and tab bar leave 238 px for the page. That is a design choice, so it was not changed.
- **Not testable here:** the virtual keyboard covering fields (Playwright has no virtual keyboard). The map with tiles: `local_map_data/` is empty in this checkout and in the main one, so only the "Can't use the map?" path was seen; the map's box was measured by marking it loaded (216 px tall sideways, was 280). Real phones: everything here ran in headless Chromium with touch and a phone's viewport, not on an iPhone or Android phone; iOS Safari's address bar is what `100dvh` is for.

Browser flows: 26, all pass. The five new phone checks each failed on the old code before their fix. The `shared/test_look.js` More-panel and dialog tests fail on the `look.css` of 198ea2e and pass now.
