# UI refresh: understandable, modern, phone-first portals

Status: ready-for-agent

This spec turns the grilling session of 2026-12-17 into a plan. Sources:
- the full decision record in [decisions.md](decisions.md);
- the page-by-page audit, 337 findings across the four portals, in [audit/](audit/);
- the chosen Orders design, look D, on branch `prototype/buyer-orders-look` (read it, never merge it);
- the domain words in [GLOSSARY.md](../../GLOSSARY.md), and the payment rules in ADR 0005 (Buyers pay on receipt).

## Problem Statement

People who use Farm to Home through its websites find them hard to understand and dated:

- **Buyer:**
  - Order cards are so tall that the Orders page is about 4,500 px on a phone. The Pay button is buried mid-card.
  - Cards never name the Farm.
  - After proposing an Order, the confirmation disappears at once, so it looks as if nothing happened.
  - Withdraw, which can record a Strike, looks like any other button.
- **Farmer:**
  - Cannot put a new Crop on sale from the website: there is nowhere to set stock, price or Listed.
  - After accepting an Order, is told the Buyer has 24 hours to pay. That is wrong; the Buyer pays on receipt.
  - Form text is 11–12 px, so iPhones zoom on every field.
  - Registration is one 4,759 px page that still shows a developer "Testing page" banner.
- **Mover:**
  - The phone menu has nine items and clips its labels.
  - Open deliveries show blank From and To.
  - Three tabs with overlapping names include a legacy one with its own trip form.
- **Staff:**
  - Pages carry about 1,400 words of policy text.
  - Half the pages are unstyled browser defaults.
  - Every table is wider than a phone.
  - Two forms make Staff type an Order number by hand.
  - Reports counts Vehicles wrongly, and five pages show every message twice.
- **Across all portals:**
  - Missing or inconsistent icons.
  - Three date formats.
  - Amounts without thousands separators.
  - Long explanatory paragraphs.
  - No page that says what needs you now.
  - Words that drift from the glossary ("Bulk Buyer", "crop" for Listing, "Delivery date").

## Solution

One shared, modern design system gives the four portals the same layout, type, spacing, icons, buttons, cards, menus and dialogs.

- **Colour:** each portal keeps its own accent colour: Farmer green, Buyer orange-brown, Mover blue, Staff navy. Status colours mean the same everywhere: red is destructive or brings a Strike, amber is waiting on someone, green is done.
- **Phone first:** the Buyer, Farmer and Mover portals are designed for a phone first. Staff is designed for a computer first but works on a phone.
- **Home:** every portal opens on a "what needs you" home.
- **Orders:** the Orders page in all three trading portals uses look D:
  - a searchable list with a stage filter behind a drop-down arrow in the search box;
  - a small progress tracker on every row;
  - the chosen Order in full beside the list on a computer, or full screen on a phone.
- **Text:** long explanations shrink to one line per page, with a closed "How this works" section and short rules placed beside the buttons they govern.
- **Glossary:** words follow the glossary.
- **Farmer:** finally gets controls to sell, with Crops showing their stock and a "For sale" part for their Listings.
- **Registration:** a step-by-step form.
- **Login:** a single "Trouble signing in?" link.
- **Bugs:** the bugs found in the audit are fixed first, ahead of the redesign.

The look is built with plain Django templates, hand-written JavaScript and modern CSS, with no build step. The work changes screens only. Where a screen needs something the server cannot do today, that becomes its own small server ticket.

## User Stories

**Everyone**

1. As any user, I want every portal to share one look and feel, so that Farm to Home feels like one trustworthy product.
2. As any user, I want my portal to keep its own colour, so that I can tell at a glance which portal I am in.
3. As any user, I want every menu item and main button to have a clear icon, so that I can find things without reading every label.
4. As any user on a phone, I want typed text of at least 16 px, so that my phone doesn't zoom in on every field and I can read what I type.
5. As any user on a phone, I want buttons and links at least 44 px tall, so that I can tap them with a thumb in the field or on the road.
6. As any user, I want red to always mean "destructive or brings a Strike", so that I never take such an action by mistake.
7. As any user, I want destructive actions confirmed in a proper dialog that names the Order and the consequence, so that I understand what I am about to do.
8. As any user, I want dates shown as "Today", "Tomorrow", "Thu, Dec 19" or "Dec 19, 2026", and times as "2:30 PM", so that I don't decode ISO dates or seconds.
9. As any user, I want amounts like "₱16,000.00" and weights like "20 kg", so that numbers read the same everywhere.
10. As any user, I want each page to say in one line what it is for, with longer rules tucked under "How this works", so that I'm not met by paragraphs.
11. As any user, I want the rule that matters right beside the button it applies to, so that I read it at the moment it matters.
12. As any user, I want my portal to open on what needs me now, so that I know what to do next without hunting.
13. As any user, I want a notification to take me to the exact Order it is about, so that I'm not dropped at the top of a list.
14. As any user, I want to tell unread notifications from read ones at a glance, so that I notice what is new.
15. As any user, I want notifications for one Order grouped, or at least easy to scan, so that a busy day doesn't bury me.
16. As any user, I want the message list to show a preview, a time and the Order each conversation is about, so that I can find the right conversation.
17. As any user on a phone, I want the message list and a conversation to be two screens with a back button, so that opening a conversation doesn't push it below the list.
18. As any user, I want results and errors shown next to what I did, and closable, so that I see them and can dismiss them.
19. As any user, I want test-only material (the "Testing page" banner, "PREVIEW", the example conversation) hidden unless the site runs in development, so that the product doesn't look unfinished.
20. As any user, I want the sign-in page in my portal's colour, with Sign in, Register and one "Trouble signing in?" link, so that it is clear and uncluttered.
21. As a user who cannot sign in, I want "Trouble signing in?" to explain my options in plain words and say how to contact Farm to Home, so that I'm not faced with staff jargon.
22. As a new user, I want registration split into steps with a working progress bar, so that a long form feels manageable on a phone.
23. As a new user, I want to place my location by map pin, with latitude and longitude behind "Enter coordinates instead", so that I'm not shown raw coordinates.
24. As a new user, I want each document upload to say what counts and why it's needed, so that I upload the right thing the first time.
25. As a new user, I want form errors shown next to the field they're about, so that I can fix them.
26. As a screen-reader user, I want trackers, filters and menus labelled, so that I can use every portal.

**Buyer**

27. As a Buyer, I want the Orders page as a searchable list with the chosen Order in full beside it on a computer, so that I can work through many Orders quickly.
28. As a Buyer on a phone, I want the Orders list to fill the screen and an Order to open full screen with "← All orders", so that each screen stays simple.
29. As a Buyer, I want to filter Orders by stage (All, Needs you, Proposed, Accepted, Picked up, Arrived, Completed, Ended) from an arrow at the right of the search box, with a count per stage, so that filtering doesn't clutter the page.
30. As a Buyer, I want the arrow coloured and the search box to say which stage I'm viewing, so that I can tell a filter is on.
31. As a Buyer, I want a small tracker on every Order row (Ordered → Accepted → On the way → Arrived → Paid, or Collected for a Buyer Pickup), so that I see each Order's progress without opening it.
32. As a Buyer, I want each row to show the crop, kg, Order number, Farm, a short headline ("Ready to pay", "Coming tomorrow") and the total, so that I recognise each Order.
33. As a Buyer, I want the Orders that need me sorted first, so that payments and choices are never buried.
34. As a Buyer, I want the open Order to lead with a coloured headline, the full tracker with days, one sentence on what happens next and a single filled main button, so that I know what to do.
35. As a Buyer, I want the Pay button to show the amount, so that I know what I'm paying before GCash opens.
36. As a Buyer, I want Withdraw and Report a problem shown in red, with the Strike warning in the confirmation dialog, so that I don't take them lightly.
37. As a Buyer, I want each Order's Details (quantity, my price, produce, Delivery Fee and distance, total, how it travels, Pickup Date, pay by) and Timeline side by side on a computer and stacked on a phone, so that everything is there when I need it.
38. As a Buyer, I want each Order to name the Farm it comes from, so that I know who I'm buying from and where to collect a Buyer Pickup.
39. As a Buyer, I want a clear confirmation after proposing an Order, so that I know it went through.
40. As a Buyer, I want my home to show Orders to pay and Orders waiting on me, so that I act on them first.
41. As a Buyer, I want Marketplace cards with the crop name as the heading, the price prominent, a photo or placeholder, and the Farm's area, so that I can compare offers.
42. As a Buyer, I want "Preorder" shown once, as a badge, so that cards aren't repetitive.
43. As a Buyer, I want to search and filter the Marketplace by crop, Farm, and in stock vs Preorder, so that I find what I need.
44. As a Buyer, I want the Propose dialog to show the price as a short receipt (produce, Delivery Fee, total), so that I see what I'll pay.
45. As a Buyer, I want my profile to show my Strikes and any Unpaid block, so that I understand my standing.

**Farmer**

46. As a Farmer, I want my home to list proposals to accept and Orders to hand over, so that I don't miss a sale.
47. As a Farmer, I want to set a Listing's stock, price per kg and Listed/Hidden from the website, so that I can put my Crops on sale.
48. As a Farmer, I want each Crop card to show its stock and a "For sale" part listing its Listings with price, Listed/Hidden and whether I deliver, so that Crop and Listing are clear.
49. As a Farmer, I want the main Crop actions up front and the rest under a "More" menu, so that a Crop card isn't a wall of buttons.
50. As a Farmer, I want the suggested price explained in one line, with a way to apply it to a Listing, so that markup makes sense.
51. As a Farmer, I want the Orders page in look D, from my side, with the Buyer's record and my own Payout for the Order, so that I see what I'll receive.
52. As a Farmer, I want the message after accepting an Order to say the Buyer pays on receipt, so that I'm not misled about when money comes.
53. As a Farmer, I want the Farms page to scroll as a normal page, not as a box inside the page, so that it works on a phone.
54. As a Farmer, I want earnings and Payouts shown once, with "Paid out" and "On the way" totals, so that the numbers aren't repeated.
55. As a Farmer, I want my profile to show my phone number and my current Payout number, with the change form opened only on demand, so that it's tidy.

**Mover**

56. As a Mover on a phone, I want four daily tabs (Open, Mine, Trips, Messages) with Vehicles, Drivers and Profile under "More", so that the menu fits and the important tabs come first.
57. As a Mover, I want the old Deliveries tab shown only when my company has old deliveries, so that it doesn't confuse me.
58. As a Mover, I want each Open delivery to show its From and To areas, Pickup Date, distance and Delivery Fee clearly, with the fee prominent, so that I can choose well.
59. As a Mover, I want my deliveries grouped into To do, On the road and Done, so that finished deliveries don't crowd today's work.
60. As a Mover, I want each delivery to say plainly that it must go on a Trip before pickup, with "Add to trip" next to it, so that I know the next step.
61. As a Mover, I want addresses to open in Maps and phone numbers to be tap-to-call, so that I can navigate and call from the road.
62. As a Mover, I want buttons disabled with progress while a photo uploads, so that a double tap doesn't send twice.
63. As a Mover, I want Trips to show plate numbers, stops, total kg and Pickup Date, so that a Driver can use a Trip as a run sheet.
64. As a Mover, I want the Driver and Vehicle pickers to show who is already busy, so that I don't hit an error.
65. As a Mover, I want a failed Payout explained with its next step, so that "On the way" money that failed isn't a mystery.
66. As a Mover, I want the Orders and deliveries I carry shown in the look-D list where it fits, so that the portals feel the same.

**Staff**

67. As Staff, I want a "Needs attention" home listing open problems, flagged Payments, failed Payouts, waiting Code Requests and waiting Payout number changes, each with a count and a link, so that I know what to work on.
68. As Staff, I want the menu grouped by job (Accounts, Orders, Money), with badges on queues that need me, so that I can find things.
69. As Staff, I want every Staff page, including sign-in, styled in the shared design, so that nothing looks broken.
70. As Staff on a phone, I want tables shown as stacked cards and the menu collapsed behind a button, so that I can check things away from my desk.
71. As Staff, I want each page's rules in one line plus a closed "How this works", so that the pages are readable.
72. As Staff, I want to cancel an Order or record a no-show only from the Order's own page, with the Order in view, so that a mistyped number can't hit the wrong Order.
73. As Staff, I want people shown by name with a link to their Account, so that I can see who they are and contact them.
74. As Staff, I want Order numbers to link to the Order everywhere, so that I can jump straight to it.
75. As Staff, I want Approve on a Payout number change to show the number to call and to ask for confirmation, so that money isn't redirected by mistake.
76. As Staff, I want Reports to count Vehicles and pending Farmers correctly, so that I can trust the numbers.
77. As Staff, I want each message shown once, so that pages aren't doubled.
78. As Staff, I want the Movers list to list Movers by name, with their Vehicles inside, so that rows mean Movers and not Vehicles.
79. As Staff, I want glossary words (Buyer, Verified, Code Request, Vehicle condition), so that the dashboard matches how we talk.
80. As Staff, I want destructive actions (Close as Unpaid, Cancel Order, Delete) red, grouped under a heading and confirmed, so that they stand apart.
81. As Staff, I want Verification Requests to open on the pending ones and to act from the request's detail page, so that I review the documents before approving.

## Implementation Decisions

**Order of work.** The ticket breakdown follows this graph:

1. **Bugs first.** Fixes every verified audit bug without waiting for the new look. It blocks nothing and is blocked by nothing.
   - Farmer:
     - Stock, price and Listed controls for a Listing.
     - The "24 hours to pay" wording.
     - The "farmto" registration headline.
   - Buyer:
     - The Propose confirmation hidden by the view switch.
     - Withdraw losing its danger style.
   - Mover:
     - Blank From and To.
     - "Vehicle: #N" instead of the plate.
     - The "paid delivery" message.
     - The oversized Refrigerated checkbox.
     - The dead-end "completed" notification.
   - Staff:
     - Wrong Vehicle and pending-Farmer counts on Reports.
     - Flash messages shown twice.
2. **Server: Farm name on Orders.** Each v3 Order's data includes its Farm's name, for both the Buyer and the Farmer. It is a small, additive API field with an API changelog entry. Blocked by nothing.
3. **Shared foundation.**
   - One shared stylesheet with design tokens, and the per-portal accent set by the portal.
   - Lucide icons stored in the repo as SVG.
   - The page frame: sidebar on a computer; top bar and bottom tabs with "More" on a phone.
   - Buttons, chips, badges, cards, dialogs (replacing `window.confirm()`), the empty state and the "How this works" disclosure.
   - The look-D Orders list and detail, covering list, search, stage drop-down, row tracker, detail tracker and headline.
   - The format helper for dates, times, money and weights.
   - The rewritten Order wording.
   - Messages, Notifications and the Payout number panel.
   - The Buyer Orders page moved onto the result as the first user.
   - Blocked by ticket 2 for the Farm name; otherwise unblocked.
4. **Buyer portal**, **Farmer portal**, **Mover portal**, **Staff dashboard** and **Registration**: built in parallel by separate builders, each blocked by the foundation.
   - The Staff ticket also needs the Staff side of the foundation: base-template styles for tables, forms and badges.
   - Portal tickets never change the shared pieces. A needed change to a shared piece goes back to the foundation owner.

**Shared modules (deep, small interfaces):**

- **Format helper.** Turns raw values into display text:
  - a date or date-time becomes Today, Tomorrow, a weekday within a week, or "Dec 19, 2026";
  - a time becomes "2:30 PM";
  - money becomes "₱16,000.00";
  - a weight becomes "20 kg".

  It is the only place display formats live, used by every portal and by the Order wording.
- **Order view-model.** Given an Order and a role (buyer, farmer or mover), it returns everything any screen needs:
  - the bucket: needs you, waiting on others, or past;
  - the stage key for the filter;
  - the short headline;
  - the tone: you, waiting, done, danger or ended;
  - the tracker steps;
  - the next-step sentence;
  - which actions are allowed, with which kind (primary or danger).

  The existing Order rules move behind this interface. Screens only draw what it returns.

  From the prototype, the tracker for a delivered Order is Ordered → Accepted → On the way → Arrived → Paid. A Buyer Pickup is Ordered → Accepted → Collected → Paid. Each step is `done`, `now`, `todo` or `off` (for an ended Order), with the day it happened.
- **Orders list component.** Renders look D for any role from a list of Orders, the role's action map and an error handler.
  - Search covers crop, Farm and Order number.
  - The stage menu lists All, Needs you, Proposed, Accepted, Picked up, Arrived, Completed and Ended, with counts. Empty stages are hidden, and the current one is ticked.
  - The active filter shows as the accent-coloured arrow and a "Search <stage> orders" placeholder.
  - Rows are sorted with what needs you first.
  - Selection: on a computer the detail pane sits beside the list; on a phone an Order opens full screen with "← All orders".
- **Dialog helper.** Opens a confirm dialog with a title, a consequence line naming the Order, and a red or primary confirm button. Returns whether the user confirmed. It replaces every `window.confirm()`.
- **Page frame.** One shared shell gives every portal the same navigation pattern: a sidebar on a computer, and on a phone a top bar plus at most five bottom tabs with "More". Each portal supplies only its menu items, icons and accent.

**Per-portal decisions:**

- **Buyer:**
  - Home: Orders to pay, Orders waiting on you.
  - Marketplace cards are restyled and get search and filters.
  - Profile shows Strikes and any Unpaid block.
- **Farmer:**
  - Home: proposals to accept, Orders to hand over.
  - Farms shows Crop cards with stock and a "For sale" part per Listing (price, stock, Listed/Hidden, delivery), using the existing Listing update endpoint.
  - Rarely used Crop actions go under "More".
  - The Farms page scrolls normally.
- **Mover:**
  - Home: today's pickups and deliveries.
  - Tabs: Open, Mine, Trips, Messages, with "More" for the rest.
  - The legacy Deliveries tab shows only when old v1/v2 deliveries exist.
  - My deliveries is grouped into To do, On the road and Done.
  - Addresses link to Maps and phone numbers are tap-to-call.
- **Staff:**
  - A new "Needs attention" home view reads existing queues.
  - The menu is grouped by job (Accounts, Orders, Money), with badges.
  - All pages are styled.
  - Tables become cards on phones.
  - The hand-typed Cancel and No-show forms are removed from the Marketplace Orders page; both actions stay on Order detail.
  - Policy text collapses into "How this works".
  - Labels follow the glossary.
- **Registration:** one shared step layout for Farmer, Buyer and Mover:
  1. Account.
  2. Where you live.
  3. Farm or business, with map pin.
  4. Documents.

  It has a working progress bar, errors next to their fields, and latitude and longitude behind "Enter coordinates instead".
- **Login:** Sign in, Register and "Trouble signing in?" (the recovery options in plain words, plus "Contact Farm to Home"), in each portal's colour.
- **Development-only material** renders only with DEBUG on: the testing banner, PREVIEW and the example conversation.

**Words.** Glossary terms throughout:
- Buyer, never "Bulk Buyer";
- Verified;
- Code Request;
- Crop and Listing as the glossary defines them;
- Pickup Date, never "Delivery date";
- Vehicle condition, never "Stage".

**Unchanged:** the server's rules and endpoints, except ticket 2's additive field and the Staff "Needs attention" view. No new frameworks or build step.

## Testing Decisions

A good test checks behaviour someone can observe: given an Order or a page request, what text, buttons and states come out. It never checks how the code is arranged inside. Tests use the glossary's words.

Seams, from highest to lowest:

1. **Shared JavaScript modules, run in Node.** The format helper, the Order view-model and the Orders list's pure parts (filtering, counting per stage, sorting, headline, tracker steps) are tested with `node --test`.
   - The module source is loaded into a sandbox context, as the existing tests of the Order rules already do.
   - This is where the most logic lives, so this is where most new tests go.
   - Examples: a delivered Arrived Order gives bucket "you", headline "Ready to pay", the tracker with Arrived as `now`, and actions [pay (primary), report (danger), …]. A Buyer Pickup has no Arrived step. Tomorrow's Pickup Date reads "Tomorrow".
2. **Django test client against rendered pages.** For server-rendered behaviour:
   - the Staff "Needs attention" counts;
   - correct Reports counts;
   - each flash message appearing once;
   - development-only material absent with DEBUG off;
   - the removed hand-typed forms;
   - the Farm name in Order data (ticket 2).

   Prior art: the existing dashboard and businesses test modules.
3. **Browser check (quality bar, not unit tests).**
   - Before-and-after screenshots of every touched page at 390 px and 1366 px.
   - The 21 scripted flows (Mover trip to arrival, Fake GCash pay and decline, Payouts, cancel-or-collect, report and settle, Close as Unpaid and lift, Farmer expense and photo).
   - Run against the local demo database with Fake GCash.

Every ticket keeps the full Django suite and the Node tests green, and passes lint.

## Out of Scope

- The mobile apps. Other people handle them.
- Translation to Filipino or Taglish. English only for now, written simply enough to translate later.
- New server features beyond ticket 2 and the Staff "Needs attention" view. Each becomes its own server ticket:
  - password reset;
  - a Buyer editing their address or phone;
  - Mover and Driver profile edits.
- A dark mode.
- New frameworks (React, Tailwind) or a build step.
- Changing any business rule (ADRs 0001–0005 stand).
- Merging the prototype branch.

## Further Notes

- **Open check on Q24 tooling.** The browser check and the demo helpers (demo database reset, seed, Orders in every state, skip-ahead, Fake GCash) currently live outside the repo, in a temporary folder that a reboot can clear. See the question raised with the owner alongside this spec.
- **Order wording.** The prototype showed that the shared next-step sentences still print dates like "12/18/2026, 8:43:28 PM". They move onto the format helper in the foundation ticket.
- **Prototype stand-in.** The prototype borrowed Farm names from the Marketplace Listings. Ticket 2 replaces that with real data.
- **Additions beyond the spec** (recorded by the code review, P6 and P7; kept):
  - Read-only server additions: the Buyer's standing at `strikes/` (Strikes and Unpaid blocks), a Listing's `farm_area`, a conversation's `last_message`, `farm_name` on Orders (ticket 2), and the `CONTACT_PHONE` / `CONTACT_EMAIL` settings for "Trouble signing in?".
  - UI extras: renaming a Listing, the "Edit farm" dialog, the Mover Home's "Coming up" card, and the Staff menu's "Reports" group.
