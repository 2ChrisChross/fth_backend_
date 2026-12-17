# Buyer portal: UI audit findings

66 findings: 5 high, 34 medium, 27 low. Phone = 390px, desktop = 1366px. Format: `[category · severity]`.
Note: the screenshot run used `/businesses/register/` (404); the real register page is `/users/frontend_access/businesses/`, so Register findings come from code only. The bottom bar mid-page and the desktop sidebar stopping at 860px are full-page-capture artefacts, not app bugs.

## Login
1. [visual · medium] Green login, brown dashboard: login.html:2 loads only farmers/farmer_portal.css, not buyer.css.
2. [clutter · medium] Three equal-weight recovery links between Sign in and Register (login.html:6, :8, :10). Direction: one "Trouble signing in?" entry.
3. [confusing · medium] Staff jargon: "purged documents", "If eligible, staff will review your request" (login.html:9, :11).
4. [missing · medium] No "Forgot password", no show-password toggle (CSS exists, farmer_portal.css:19-21; unused at login.html:5).
5. [confusing · low] Sign-in uses Username, Verify asks for "Phone number" (login.html:7).
6. [confusing · low] All feedback goes to one `#result` line at the bottom (login.html:18).
7. [confusing · low] After registering the page still says "Welcome back"; `?registered=1` notice is a small bottom line (login.js:74).

## Register (from code only)
1. [confusing · low] Lives at the bare portal root; a guessed `/register/` gets a DEBUG 404 listing every route.
2. [clutter · medium] One long page: 9 account fields, two addresses each with a 300px map pin, 4 documents incl. birth certificate (register.html:18-44). Direction: steps.
3. [layout-phone · medium] `.two-columns` stays 2 columns down to 361px (registration_preview.css:104, :108); fields ~160px wide at 390px.
4. [confusing · medium] "BULK BUYER REGISTRATION" / "bulk buyer account" (register.html:15-16); GLOSSARY.md:18 says avoid "Bulk buyer".
5. [confusing · medium] Errors are one line under submit; `flatten()` strips field names (register.js:10, :70).
6. [missing · low] No password rules, no reason for birth certificate/personal address, no review time.
7. [visual · low] Third stylesheet (registration_preview.css).

## Marketplace
1. [bug · high] No confirmation after "Propose order": dashboard.js:148-149 sets hash then showInfo; hashchange handler (dashboard.js:282) hides the banner. Same race wipes the dashboard.js:87 error; Orders load twice.
2. [missing · high] No search, filter (crop, Farm, in stock vs Preorder) or sort.
3. [visual · medium] Inverted hierarchy: crop name 13px grey (`.panel h2`, farmer_portal.css:41; buyer.css:15), farm line 16px, price plain text.
4. [missing · medium] No Farm location, distance or Delivery Fee hint; cards without `image_url` have no placeholder (dashboard.js:59).
5. [confusing · medium] Subtitle says price is agreed; card shows fixed price; editability only visible in dialog (dashboard.html:18).
6. [visual · low] "Order" and "Message farmer" are identical outline buttons (`button()` always "secondary small", dashboard.js:27).
7. [clutter · low] "Preorder" twice on one card (badge + text, dashboard.js:50) and "(next harvest)" in title.
8. [confusing · low] "Message farmer" vs "Message Mover" capitalisation (dashboard.js:68, :193-194).
9. [confusing · medium] Order dialog breakdown includes OSM licence credit inline (dashboard.js:120); prose lines, not a receipt.
10. [visual · low] Desktop cards stretch to row height; text-only cards look sparse.

## Orders
1. [clutter · high] Each card: status pill, 4-5 step chips, ~8 facts, OSM credit, next-step box, up to 5 buttons, History. Phone page 4452px / 598 words; "Pay ₱980.76 with GCash" buried. Direction: compact card (crop, Farm, next step, main action), details expandable.
2. [missing · high] No Farm or Farmer name on the card (orders_v3.js:192-200). Buyer Pickup "Collect the produce at the Farm on 2026-12-19" (orders_v3.js:130) gives no name, address or map.
3. [bug · medium] Danger styling lost: buyer.css:16 `.buyer-dashboard .secondary` beats `.danger` (farmer_portal.css:121); "Withdraw" (can record a Strike) and "Report a problem" look like "Message farmer".
4. [clutter · medium] Status shown twice (pill + highlighted step, orders_v3.js:184, :188); three competing colour systems (orders_v3.css:11-19).
5. [layout-phone · medium] "Completed" chip wraps alone; 5 buttons on an Arrived Order wrap into 3 rows.
6. [confusing · medium] "Pickup Date 2026-12-19" next to "Pay ₱980.76 by 12/18/2026, 8:43:25 PM" (`toLocaleString` with seconds, orders_v3.js:31).
7. [clutter · medium] 4-sentence process paragraph intro (dashboard.html:7).
8. [confusing · medium] "Ended" vs "Completed" unclear (dashboard.js:22); tabs have no counts; no "To pay" view.
9. [missing · medium] Proposed-at time only in collapsed History.
10. [confusing · low] "Order #11 · Tomato" (orders_v3.js:183) but Listing was "Fresh tomatoes".
11. [confusing · low] Buyer Pickup chip "Picked up" vs text "You collected it"; fact label "How" terse.
12. [clutter · low] "Road distance © OpenStreetMap contributors" on every card (orders_v3.js:202).
13. [confusing · low] Jargon: "Earlier reservations… Reservations made before proposals" (dashboard.html:11), "An order proposal has an unknown outcome" (dashboard.html:8).
14. [clutter · low] Report dialog opens with a 3-sentence rules paragraph (dashboard.html:22).
15. [visual · low] "History" toggle 12px muted, small tap target (orders_v3.css:27-28).

## Messages
1. [layout-phone · medium] Inbox and thread stacked (buyer.css:86-93); empty placeholder ~240px; opened thread appears below the list without scrolling (messages.js:181-184). Direction: list and thread as two screens.
2. [missing · medium] Rows have no last-message preview, time or linked Order (messages.js:49-51).
3. [confusing · medium] Mover is "Juan Bautista ✓ · Mover Manager" here, "Bautista Hauling" on Orders; "✓" unexplained.
4. [clutter · low] "See an example conversation" (messages.html:41-51) shows even with real conversations.
5. [confusing · low] "delivery partners" (dashboard.html:12) not a glossary term; "Your private messages" redundant.
6. [visual · low] Manual refresh redundant; list polls every 30s (messages.js:204).

## Notifications
1. [clutter · medium] 3-4 cards per Order; phone page 2953px; no grouping by Order or day.
2. [confusing · medium] Read vs unread nearly identical: unread tint falls back to `#f7faf6` because `--message-surface` is set only inside `.messages-ui` (notifications.css:3, buyer.css:29).
3. [missing · medium] Tapping goes to top of `#orders`, not that Order (dashboard.html:13).
4. [confusing · low] "12/17/2026, 8:43:30 PM" vs "pickup on 2026-12-18"; no relative times.
5. [visual · low] "20.00 kg" vs "20 kg"; "₱16554.20" no thousands separator.
6. [missing · low] No "Unread only" view.

## Profile
1. [missing · high] Business address / delivery location not shown or editable, though the Delivery Fee depends on it.
2. [confusing · medium] "Phone: Not set" but Edit offers only Username and names (dashboard.html:14); phone and Business name not editable, unexplained.
3. [visual · medium] Phone "Sign out" is a full-width filled brown button, heaviest element on the page.
4. [missing · medium] No Strikes, Unpaid block, or past Payments/receipts.
5. [visual · low] h1 touches the card (not in `<header>`, farmer_portal.css:34); no subtitle.
6. [visual · low] `dt` 13px vs `dd` 16px semibold misaligned (farmer_portal.css:53-54).
7. [missing · low] No "Change password".

## Across the portal
1. [visual · medium] Three looks: green login, separate registration stylesheet, brown dashboard; hard-coded greens leak into it (orders_v3.css:17, :25, :30, :45, notification tint).
2. [layout-phone · medium] Only Messages has an icon; "Notifications (28)" wraps; 11px labels; counts as "(n)" text not badges.
3. [layout-phone · medium] Buttons "secondary small" ~32px tall (farmer_portal.css:63); much text 11-13px.
4. [confusing · medium] No shared date/number format.
5. [clutter · medium] Rules explained in paragraphs instead of shown as states.
6. [bug · medium] `hashchange` always hides `#banner` (dashboard.js:282).
7. [visual · low] Desktop: "Farm to Home" wraps; "BUYER PORTAL" squeezed in 240px sidebar.
8. [missing · low] No Home/overview ("2 Orders to pay") like the Farmer portal.
