# Mover portal: UI audit findings

75 findings: 8 high, 30 medium, 37 low. Tags: bug, confusing, clutter, layout-phone, visual, missing. Severity H/M/L.
Note: the screenshot run used `…/movers/register/` (404); the real register page is `…/movers/`. Register audited from code only.

Legacy Deliveries tab: lists v1/v2 assignments (Orders a Buyer assigned to this Mover in the old flow; only the mobile apps still create them) and plans v1 Trips started/completed by hand. Shares no data with v3, but duplicates the trip form and its Trips mix into the same Trips list.

## Login
- confusing M: three recovery links in back-office wording ("Enter a mailed verification code", "Request another review or code", "Replace purged documents and reapply"), each opening inline (login.html:6-15).
- missing M: no "Forgot password", no contact note.
- missing L: no show-password toggle (`.toggle-password` exists, farmer_portal.css:21).
- visual L: farmer-green login, blue dashboard (`movers.css` only styles `.movers-dashboard`).
- confusing L: only the 9px "MOVER PORTAL" tag marks it as the Mover login.

## Register (code only)
- confusing M: "from trucking fleets to a single motorbike" (register.html:16) but requires "Truck model" and an "LTFRB franchise for trucking" (web_views.py:10).
- layout-phone M: one giant form: 8 account fields, company, 2 addresses each with a map picker, a vehicle, 7 uploads; no steps.
- confusing L: "Driver's license" here vs "Licence number" on Drivers.
- clutter L: personal and company addresses each need a map pin; no "same as".
- visual L: green `registration_preview.css`.

## Open deliveries
- bug H: blank "From:" / "To:" on every card. `area()` falls back to "Not set" only for null, prints "" for blank (dashboard.js:25; server `open_deliveries.py:62-71`). Likely demo addresses keep everything in the street field.
- clutter M: four-sentence policy intro; "You see the area until you choose one" unclear.
- visual M: "Choose this delivery" is a small outline button (dashboard.js:28).
- clutter M: run-on line "Pickup date: … · 21.96 km by road (© OpenStreetMap contributors) · Delivery Fee ₱180.76"; fee buried.
- visual M: card heading 13px grey h2 (farmer_portal.css:41), smaller than body.
- confusing L: raw ISO dates.
- missing L: no sort/filter; no hint whether the load fits a Vehicle.
- visual L: native `confirm()` (dashboard.js:120).

## My deliveries
- layout-phone H: trip form at top, "Add to trip" checkboxes far below; form fills a screen even when nothing can be added.
- confusing H: "Accepted · waiting for pickup" hides that the Mover must put it on a trip first; "Picked up" only appears once on a trip (dashboard.js:164).
- clutter M: Arrived deliveries mixed with ones needing action; no To do / On the road / Done grouping.
- bug M: "Select at least one paid delivery." (dashboard.js:278); in v3 nothing is paid before arrival.
- bug M: buttons don't disable while working (dashboard.js:28); "Arrived (take photo)" has no progress; double tap can send twice.
- confusing M: Give back Strike result goes to the top error banner, off-screen (dashboard.js:170-175).
- visual M: "Arrived (take photo)" looks like "Message buyer"; ~32px buttons.
- missing M: addresses are plain text; no open-in-Maps, no tap-to-call.
- clutter L: OSM credit and both Message buttons on every card incl. Arrived.
- confusing L: Driver dropdown shows licence number; busy Drivers/Vehicles only surface as a 409.
- visual L: ETA input dd/mm/yyyy vs ISO on cards.
- visual L: dead space from empty `<p data-result>`.

## Deliveries (legacy)
- clutter H: Plan-a-trip form above "No deliveries are assigned to your company yet."
- confusing H: "My deliveries" vs "Deliveries" side by side; "Orders buyers assigned to your Mover. Select reserved orders" (dashboard.html:10) contradicts GLOSSARY.
- confusing M: "Delivery date:" (avoid term) and raw "reserved" status (dashboard.js:93).
- Direction: show only when the Mover has v1/v2 assignments, or fold into My deliveries as "Older orders".

## Trips
- bug M: "Vehicle: #2" not the plate; vehicles list loads only on other views (dashboard.js:43-48, 192-194).
- confusing M: intro "Start a planned trip, then complete it…" is v1; cards say "This trip moves on its own…".
- confusing M: "Drop-off order: #13" reads as an Order number; no addresses, unusable as a run sheet.
- confusing L: "load 2%" unexplained.
- clutter M: same two lines on every card; 5 completed Trips mixed with the 1 in transit.
- confusing L: empty state "Plan one from Deliveries" (dashboard.js:189) points at legacy tab.
- missing L: no Pickup Date, stop count or total kg.

## Vehicles
- bug M: Refrigerated checkbox renders as a 44px box with label far right (`.stack-form input{width:100%;height:44px}`, farmer_portal.css:58).
- clutter L: "NBC 1234" then "Plate NBC 1234" (dashboard.js:218).
- confusing L: no intro; nothing says volume is never checked.
- visual L: add form flush against grid, half-width on desktop.
- missing L: no edit, only Remove. "Truck model" is an avoid term and required here though code calls it optional (dashboard.js:3).
- visual L: "1000.00 kg".

## Drivers
- missing M: phone not a `tel:` link.
- missing L: no expired/soon-to-expire licence flag.
- visual L: flush, half-width add form.
- confusing L: "Add Driver" vs "Add vehicle".
- visual L: Remove not styled as destructive.

## Messages
- missing M: list shows only name, ✓, role: no preview, time, unread count or Order.
- clutter L: "See an example conversation" (shared/templates/shared/messages.html:41).
- confusing L: empty state "Start one from a listing or order" (messages.js:67) wrong for Movers.
- visual L: icon-only refresh button while navigation has no icons.

## Notifications
- bug M: "Order #2 completed" routes to My deliveries (dashboard.html:27), which never lists completed Orders (open_deliveries.py:31-35). Dead end.
- confusing M: clickable cards with no cue; read/unread look the same.
- visual L: "12/17/2026, 5:15:50 PM" third date format.
- clutter L: no preview; body repeats title.

## Profile
- confusing H: "On the way ₱554.20" is the "#2 Failed" Payout (payments/my_payouts.py:24-31), no explanation or action.
- confusing M: placeholder "0917 123 4567" looks like a saved value next to "Current number: +639170000202"; form always open though changes need a Staff check.
- missing M: Edit covers only username and names; phone ("Not set"), company phone, email not editable; nothing says where.
- confusing L: Payout rows not links; US date format.
- visual L: phone Sign out full-width primary button; blank gap below Save.
- clutter L: no intro; long card texts.

## Across the portal
- layout-phone H: 9-item text bottom bar (farmer_portal.css:136-137); labels wrap, "Notificat (4)" clipped; setup tabs get same space as daily ones.
- confusing H: four overlapping words (Open deliveries, My deliveries, Deliveries, Trips) with legacy tab in the middle; no "today" view.
- missing M: no icons, Messages unread dot not visible, no phone top bar.
- visual M: headings smaller than body; cards ~300px tall for five facts.
- visual M: every action the same small outline button (~32px); native `confirm()` carries Strike and removal warnings.
- confusing M: one top `#banner` for errors and results (dashboard.js:30), off-screen on long lists.
- visual L: three date formats; trailing ".00" on weights.
- visual L: green login vs blue dashboard; content capped at 960px with 460px forms on desktop.
- clutter L: OSM credit on every delivery and trip card.
- confusing L: glossary drift ("Delivery date", "reserved", "assigned", "Truck", lower-case "vehicle"/"trip").
