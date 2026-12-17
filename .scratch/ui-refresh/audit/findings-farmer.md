# Farmer portal: UI audit findings

85 findings: 14 high, 42 medium, 29 low. Format **[category / severity]**. Paths relative to repo root.

## 1. Login
- [missing / high] No "Forgot password?" or recovery (farmers/templates/farmers/login.html:19-29).
- [layout-phone / high] Inputs inherit 12px label size: `.auth-card label {font-size:12px}` + `input {font: inherit}` (farmer_portal.css:17-18); iOS zooms on focus.
- [missing / medium] Verification Code form only appears after a 403 mentioning "verification" (login_web.js:28-33); no "I have a code" entry.
- [confusing / low] "Your account is approved once staff mail you an 8-character verification code" (login.html:33): glossary term is Verified; "staff" lowercase.
- [visual / low] Empty `.form-result` min-height leaves a gap above "New to Farm to Home? Register as a farmer" (farmer_portal.css:25).

## 2. Registration
- [bug / high] Phone headline "From your farmto more homes.": `.intro h1 br {display:none}` (registration_preview.css:96) removes the `<br>` (registration_preview.html:42) with no space.
- [clutter / high] Developer note "Testing page. … Submitting creates a real account…" and "PREVIEW" tag visible (html:25-27, 63).
- [layout-phone / high] One 4,759px phone page: two map pickers, two Province/Municipality/Barangay sets, two raw Latitude/Longitude sets; no steps.
- [layout-phone / high] Two-column grid down to 360px (css:104): Username/Phone and First/Middle squeezed; Farm size box ~25px beside "Hectares".
- [layout-phone / high] Field text 11px (labels 11px, inputs `font: inherit`, css:51, 53).
- [confusing / medium] Progress bar never moves: 3 segments, first filled, aria-hidden (html:65); form has 4 sections; desktop sidebar's 3 steps don't match; sidebar hidden on phone (css:98).
- [missing / medium] No way back to sign in on phone: `.header-note {display:none}` (css:103).
- [clutter / medium] Each map block repeats long instructions, "Local map loaded.", "No pin confirmed." and attribution (region3_picker.html:2-15); twice.
- [confusing / medium] "Confirm pin" is a separate required step in an outline button, status in 11px grey; learned only on submit (registration_web.js:178).
- [missing / medium] Password rules never shown (minlength 8, html:75); phone format only hinted by "+63" placeholder.
- [confusing / medium] Document tiles "Owner address", "Farm ownership", "Utility bill" give no examples; "Profile photo" JPG/PNG only vs others PDF too (html:121-125); tile text 10px.
- [bug / low] Hint "Allowed: 0.1 to 1,000 hectares." vs `min="0.01" max="9999999999.99"` (html:106-107).
- [clutter / low] Read-only "Region III" / "Philippines" drawn as inputs, twice each (html:93, 97, 109, 113).
- [confusing / low] House number required for residence, optional for farm (html:94 vs 110).
- [confusing / low] "Staff review and mailed code" (html:49): "mailed code" is an Avoid term.
- [clutter / low] Placeholders repeat labels.

## 3. Home
- [missing / high] Home doesn't show Orders needing the Farmer; only "2 need you. See Orders." plain text, not a link (orders_web.js:144).
- [clutter / medium] Same figure twice: "Earnings ₱20,000.00 Paid out to your GCash so far." and "₱20,000.00 Paid out" (dashboard.html:44, orders_web.js:149).
- [clutter / medium] Payouts panel opens with a 50-word explanation (dashboard.html:49).
- [confusing / medium] "Active sales 11" not a glossary term; counts Orders.
- [confusing / medium] "My crops" row "Carabao mangoes (next harvest) · 0 kg available · Listed" gives no Preorder sign; rows not tappable, no link to Farms (dashboard_web.js:479-492).
- [visual / medium] Payout date "12/17/2026" (orders_web.js:161) vs Orders "2026-12-19"; "Paid out" on every row; 5 columns cramped at 390px.
- [confusing / low] Button "Payout number" silently goes to Profile.
- [confusing / low] ✓ next to name explained only by `title` tooltip (dashboard.html:40).

## 4. Farms
- [missing / high] No control for a Listing's stock, price per kg, or Listed/Hidden. "Add crop" posts `available_stock_kg:"0", price_per_kg:"0", is_active:false` (dashboard_web.js:771-773) while the dialog says "You can add stock, price and a calendar afterwards." (dashboard.html:215); no such buttons (dashboard_web.js:336-358).
- [layout-phone / high] `.farm-stack {max-height: calc(100vh - 200px); overflow-y: auto}` (farmer_portal.css:85): scroll box inside the page, behind the bottom bar.
- [clutter / high] Each crop card has 5-6 equal buttons ("Add calendar", "Operating expenses", "Add crop photo", "Growth photos", "I'll deliver myself", "Remove crop photo") plus a markup form; 3 rows on phone.
- [confusing / high] Price box: "Add an operating expense to see a suggested price." / "Markup per kg (₱) 0.00 [Save markup]" / "Saved to your account; the listing price is unchanged." shown before any save (dashboard_web.js:228); suggestion can't be applied; "markup" unexplained.
- [bug / medium] "0 ha" in large stat font: `formatArea` rounds to 2 decimals (dashboard_web.js:47-51); missing data or tiny farm.
- [confusing / medium] "Delivered orders: a Mover carries them." next to a separate "I'll deliver myself" button, native `confirm()` (dashboard_web.js:334, 346-355); state and control look unrelated.
- [confusing / medium] Crop vs Listing mixed: "Add crop" creates a Listing (`POST /api/farmers/listings/`); card title is Listing title "Fresh tomatoes" with "Tomato" under, heading "Crops".
- [missing / medium] Farm (name, size, address) and crop/Listing (title, batch) can't be edited or deleted.
- [layout-phone / medium] Farm header wraps "Dela Cruz / Farm" beside stacked buttons; 24px "0 ha" dominates.
- [clutter / medium] "Add a farm" dialog reuses the full map picker with Lat/Lng; long "Confirm pin" error.
- [clutter / low] Calendar tiles "LAND PREPARATION Not set / PLANTING Not set" uppercase 11px vs "No crop calendar yet.".
- [confusing / low] Calendar dialog "Delivery date Optional" (dashboard.html:266) is an Avoid term; "Crop stage What you report; dates never change it" (:267) cryptic.
- [visual / low] Grey "No photo" boxes with 10px text.
- [clutter / low] Subtitle "Sizes are shown in hectares." (dashboard_web.js:369-371).

## 5. Orders
- [bug / high] After accepting: "Stock is held for the Buyer, who then has 24 hours to pay." and "Order #N accepted. The Buyer has 24 hours to pay." (orders_web.js:60, 79). Payment is requested only at Arrived / Picked Up.
- [clutter / medium] 50-word intro paragraph (dashboard.html:70).
- [missing / medium] Card doesn't name the Buyer/Business or destination; only "Buyer's record 2 Completed Orders · No Strikes" (orders_v3.js:183-200).
- [confusing / medium] "A Mover delivers" Order shows "Total ₱980.76" incl. the ₱180.76 Delivery Fee that goes to the Mover; Farmer's own Payout not shown.
- [visual / medium] Status twice (pill + step chips); Proposed and Accepted pills same yellow (orders_v3.css:115); chips wrap on phone.
- [confusing / medium] Title uses crop type ("Order #9 · Tomato") not Listing title.
- [missing / medium] Filter chips have no counts; Orders nav has no badge.
- [confusing / medium] Banners stay forever, no close (orders_web.js:38, dashboard.html:34); `showInfo` doesn't scroll to it.
- [visual / medium] Decline dialog's "Decline" button is green primary (dashboard.html:301).
- [confusing / low] Three date formats (ISO here, "Dec 31, 2026" on Farms, "12/17/2026" on Home).
- [confusing / low] "Buyer collected it" and "Picked up: I'm setting off" use native `confirm()` (orders_web.js:112, 116).
- [clutter / low] OSM credit on every delivery card (orders_v3.js:202); for Buyer Pickup Produce and Total both "₱800.00".
- [layout-phone / low] Filter chips wrap leaving "All" alone.
- [visual / low] "Message buyer" vs "Message Mover" (orders_web.js:126-127).

## 6. Messages
- [layout-phone / medium] ≤700px inbox and thread stack (buyer.css:88-94); thread opens below a 200px list, no back control; empty placeholder 240px.
- [clutter / medium] "See an example conversation" on a live page (shared/templates/shared/messages.html:57-68).
- [confusing / medium] "Start a conversation from an order" accordion lists every Order with buttons (dashboard_web.js:76-92); grows forever.
- [missing / medium] Rows show only name and role ("Ben Santos ✓ / Bulk Buyer"); no preview, time, Order.
- [confusing / low] "Bulk Buyer" (dashboard/account_views.py:40) is an Avoid term; "your buyers and delivery partners" (dashboard.html:81).
- [confusing / low] Manual refresh only; no hint about auto-refresh.
- [clutter / low] Raw file input "Attach images…"; Block and Report equal weight in header.

## 7. Notifications
- [clutter / medium] 23 identical cards, no grouping, icons, or "needs action" filter; ~2,500px on phone.
- [confusing / medium] Tapping only switches tab (notifications.js:37-38); old "Accept or decline it." items still look actionable.
- [visual / medium] "₱16000.00" (no comma) vs "₱16,000.00"; "20.00 kg" vs "20 kg"; timestamps with seconds (notifications.js:31).
- [confusing / low] Unread marked only by a 4px left border.
- [confusing / low] "Alerts (23)" in phone bar vs "Notifications (23)" in sidebar (dashboard.html:311 vs :27).
- [confusing / low] "Bautista Hauling will carry Order #13" in the same second as "New order proposal… #13" (demo-data artefact likely).

## 8. Profile
- [bug / medium] "Phone -" though phone is required at registration (dashboard_web.js:501); Phone number card doesn't show current number (dashboard.html:114).
- [visual / medium] Phone "Sign out" full-width green primary (dashboard.html:143).
- [clutter / medium] Payout number form always open; current number unformatted under a 35-word explanation (payout_number.html:8-13).
- [missing / low] "Preferred area unit Hectares" can't be changed (dashboard.html:102-108); "Hectares" vs "ha".
- [clutter / low] Password panel only shows "••••••••" + Edit.
- [visual / low] Desktop Payout panel empty space from `<p data-result>`.

## Across the portal
- [layout-phone / high] All form text 11-12px (`font: inherit`; farmer_portal.css:17-18, 56-58; registration_preview.css:51-53); iOS auto-zoom.
- [visual / medium] Small type throughout (`.muted` 13px, hints 11px, chips 11px, bottom-bar 11px); panel headings 13px grey (farmer_portal.css:41).
- [confusing / medium] Three date formats.
- [clutter / medium] Long explanatory paragraphs atop Home, Orders, Profile; capitalised glossary words mid-sentence read as jargon.
- [confusing / medium] Native `window.confirm()` for key steps; results in a single never-closing top banner.
- [missing / medium] No "what needs me now": no Orders badge, no Home to-do, notifications don't link to the Order.
- [clutter / medium] Developer/test material visible: "Testing page", "PREVIEW", example conversation, map status/attribution, "Local map tiles are missing… See README for setup." (region3_picker.js:227).
- [visual / low] Two greens both act as primary; destructive actions reuse them.
- [layout-phone / low] Six 11px bottom-bar items; browser title always "Dashboard | Farm to Home" (dashboard.html:7).
