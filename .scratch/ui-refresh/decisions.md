# UI refresh: decisions from the grilling session (2026-12-17)

Input for `/prototype`, `/to-spec` and `/to-tickets`. Audit findings per portal are in `audit/` (337 findings: 49 high, 162 medium, 126 low; screenshots were taken at 390px and 1366px from the demo).

## Scope
- The four web portals in this repo: Buyer, Farmer, Mover, Staff. The mobile app is handled by other people.
- Screens only. Anything the server cannot do today becomes a separate backend ticket. Known so far: Buyer editing their address and phone; password reset.
- For Staff, the Django view code that feeds a template counts as screen work (for example a "Needs attention" home that reads existing queues).
- English only.

## Look
- One shared design system across all portals: layout, type, spacing, icons, buttons, cards, menus, leaf logo and "Farm to Home" wordmark.
- Each portal keeps its own accent colour: Farmer green, Buyer orange-brown, Mover blue, Staff navy. The accent colours main buttons, the active tab and the portal label. Login pages use their portal's colour.
- Status colours are shared by every portal: red means destructive or brings a Strike, amber means waiting on someone, green means done. A portal accent must never override red.
- Icons: Lucide (open-source licence), stored in the repo as SVG; nothing loaded from other sites.
- Plain Django templates, hand-written JS and modern CSS. No React, Tailwind or build step.
- Phone first for Buyer, Farmer and Mover. Computer first for Staff, but usable on a phone (tables become stacked cards).

## Content
- Text: at most one short line under each page title. Rules go into a closed "How this works" section and next to the buttons they apply to.
- Home: every portal opens on a "what needs you" page.
  - Buyer: Orders to pay, Orders waiting on you.
  - Farmer: proposals to accept, Orders to hand over.
  - Mover: today's pickups and deliveries.
  - Staff: problems, flagged Payments, failed Payouts, waiting Code Requests, waiting Payout number changes.
- Words: glossary terms throughout. "Bulk Buyer" disappears.
- Farmer: Crop cards show their stock and a "For sale" part with their Listings, where the Farmer sets price, stock and Listed/Hidden. The server already supports `PATCH /api/farmers/listings/<id>/`.
- Test-only material shows only when DEBUG is on: the "Testing page" banner, "PREVIEW", "See an example conversation".
- Mover:
  - The legacy v1/v2 "Deliveries" tab shows only when the Mover has such deliveries.
  - The daily tabs are Open, Mine, Trips and Messages.
  - Vehicles, Drivers and Profile go under "More" on phones.
- Registration: one shared step-by-step form for Farmer, Buyer and Mover (Account, Where you live, Farm or business with map pin, Documents), with a working progress bar. Latitude and longitude sit behind "Enter coordinates instead".
- Login: "Sign in", "Register" and one "Trouble signing in?" link that opens the recovery options in plain words, plus "Contact Farm to Home".
- Formats, all from one shared helper:
  - dates "Dec 19, 2026", with "Today", "Tomorrow" or "Thu, Dec 19" within a week;
  - times "2:30 PM", no seconds;
  - money "₱16,000.00";
  - weights "20 kg", with ".00" only for fractions.

## Quality bar for every ticket
- Typed text at least 16px.
- Tap targets at least 44px.
- Contrast WCAG AA.
- Destructive actions are red and confirmed in a proper dialog, never `window.confirm()`.
- Before and after screenshots of every touched page at 390px and 1366px.
- The 21-flow browser check and all Django and JS tests pass.

## Order of work
1. **Bugs first.** Starts now; blocked by nothing and blocks nothing. All verified against the code:
   - Farmer:
     - Cannot set stock, price or Listed on the web; "Add crop" saves 0 kg, ₱0 and Hidden.
     - "The Buyer has 24 hours to pay" after accepting is wrong (orders_web.js:60, 79).
   - Buyer:
     - The Propose confirmation is hidden by the hashchange handler (dashboard.js:148, 282).
     - Withdraw loses its danger style (buyer.css:16).
   - Mover:
     - From and To are blank on Open deliveries (dashboard.js:25).
     - Trips show "Vehicle: #2" instead of the plate.
     - "Select at least one paid delivery." is wrong in v3.
     - The Refrigerated checkbox is 44px wide.
     - The "Order completed" notification leads to a dead end.
   - Staff:
     - Reports Vehicle counts are wrong (`__in=[0, None]`, views.py:381, 393).
     - Flash messages show twice on 5 pages.
   - Farmer registration headline reads "farmto".
2. **Prototype:** 3 radically different looks of the Buyer Orders page (whose order card all three portals share), switched with `?variant=`. The owner picks one or mixes parts.
3. **Shared foundation**, built from the pick. It covers the stylesheet, icons, page frame (sidebar, bottom bar, top bar), the order card, Messages, Notifications, the Payout number panel, dialogs and the format helper. Portal tickets never change these shared pieces.
4. **In parallel, one builder each:** a Buyer portal ticket, a Farmer portal ticket, a Mover portal ticket, a Staff ticket, and a Registration ticket.

## Prototype verdict (2026-12-17): look D
Question settled: what the Orders page and the Order card look like, phone first. The owner compared four looks on the Buyer Orders page with real demo Orders:
- A, To-do list;
- B, Tracker cards;
- C, List + detail;
- D, a mix of C and B.

The owner chose **D**. It becomes the Orders page for the Buyer, Farmer and Mover portals and is rebuilt properly in the shared foundation.

- **Layout (from C):**
  - On a computer, a searchable list on the left, sorted with what needs you first. The chosen Order shows in full on the right.
  - On a phone, the list fills the screen and an Order opens full screen with "← All orders".
- **Stage filter:** a drop-down arrow at the right end of the search box, not a row of chips (chips were tried and judged too cluttered).
  - The menu lists All, Needs you, Proposed, Accepted, Picked up, Arrived, Completed and Ended, each with a count and a tick on the current one. Stages with no Orders are hidden.
  - While filtered, the arrow takes the accent colour and the placeholder reads "Search accepted orders". Choosing All clears it.
  - It filters by the **Order's** status. Crop Stage, the growth stage, is a different glossary term.
- **Tracker (from B):** on every list row, small icons for Ordered → Accepted → On the way → Arrived → Paid: green when done, ringed for now. A Buyer Pickup shows Collected and has no Arrived step.
- **Detail pane, in order:**
  1. A coloured headline card ("READY TO PAY", "COMING TOMORROW"), crop, kg, Order # and Farm.
  2. The full tracker with labels and days.
  3. One sentence on what happens next.
  4. The buttons: the main one filled in the accent colour, destructive ones red-outlined.
  5. Details and Timeline side by side on a computer, stacked on a phone.
- **Row content:** crop · kg, # and Farm on the left; a headline badge and the total on the right; the tracker below.
- **Prototype code:** branch `prototype/buyer-orders-look` (look D is at `c275fc2`). It is not to be merged; read it as the primary source for the shared foundation. Files: `businesses/static/businesses/prototype_orders_variants.{js,css}`.
- **Server ticket needed:** the Farm's name in each Order's data. The prototype borrowed it from the Marketplace Listings.
- **Shared wording to rewrite:** `ordersV3.nextStep` still prints dates like "12/18/2026, 8:43:28 PM".

## Branches
- Integration branch `ui-refresh`, created from marketplace-v3 at cdf021e (Fake GCash plus the Propose and vehicle-name fixes).
