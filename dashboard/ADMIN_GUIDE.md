# Admin Dashboard Operations

## Apply Schema And Create Initial Staff

Run migrations from the `fth_backend` project directory:

```powershell
..\env\Scripts\python.exe manage.py migrate
..\env\Scripts\python.exe manage.py createsuperuser
```

The migrations create the dashboard role groups and permissions. The first
superuser can sign in to Django admin at `/admin/` and manage staff accounts
under **Authentication and Authorization**.

## Create Staff Accounts And Assign Roles

Create a Django user, set a strong password, and enable **Staff status**. Staff
then sign in to the custom dashboard at `/dashboard/login/`; the dashboard uses
Django sessions and CSRF-protected POST forms. Do not create staff records in the
farmer `USERS` table.

The sidebar separates user records (Farmers, Movers and Bulk Buyers) from
dashboard features such as reports, verification requests, audit logs, the
Rate Card, Payout Numbers, Payouts and Marketplace Orders. The Movers section is at `/dashboard/movers/` (formerly
`/dashboard/logistics/`; old bookmarks give 404).

Assign one or more groups to give an account its work (a Staff account with
no group opens no page; see below):

| Group | Access |
| --- | --- |
| `Reviewer` | View farmer applications and documents, approve/reject code requests, and manually verify farmers. |
| `Code-mail clerk` | View the code-request queue, issue codes, print their letters, and record mailing. Can show a working code again (each look is audited). |
| `Auditor` | View reports and audit logs, and the read-only Listings and Consolidation pages. |
| `Support editor` | View and manage ordinary farmer, bulk-buyer, and Mover records, and view the Listings and Consolidation pages. |

Django combines permissions from all assigned groups. Superusers have all
permissions. Some pages have their own permission, which **no group
includes**; grant it in Django admin (user → User permissions) to the staff
who should do that work:

| Page | Permission | Who needs it |
| --- | --- | --- |
| Rate Card | `businesses.manage_rate_card` | Staff who set Delivery Fees |
| Crop types | `farmers.manage_crop_types` | Staff who keep the crop types Farmers can list |
| Reference Prices | `farmers.manage_reference_prices` | Staff who enter market prices from the DA's price monitoring |
| Crop names | `farmers.manage_crop_aliases` | Staff who keep the other crop names Farmers may text |
| Register a Farmer | `farmers.register_farmers` | Staff who register Farmers without smartphones |
| SMS tester (only while `SMS_PROVIDER=fake`) | `api.test_sms` | Staff who try SMS on a **test server**; it lets them act as any Farmer by text |
| Weight thresholds | `logistics.manage_weight_thresholds` | Staff who decide when a Consolidation Group is a Ready Load |
| Payout Numbers | `api.review_payout_number_changes` | Staff who approve GCash number changes |
| Payouts | `payments.manage_payouts` | Staff who watch and retry Payouts |
| Marketplace Orders | `businesses.manage_orders` | Staff who settle problems, cancel Orders, sort out flagged Payments and record no-shows |
| Lift the block on a Buyer (on an Unpaid Order's page) | `businesses.lift_unpaid_block`, as well as `businesses.manage_orders` | Staff trusted to let a Buyer who never paid propose again |
| Ratings | `businesses.moderate_ratings` | Staff who approve or reject Rating comments and decide Rating Reviews |
| Strike Reviews | `businesses.review_strikes` | Staff who remove or keep a Buyer's or Mover's Strike after a Strike Review |

**Staff with no group get nothing (deny by default).** An `is_staff` account
that is not a superuser and has no group (and no permission granted directly)
can sign in, but opens no dashboard page: its home says "You have no Staff
permissions yet" and asks it to see an administrator, and every other page
answers 403. Put the account in a role group, or grant the page permissions
above, to give it work. Superusers keep every permission.

To find such accounts, run:

```powershell
python manage.py list_ungrouped_staff
```

It prints each active, non-superuser Staff account with no group and no direct
permission (username, email, last sign-in), or says there are none.

## Verification Codes

Registration creates a pending verification request. A reviewer approves or
rejects it; a code-mail clerk issues the code and mails it, then records that
it was mailed. Do not copy a code into logs, tickets, or farmer-facing
responses. Codes are checked against a hash and expire 14 days after issuance.

### Printing and mailing the code letter

Issuing a code shows it with **Download letter (PDF)**: a one-page letter
with the Account holder's name and home address, the code, the date it stops
working and how to use it (in the app or website; by texting `VERIFY` and the
code for an SMS-only Farmer; in account recovery for a recovery code).

1. Download the letter and print it on **short bond** (Letter, 8.5 x 11 in)
   paper at 100% scale ("Actual size", not "Fit to page"), or the address
   will not line up with the window.
2. Fold it in three along the small marks at the edges: bottom third up,
   then the top third down over it, with the name and address facing out.
3. Put it in a **#10 window envelope** so the name and address show through
   the window, seal it and post it.
4. Choose **Mark mailed**. The code works only after it is marked mailed.

The letter is made when you download it and is never stored. The help lines
at its foot come from `CODE_LETTER_CONTACT_PHONE`, `CODE_LETTER_CONTACT_EMAIL`
and `CODE_LETTER_CONTACT_ADDRESS` (phone and email fall back to
`CONTACT_PHONE` and `CONTACT_EMAIL`); any that is not set is left out.

### Seeing a code again

While a code works (issued or mailed, not used, not expired, not replaced),
Staff who may issue codes see it on the Code Requests list and on the
request's page as ••••-•••• with **Show code** and **Download letter
(PDF)**. Each Show code and each download is recorded in the audit log
("Verification Code shown again", "Code letter downloaded") with your name;
the code itself is never logged. Other Staff see neither button. Once the
code is used, expires or is replaced, it can no longer be shown: a lost
letter then means issuing a new code (for a Farmer, **New code** under
"Code lost or mistyped?"; a Buyer or Mover Manager asks for a new code under
"Trouble signing in?"). Codes issued before this feature say "Issued before
codes could be shown again; reissue to see it".

This needs `CODE_ENCRYPTION_KEY` on the server (ADR 0011). Without it, a
code and its letter are shown only once, right after issuing, and the page
says so: download the letter then.

Users may type the code in lowercase or with spaces or dashes; it still
matches. Verifying an Account (by code or by hand) also marks all its phone
numbers and email addresses verified.

Recovery uses the same staff queue with purpose `recovery`. A valid recovery
code grants full farmer JWT access, as configured for this API. Manual
verification requires a reason and is limited to reviewers and superusers.

The **Verification Requests** page combines farmer, bulk-buyer and Mover
requests; filter by request type (Farmers, Bulk Buyers, Movers), status,
purpose and requested date. Rows for Movers show the applicant as a Mover
Manager. Bulk-buyer and Mover requests have account verification as their
purpose; recovery
requests are farmer-only. The farmer code queue's view,
review and issue permissions also govern these requests; application access and
review permissions are both required to open submitted documents. Review, issue
and mark mailed follow the same process.
Staff with manual-verification permission can verify an account from its request
detail after supplying a reason; the override is recorded in staff activity.

## Confirmations, deleting a Farmer, and Account history

**When the dashboard asks first.** Edits you can undo by editing again are
saved at once, with no "Are you sure?": saving or adding a crop type, crop
name, Reference Price, calendar season or weight threshold, and renaming,
retiring or bringing back a Produce Category, or removing a crop name.
Anything that can't be undone, moves money or blocks someone still asks
once: Delete, Reject, retiring a Reference Price, cancelling an Order, Close
as Unpaid, Payouts, the Rate Card, verifying by hand and a new code.

**Deleting a Farmer.** At the bottom of the Farmer's page, the red "Delete
this Farmer" box asks you to type the Farmer's username (or their full name
when they have none), shown in bold, then press **Delete Farmer**. Capitals
and extra spaces don't matter. If the text doesn't match, nothing is
deleted and the page says "Type the username, ana_farms, to delete this
Account." The deletion is still written to the audit log with a copy of the
Account. Buyers and Movers can't be deleted from the dashboard.

Deleting a Farmer is a soft delete: nothing is erased. The Account is
marked deleted and everything on it stays stored (Farms, Crops, Listings,
Orders, phone numbers, documents, Code Requests), so it still counts in
statistics. A deleted Farmer can't sign in, by app or by text, and is no
longer shown: not in the Farmers list or its count, not on their own page
(it answers "not found"), and not to Buyers, who no longer see their
Listings or their profile. No code can be issued for their Code Requests.
Their username stays taken. There is no undo from the dashboard. The
same goes for Buyers and Movers: one whose Account is marked deleted, or
whose Business or Mover is removed, is not in the Buyers or Movers list,
their searches or their counts on Reports (nor its Vehicles in the
Vehicles count).

The same rule holds for what Farmers delete themselves: an expense line,
a crop growth photo, or a Listing is marked deleted and kept, and no longer
shown on the Farmer's page here; a Farm's or Crop's main photo that the
Farmer replaces or removes is kept in storage and recorded.

**Account history.** The Farmer, Buyer and Mover pages and the Code Request
pages end with "Account history": everything in the audit log about that
Account, newest first, each with what happened, who did it (a Staff
username, or the Account itself), when, and any reason given (for example
for a verification by hand). It shows the 50 latest; for older ones, use
the Audit log. Only Staff who may read the audit log
(`farmers.view_dashboard_audit_logs`, for example the `Auditor` group or a
superuser) see it.

Dashboard filter and sort dropdowns apply as soon as their selection changes.
Use Search for text, number and date fields; a filter button appears if
JavaScript is off. Filters combine and remain in effect when paging or updating
status. Clear resets the page's filters.

- Farmers can be filtered by active farm location, size and active crop type.
  All farm criteria must match the same active farm.
- On a farmer's Farms tab, filter active or archived farms by location, size and
  active crop type. Archived crops do not match crop filters.
- Bulk buyers can be filtered by business address; Mover vehicles by body
  type, refrigeration and weight capacity. Audit logs can be filtered by action
  and target table. Address dropdowns include Region III reference locations
  and existing address values, and match case-insensitively and exactly.
  Crop choices come from the database and match a specific crop-type ID.
  Audit action and target searches are partial and case-insensitive.
- Every Marketplace Order that ends early has one audit entry, on target
  table `ORDER_TERMS` with the Order number as its target. Its new values
  say what caused it (`caused_by`: `staff`, `buyer` or `system`):
  `ORDER_CANCELLED_BY_STAFF`, `ORDER_CLOSED_UNPAID_BY_STAFF`,
  `ORDER_WITHDRAWN_BY_BUYER`, `ORDER_CANCELLED_BY_BUYER` (no Mover chose the
  Delivery), `ORDER_CANCELLED_UNANSWERED` (no Mover chose it and the Buyer
  didn't answer within 2 days) and `ORDER_LAPSED` (a Buyer Pickup not
  collected). A switch to Buyer Pickup is `ORDER_SWITCHED_TO_BUYER_PICKUP`,
  and lifting an Unpaid Order's block on its Buyer is
  `BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF`.
- Date bounds are inclusive and use the dashboard's configured time zone.
  Farmer and vehicle creation dates come from their earliest creation audit
  event; bulk buyers use their creation timestamp or, if absent, that audit
  event. Records without an available creation date cannot match a date filter.

On the Farmers, Movers and Bulk Buyers lists, right-click the table or use
**Columns** to show or hide columns. Drag a column's right edge to resize it;
keyboard users can focus that edge and use the left and right arrow keys
(Shift changes the width faster). **Reset columns** restores the defaults.
The table fills the available dashboard width and scrolls horizontally when
its columns need more space.
Each list keeps its own choices and widths in the current browser tab until
that tab is closed. No record data is saved in these preferences.
The farmer's optional phone and farm columns show the first phone and first farm
by their IDs; the first farm may be archived. Open the farmer to see all farms.

On the Bulk Buyers list the status column shows the owner Account's state
(Verified, Pending or Rejected) as read-only text. A Business is verified
exactly when its Buyer's Account is, so change it through the Verification
Requests page, not the list. A Crop's stage is the one its Farmer reported;
it reads "Not reported" until they set one, and "No calendar" when the Crop
has no calendar.

## Rate Card

The **Rate Card** page (`/dashboard/rate-card/`) sets every Delivery Fee. Each
band has a maximum Order weight, a base fee and a per-km rate; an Order uses
the smallest band its weight fits, and pays base fee + per-km rate × road
distance from the Farm to the Business. The starting bands follow ADR 0004
(up to 20, 300, 600, 1,000 and 5,000 kg). Orders heavier than the largest band
cannot be delivered, only collected by the Buyer.

- Edit values in place, tick a band's delete box to remove it, and use the
  empty row to add one. Saving applies every change at once, so two bands'
  weights can be swapped in one save.
- The page refuses negative fees, values that are not numbers, two bands with
  the same weight, weights of 1,000,000 kg or more, and an empty card.
- Changes apply to new quotes and to Orders the Farmer has not accepted yet.
  Accepted Orders keep the fee fixed at acceptance.
- Every change is written to the audit log as `RATE_CARD_BAND_UPDATED`,
  `RATE_CARD_BAND_CREATED` or `RATE_CARD_BAND_DELETED`, with old and new
  values. Filter Audit Logs by target table `RATE_CARD_BANDS` to review them.
- Access needs `businesses.manage_rate_card` (superusers have it; grant it to
  other Staff in Django admin).

## Weight thresholds

The **Weight thresholds** page (`/dashboard/weight-thresholds/`, menu Orders)
sets when a Consolidation Group counts as a **Ready Load**. Farm to Home
suggests groups of Open Deliveries going to one town with pickups close in
time; a group whose total weight reaches the threshold of the province it
goes to is marked a Ready Load, and Movers whose saved filters match it are
told once (`load.ready`).

- The default ("Every other province") starts at 1,000 kg. Edit it to suit
  the Movers you have; it cannot be removed.
- "Set a province's threshold" gives one Region III province its own value;
  setting it again replaces it. Remove a province's row to make it use the
  default again.
- The page refuses values that are not numbers, 0 kg or less, and 1,000,000
  kg or more.
- A lower threshold applies at once: Movers are told of any group it makes a
  Ready Load. The threshold is a signal, not a lock; Movers can still choose
  a lighter group or a single Delivery.
- Every change is written to the audit log as `WEIGHT_THRESHOLD_CREATED`,
  `WEIGHT_THRESHOLD_UPDATED` or `WEIGHT_THRESHOLD_DELETED` (target table
  `WEIGHT_THRESHOLDS`).
- Access needs `logistics.manage_weight_thresholds`, which no group includes
  (superusers have it; grant it in Django admin).

## Listings and Consolidation (monitoring)

Two read-only pages for watching the marketplace (capstone ticket 14). Both
need `farmers.view_marketplace_monitoring`, which the `Auditor` and
`Support editor` groups have (migration `farmers.0023`); nothing on them
changes data, so they write no audit entries.

- **Listings** (`/dashboard/listings/`, menu Produce): every Listing, newest
  first, 50 a page, with its Farm and Farmer, crop, stock, price per kg,
  Freshness (an estimate from the harvest date and shelf life), Preorder
  room (80% of the expected harvest less the Preorders already taken, for a
  Listing with no stock yet) and whether Buyers see it. Filter by active or
  not, crop type and province (the Farm's or the pickup address's), and
  search by Listing number, title, crop, Farm or Farmer. A Farmer who
  texts can take a Listing off sale themselves: `OFF` and its Listing
  number (for example `OFF 12`), then `YES` and the code texted back.
  They put it back on sale the same way with `ON` (for example `ON 12`),
  or in the Farmer's app; while they have Ratings Due it waits until they
  rate. A Listing its Farmer
  deleted in the app stays here marked **Deleted** (it is among the "Not
  active" ones); Buyers never see it again and it can't be put back, but
  its Orders carry on.
- **Consolidation** (`/dashboard/consolidation/`, menu Orders): the
  Consolidation Groups suggested to Movers right now, each with its total
  weight, drop-off town, Pickup Dates, Delivery Fees, Ready Load status
  against its Weight threshold, whether a Farmer is open to a shared pickup,
  and its Deliveries (linked to the Order's page); then the groups Movers
  chose as one (`Delivery.chosen_group`) whose Orders are still Accepted,
  Picked up or Arrived, with the Mover and when they chose them. Suggested
  groups are worked out when the page opens, as Movers see them.

## Crop types

The **Crop types** page (`/dashboard/crop-types/`, menu Produce) keeps the
kinds of produce Farmers can list. Each has a name and a Produce Category,
such as fruit, vegetable, grain or legume. Farm to Home sells fresh produce
only (no processed food or livestock), so a crop type with no Produce
Category cannot be listed; Listings already on the marketplace stay.

- **The Region III list** (capstone ticket 44). The upgrade, and every wipe
  of the database, adds 128 crop types grown in Central Luzon (from the
  Philippine Statistics Authority's 2023–2025 production figures), from
  Mango and Pechay to Taro Leaves and Pili Nut, each with its category.
  Leaves, tops and flowers are their own crop types (Green Papaya and
  Papaya, Young and Mature Coconut). Cashew and Pili Nut are in a new
  **Nuts** category. A crop type you already have (same name, case
  ignored) is not added again and keeps its name and category; its shelf
  life is filled in only if it was blank, never changed. 31 crop types
  come with a shelf life from a measured source; the rest are blank
  because no good source was found (Banana, Pineapple, Taro and Lime
  among them): fill them in from the suggestion below and your Farmers'
  experience. The list and its sources are in
  `database_migrations/region_iii_crop_types_review_seed.sql`.
- **Shelf life** is how many days a crop type keeps after harvest (1–365).
  Each harvest's Freshness (Fresh, Use soon, Past) is estimated from it and
  named by its last good day, the day before harvest day plus the shelf
  life: a 7-day crop harvested on Dec 18 is good until Dec 24, 7 days on
  sale, and Past from Dec 25, when it is no longer offered to Buyers. The
  Listings page shows it as "Fresh · good until Thu, Dec 24 (3 days
  left)". Leave it blank for no Freshness. A new shelf life applies to
  harvests entered from then on. Freshness is an estimate, not
  proof of quality.
- **Suggested shelf life** (capstone ticket 24). Under each shelf life, and
  in the edit form, the page shows what published trials found for that
  crop, matched by the crop type's name or one of its Crop names (case
  ignored). Open it to see each figure, where and how it was measured, the
  source (a link) and the day it was checked. How to read it:
  - "Suggested: 5–10 days at room temperature" comes from trials without a
    cold chain, as our Farmers sell. It is rounded down. The low end is the
    safer choice: a shorter shelf life only ends a harvest's Freshness
    sooner, while a longer one can offer Buyers produce that has turned.
    Read the conditions: a trial at 29 °C with fruit picked green may not
    match how your Farmers harvest.
  - "No room-temperature figure found" means only cold-storage figures
    exist. They are shown as "In cold storage (9–10 °C, 90% RH): 2 weeks.
    Expect shorter without cooling." and no number is suggested.
  - "No published figure in Farm to Home's table" means nothing was found
    yet for that crop.
  - Nothing is filled in for you: you always type the shelf life, and the
    suggestion never changes a saved one.
- **Adding a row (developers).** The table is
  [farmers/shelf_life_reference.py](../farmers/shelf_life_reference.py).
  Add a `Reference` with the crop's usual English and Filipino names and a
  `Figure` per figure: `kind` (`ROOM` or `COLD`), the figure in your own
  words, the temperature and humidity, the conditions (maturity, packaging,
  place), the citation with its page or table, the URL, and the day you
  checked it (`checked`). For a room-temperature figure set `low_days` and
  `high_days`, rounded down. Only use a figure you read yourself in the
  primary source: leave out numbers you could not read or saw only quoted
  elsewhere, and never paste text from the paper. Say where the research
  is kept (`.scratch/capstone-scope/shelf-life-sources.md`) and run
  `farmers.test_shelf_life_reference`, which checks every row has its
  source, URL, conditions and date.
- A notice at the top names each crop type that needs a category, with the
  old category text the upgrade could not map (for example "Spice" or
  "Mushroom"). Open it, choose a category and save.
- Edit and Add each ask before saving. A blank name, a name another crop
  type already has (case ignored) and a retired Produce Category are
  refused. A crop type already in a retired category keeps it when you save
  it; the editor shows it as "(retired: no new Listings)".
- Every change is written to the audit log as `CROP_TYPE_CREATED` or
  `CROP_TYPE_UPDATED`, with old and new values, shelf life included (target
  table `CROP_TYPES`).

### Proposed by Farmers

Farmers can propose a crop type that isn't in the list, with a name and a
Produce Category (capstone ticket 43). Until you decide, only the Farmer who
proposed it sees it: they can add a Crop of it to their own Farm, keep its
crop calendar and photos, but can't list it. A Farmer has at most 5
waiting. A name that is already a crop type or one of its Crop names is
refused in the app, so the queue holds new names only (two Farmers may
propose the same new name: approve one and match the other to it).

The **Proposed by Farmers** card at the top of Crop types lists each
waiting one, oldest first, with its proposed name, category, who proposed
it and how many Crops use it. **Decide** opens three choices, each asked
before it is done:

- **Approve:** confirm or correct the name and category (an active one is
  required) and set the shelf life, with the suggested shelf life shown
  beside it as for any crop type. It becomes an ordinary crop type: every
  Farmer can list it and Buyers see it. A name another crop type has, or
  one that is already a Crop name of another crop, is refused: match it
  instead.
- **Reject:** type the reason the Farmer sees (up to 500 characters). Their
  Crops keep it, but it can never be listed; they can change those Crops to
  another crop type.
- **Match:** choose the existing crop type it is ("Kamatis" is Tomato). The
  Farmer's Crops move to it and the proposed name becomes one of its Crop
  names, so the Farmer can text it, unless another crop already has that
  name. A harvest already recorded keeps the Freshness it had, as when a
  shelf life changes.

A decision is final and the Farmer is told in the app (and by text if the
Farmer is SMS-only). Each is written to the audit log as
`CROP_TYPE_APPROVED` (old and new name, category, shelf life),
`CROP_TYPE_REJECTED` (with the reason) or `CROP_TYPE_MATCHED` (the crop
type chosen, the Crop name added, if any, and how many Crops moved), with
you as Staff and the Farmer as the account (target table `CROP_TYPES`).
It needs the page's permission, `farmers.manage_crop_types`: nothing new to
grant. Proposed crop types appear on no other Staff page (Crop names,
Reference Prices, Listings, the Farmers filter, Regional crop calendar)
until approved.

### Produce Categories

The **Produce Categories** card at the bottom of the same page keeps the
categories (capstone ticket 25). Fruit, vegetable, grain and legume came
with the upgrade, which also made every crop type named onion, garlic,
ginger or mushroom a vegetable. Each row shows the name, its key, how many
crop types use it and whether it takes new Listings.

- **Add category:** type a name, for example "Herbs". Its key is made from
  the name ("herbs"; "Root crops" gives "root-crops") and never changes. A
  name another category has (case ignored), or one whose key is already
  taken (for example after a rename), is refused: choose another name.
- **Rename:** change the name and press Rename. Farmers and Buyers see the
  new name; the key stays, so the apps and saved filters keep working.
- **Retire:** the category takes no new Listings and is no longer offered
  for a crop type. Its crop types keep it and the Listings already up stay;
  Farmers trying a new Listing of one are told "<crop> can't be listed:
  <category> takes no new Listings.", in the app and by text. Buyers can no
  longer filter by it. **Bring back** undoes it.
- **Delete** shows only while no crop type uses the category. One in use is
  never deleted: move its crop types to another category first, or retire
  it.
- Delete asks first; adding, renaming, retiring and bringing back don't
  (each can be undone). Every change is written to the audit log as
  `PRODUCE_CATEGORY_ADDED`, `PRODUCE_CATEGORY_RENAMED`,
  `PRODUCE_CATEGORY_RETIRED`, `PRODUCE_CATEGORY_RESTORED` or
  `PRODUCE_CATEGORY_DELETED`, with old and new values (target table
  `PRODUCE_CATEGORIES`). The "Last changed" line counts these too.
- It needs the same permission as the page, `farmers.manage_crop_types`.
- Access needs `farmers.manage_crop_types` (superusers have it; grant it to
  other Staff in Django admin).

## Regional crop calendar

Each row of **Crop types** has a **Calendar** button
(`/dashboard/crop-types/<id>/calendar/`, same permission
`farmers.manage_crop_types`). It keeps when the crop type is usually planted,
harvested and available in Central Luzon.

- Add one season per area or time of year: the area (for example Pampanga),
  the harvest months (required), the planting months and availability months
  (optional: availability is the harvest months when blank), a note and the
  source (for example DA Region III). A range may cross the new year,
  November to February.
- Farmers see the seasons while they fill a Listing's crop calendar ("Tomato
  is usually harvested in Pampanga from January to April."), and Buyers see
  the matching season on Preorder Listings. Both are told it is for planning
  only, not a guarantee of yield.
- Delete asks first; saving a season doesn't (edit it again to undo).
  Every change is written to the audit log as `REGIONAL_SEASON_CREATED`, `REGIONAL_SEASON_UPDATED` or
  `REGIONAL_SEASON_DELETED` (target table `REGIONAL_CROP_SEASONS`).

## Reference Prices

The **Reference Prices** page (`/dashboard/reference-prices/`, menu Produce)
keeps the market prices Farmers see beside their suggested price. There is no
DA connection: enter each one by hand, for example from the Department of
Agriculture's Bantay Presyo.

- Each price has a crop type, a low and a high price per kg, the market or
  area, the date it was observed and the source.
- Farmers see the latest one for their crop type (the latest date observed),
  with its date and source, and the words "A reference, not a set price."
  Farm to Home does not set or enforce prices.
- A price observed more than 14 days ago is marked Old, for Staff and
  Farmers (`REFERENCE_PRICE_OLD_AFTER_DAYS` changes the 14).
- Edit corrects a price; Retire stops showing it (Farmers then see the next
  latest one, or none). Nothing is deleted: replaced and retired prices are
  listed under History.
- Every change is written to the audit log as `REFERENCE_PRICE_CREATED`,
  `REFERENCE_PRICE_UPDATED` or `REFERENCE_PRICE_RETIRED` (target table
  `REFERENCE_PRICES`).

## Register a Farmer

The **Register a Farmer** page (`/dashboard/register-farmer/`, in the menu
under Accounts) is for a Farmer without a smartphone, who will use Farm to
Home by text.

1. Fill in the Farmer's name and **mobile number** (texts go to it), the home
   address, the Farm's size and address. Leave the username empty to have one
   made from the number (`farmer_` and its last seven digits). The house
   number and street of both addresses are optional: leave them empty when
   the Farmer has none; the barangay, town, province and postal code are
   needed.
2. Add a scan or photo of each of the five documents: JPG, PNG or PDF, 10 MB
   at most; the profile photo must be a JPG or PNG.
3. Choose **Register Farmer**. A wrong field or file is named at the top and
   nothing is saved.

The Account is **SMS-only**: texts are on, with every update on the
Farmer's Orders texted (proposed, withdrawn, cancelled, chosen by a Mover,
picked up, completed, Payout sent, and since architecture ticket 06 also a
lapsed Buyer Pickup, a Problem reported or settled, an Order closed as
Unpaid, a Mover giving the Delivery back, no Mover choosing it, the Buyer
switching to Buyer Pickup, and a harvest short of its Preorders; see "Texts
people may receive" below), no password is shown to anyone,
and the Farmer cannot sign in to the app until they set a password through
account recovery. Unlike the app, this page accepts an address outside the
Region III list, for a Farmer from a neighbouring area: check that the area
is one Farm to Home serves before you register them. This page has no map,
so the Farm has **no map pin** and can't be listed until you add one (see
Map pins below). Its Code Request appears under Verification Requests;
review it, issue and mail the code as for any Farmer. Tell the Farmer to text
`VERIFY` and the code from the registered number (for example `VERIFY
ABCD-2345`); the reply says whether it worked. A wrong code, or one not yet
marked mailed, does not verify; documents you requested must come first.

The audit log's `CREATE` entry for the Account (target table `USERS`) names
you, with `registered_by: Staff` and `sms_only: true`. Texted VERIFY attempts
are logged as `SMS_VERIFY`. Access needs `farmers.register_farmers`
(superusers have it; grant it to other Staff in Django admin).

## Map pins

A person whose map would not load may register without a **map pin**
(capstone ticket 48). Until the pin is added, only what needs a distance
waits: their Farm can't be listed, their Business gets no Delivery Fee (Buyer
Pickup still works), and their company address can't be used for Open
Delivery distance filters. You may still approve the Account. Farms
registered on **Register a Farmer** (no map there) and some older addresses
have no pin either.

- **Where you see it:** a **No map pin** marker next to the Account in
  **Verification Requests**, and next to the address on the Account page
  (Farmer: each Farm; Buyer: the Business address; Mover: the company
  address) and the Code Request page.
- **Adding it** (for example after a phone call): open **Add map pin** under
  the marker, enter the latitude and longitude ("15.75999, 121.56087", from a
  map app) and a **reason**, and choose **Add pin**. The pin must lie in the
  address's own barangay, town and province; if it does not, the message
  says where it is, so correct the address first. An address that already
  has a pin can't be changed here.
- **Audit:** `MAP_PIN_ADDED` on `ADDRESSES`, naming you, the old and new
  `gps_coordinates` and the reason.
- **Access:** `farmers.manage_dashboard_records` or
  `farmers.register_farmers`.

The person can also add it themselves from the "Add your map pin" banner in
their portal. They get one "Add your map pin" notification when the Account
is Verified (an SMS-only Farmer gets it as a text, when a Farm needs it).

## Texts people may receive about an Order

Since architecture ticket 06, these Order updates can be texted too. SMS-only
Farmers get all of them; Accounts with the app only if they tick them in
their SMS settings, except "No Mover chose the Delivery", which is on for
Buyers unless they changed their settings. Names are cut to fit one Text
(160 characters); "12" is the Order number. When a Farmer calls about one,
the Order's page shows what happened:

| Update | Who | Text (example) |
|---|---|---|
| A Buyer Pickup lapsed | Buyer | `FTH Order 12: you did not collect 20kg Tomato within 3 days, so it lapsed and you have a Strike. Nothing is owed. See the app.` |
| | Farmer | `FTH Order 12: Reyes Grocery did not collect 20kg Tomato within 3 days, so it lapsed. The stock is back on your Crop.` |
| A Problem reported | Farmer, Mover | `FTH Order 12: Reyes Grocery reported a problem with 20kg Tomato. Farm to Home Staff will review it and settle what they pay.` |
| You settled a Problem | Buyer | `FTH Order 12: Staff settled your problem with 20kg Tomato. Pay P800.00 instead of P1,209.00 with GCash in the app within 24 hours.` |
| | Farmer | `FTH Order 12: Staff settled the problem Reyes Grocery reported. Your Payout is P700.00 once they pay.` |
| | Mover | `FTH Order 12: Staff settled the problem Reyes Grocery reported. Your Delivery Fee Payout is P100.00 once they pay.` |
| You settled a Problem at nothing | Buyer | `FTH Order 12: Staff settled your problem with 20kg Tomato. You pay nothing, and the Order is complete.` |
| | Farmer, Mover | `FTH Order 12: Staff settled the problem Reyes Grocery reported. They pay nothing, so no Payout is made.` |
| You closed an Order as Unpaid | Buyer | `FTH Order 12: you never paid P1,209.00 for 20kg Tomato, so it is closed as Unpaid. No new Orders until Farm to Home lifts the block.` |
| | Farmer, Mover | `FTH Order 12: Reyes Grocery never paid for 20kg Tomato, so Farm to Home closed it as Unpaid. No Payout is made.` |
| A Mover gave the Delivery back (or you recorded a no-show) | Buyer, Farmer | `FTH Order 12: Bautista Hauling can no longer carry 20kg Tomato. It is open for other Movers to choose.` |
| No Mover chose the Delivery by its Pickup Date | Buyer | `FTH Order 12: no Mover chose 20kg Tomato. In the app, cancel it or collect it yourself, with no Delivery Fee. No answer in 2 days: cancelled free.` |
| | Farmer | `FTH Order 12: no Mover chose 20kg Tomato. Reyes Grocery will cancel it or collect it from your Farm.` |
| The Buyer will collect it instead | Farmer | `FTH Order 12: Reyes Grocery will collect 20kg Tomato from your Farm. Reply PICKED 12 when they do.` |
| A harvest is short of its Preorders | Farmer | `FTH: Your Tomato harvest is short of Preorders 12, 15. Farm to Home Staff will contact you to settle it.` |
| | Buyer | `FTH Order 12: the Tomato harvest is short. It covers 15kg of your 20kg Preorder. Farm to Home Staff will contact you.` |

A short Preorder's Buyer is now also told in the app. The words of every
in-app Order notification are unchanged.

## SMS tester (test servers only)

The **SMS tester** page (`/dashboard/sms-tester/`, in the menu under
Accounts) lets Staff try two-way SMS before a real SMS provider is chosen.
It exists only while the server runs the fake provider (`SMS_PROVIDER=fake`);
with a real provider, or SMS off, the page and its menu item are gone (404).

> **Warning: this is for test servers only.** While it is on, anyone with
> the tester can act as **any Farmer** by text: post and change Listings,
> accept or decline Orders and confirm each change with the code, because
> the page shows every Confirmation Code in full. Grant `api.test_sms` to as
> few Staff as possible, and only on a server with test Accounts.

- **Text the server:** type the phone to text as and the Text (for example
  `LIST tomato 5 30`), then **Send**. It is handled exactly like a text from
  the SMS provider: from a Farmer's Verified phone it is that Farmer's SMS
  Command; from any other number it gets the usual help text.
- **Latest Texts** lists the Texts sent and received, newest first; choose a
  phone to see only its Texts. A reply that asks for a code shows it in full
  ("Reply YES 4821…"), so you can text `YES 4821` back. The SMS log itself
  keeps codes masked; the tester's copy of each Text is kept for a day.
- Nothing reaches a real phone while SMS is fake.
- Every use is in the audit log: `SMS_TESTER_TEXTED` (who, and which phone)
  for each Text you send, `SMS_TESTER_READ` each time you open the list. The
  text and the code are never in the audit log.
- Access needs `api.test_sms` (superusers have it; grant it to other Staff in
  Django admin). No group includes it.

The older **Fake SMS page** (`/api/sms/fake/`) stays for local development
only: it answers only with `DEBUG` on, needs no permission and is not
audited.

## Crop names

The **Crop names** page (`/dashboard/crop-names/`, in the menu under Orders)
keeps the other names Farmers may text for a crop. A Farmer lists produce by
SMS with `LIST <crop> <kg> <price>` (for example `LIST kamatis 100 45`); Farm
to Home matches the crop's own name first, then these names, in any case.

- The Region III crop types come with their usual Filipino names already
  here (capstone ticket 44), such as "kamatis" for Tomato, "saging" and
  "saba" for Banana and "talbos ng kamote" for Sweet Potato Tops. A name
  you had already given another crop stays with it. Kapampangan names are
  not included yet: add the ones your Farmers text.
- Pick the crop, type the name and choose **Add name**. Names are stored lower
  case with single spaces.
- The page refuses an empty name, a name over 60 characters, a name already
  used for any crop, and a crop's own name.
- Remove a name with its button; Farmers can no longer text it, and Listings
  already made are not changed.
- Every change is written to the audit log as `CROP_ALIAS_ADDED` or
  `CROP_ALIAS_REMOVED` (target table `CROP_ALIASES`).
- Access needs `farmers.manage_crop_aliases` (superusers have it; grant it to
  other Staff in Django admin).

## Payout Numbers

Farmers and Mover Managers give **one GCash Payout number**, where every
Payout goes. The first number takes effect at once. Changing it needs Staff:
until a change is approved, Payouts keep going to the current number.

The **Payout Numbers** page (`/dashboard/payout-numbers/`) lists the changes
waiting for review and the last 50 decisions.

- **Check the change with the Account holder before approving**, for example
  by calling the phone number on their Account. A changed GCash number is the
  easiest way to steal someone's Payouts.
- **Approve** makes the new number current. **Reject** needs a reason, which
  the Account holder sees; the old number stays.
- Each decision is recorded in the audit log (`PAYOUT_NUMBER_APPROVED` /
  `PAYOUT_NUMBER_REJECTED`, with old and new number and the reason), and the
  Account is notified in the app and by email. A change can be decided once.
- Access needs `api.review_payout_number_changes`.

## Payouts

When a Buyer's Payment clears, the Farmer's Payout (quantity × Agreed Price)
is sent automatically to their Payout number, for a Preorder too. When an
Order is Completed,
the Delivery Fee Payout goes to whoever carried it (the Mover, or the Farmer).
The **Payouts** page (`/dashboard/payouts/`) shows the ones that need you:

- **Needs attention:**
  - **Failed** Payouts, with the gateway's reason. Fix the cause (for example
    a wrong number), then press **Retry**. Each retry is a new attempt with a
    new reference and is audited as `PAYOUT_RETRIED`.
  - **No Payout number:** the recipient has not given a number. They were
    notified once (in the app and by email); the Payout goes out by itself as
    soon as they add one.
- **Payments for Staff to sort out:** money that cleared after the Order was
  already closed. Nothing is refunded automatically; sort it out and mark it
  on Marketplace Orders (below).
- **Being sent**, and the 50 most recent **paid out**.

Payouts are sent and confirmed without Staff. An attempt interrupted for 10
minutes is resent by `process_order_deadlines` with the same reference, so it
cannot pay twice. If a Farmer owes money from a cancelled Order, it is taken
out of their next Payouts first. Access needs `payments.manage_payouts`.

## Marketplace Orders

The **Marketplace Orders** page (`/dashboard/marketplace-orders/`) is where
Staff settle v3 Orders (the propose / accept / pay flow). Access needs
`businesses.manage_orders`.

### Finding an Order

Use **Browse all Marketplace Orders** at the top of the page
(`/dashboard/marketplace-orders/all/`) to find any Order: search by Order
number or by part of the Buyer's or Farmer's username, and filter by status
(or "In progress" / "Ended"), by who carries it, or to Orders with a reported
problem. Click an Order number (here or in the tables below) to open it. The
Order page shows its terms, every status change and who made it, the Mover
that chose it (and any that gave it back), Strikes, Payments, Payouts and the
arrival photo. It offers only the actions open for the Order right now:
**Settle** (problem reported), **Close as Unpaid** (Payment overdue),
**Lift the block** (Unpaid, if you have the permission), **Record Mover
no-show** (Accepted with a Mover holding it), **Cancel order** (before
Completed) and **Mark sorted out** on a flagged Payment. They work as
described below and bring you back to the Order. Which buttons show is the
same rule the server refuses by (architecture ticket 01), so a button you see
works. While a Payment the Buyer started in the last hour is pending,
**Close as Unpaid** and **Cancel order** still show, but greyed out with a
clock and the reason ("The Buyer started a Payment for this Order; wait for
it to clear or fail before closing the Order." / "The Buyer's Payment is in
progress at the gateway. Cancel once it has failed; …"): reload the page
once it has cleared or failed.

### Reported problems

After an Order arrives (or a Buyer Pickup is collected), the Buyer is asked
to pay; paying confirms they received it and completes the Order. Instead of
paying, they can report a Problem (short, damaged or wrong produce) any time
until they pay, even after their 24 hours have run out (a late-payment
Strike already given stays), which stops the clock. If a Payment they
started earlier clears while the Problem waits for you, it completes
nothing and is listed under Payments for Staff to sort out. Nothing completes by itself. Orders with
a reported problem wait here, with the Buyer, the Farmer, whoever carried the
Order, times, what kind of problem, the Buyer's note and a link to the
arrival photo. Talk with the parties, then either:

- **Settle** it: enter what the Buyer owes (from the full amount down to
  nothing) and how much of the shortfall the Farmer's Payout bears; the
  Delivery Fee Payout of whoever carried the Order bears the rest (at most the
  Delivery Fee). Put short or wrong produce on the Farmer, damage in transit
  on the Delivery Fee, or share it between them. Amounts that don't add up
  are refused.
  The Buyer is told the new amount and has a fresh 24 hours to pay it (the
  reminder, overdue Strike and Close as Unpaid then work as for any Order);
  the Farmer and whoever carried it are told their Payouts. When the Buyer
  pays, each Payout goes out less its share. Settling at nothing completes
  the Order at once with no Payment and no Payouts. Audited as
  `ORDER_PROBLEM_SETTLED_BY_STAFF` with the amounts. A problem is settled
  once; or
- cancel it (next section).

### Overdue Payments

The Buyer has 24 hours from the Payment request (when the Order arrived, or
when the Farmer marked a Buyer Pickup collected) to pay, and is reminded 4
hours before they run out. When they run out, `process_order_deadlines`
records a Strike against the Buyer, tells them they can't propose new Orders
until they pay, and emails the addresses in `STAFF_ALERT_EMAILS` once per
Order. The Order is listed here with what the Buyer owes. Chase the Buyer: a
late Payment still completes the Order and pays the Farmer and whoever
carried it.

If they never pay, press **Close as Unpaid** (with an optional note). The
Order ends **Unpaid**: it can no longer be paid and nobody is paid. The
Buyer, the Farmer and whoever carried it are notified, and it is audited as
`ORDER_CLOSED_UNPAID_BY_STAFF`. It is refused while a Payment the Buyer
started in the last hour is still pending; wait for it to clear or fail. The
Buyer's Strike stays: use it, with their other Strikes, to decide whether to
suspend the Account.

The Buyer stays unable to propose new Orders. If you decide to let them
(say they paid you another way), open the Order and use **Lift the block**
with a reason. It needs the `businesses.lift_unpaid_block` permission, is
audited as `BUYER_UNPAID_BLOCK_LIFTED_BY_STAFF` with your reason, and leaves
the Order Unpaid.

### Cancel an Order

Staff can cancel any Order before it is Completed (Proposed, Accepted,
Picked Up or Arrived, including ones with a reported problem), at the Buyer's
or the Farmer's request. Enter the **Order #**, choose **Who asked**, give a
**Reason** (required), tick **Give the Buyer a Strike** if the cancellation
should count against them, then confirm.

Cancelling **moves no money**. Buyers pay on receipt and paying completes the
Order, so nothing has been paid: nothing is refunded, nothing is taken from
the Farmer's future Payouts, and whoever already carried the Order is paid
nothing. While a Payment the Buyer started in the last hour is pending at
the gateway the Order can't be cancelled; wait until it fails or is an hour
old (if it clears, the Order is Completed). The same rule holds for Close as
Unpaid and for the Buyer reporting a Problem.

Stock held for the Order goes back to the Crop if it was cancelled before
pickup, a Mover's Delivery is released and taken off its Trip, the Buyer,
Farmer and any Mover are notified, and the cancellation is audited as
`ORDER_CANCELLED_BY_STAFF` (who asked, whether a Strike was given, reason).

### Payments for Staff to sort out

v3 makes no refunds and records nothing a Farmer owes (ADR 0005). A Payment
that clears when its Order can no longer be paid (it was withdrawn, cancelled,
lapsed or closed as Unpaid meanwhile), that clears while a reported Problem
waits for Staff or for an amount Staff have since settled away from, or one
found cleared when Staff cancel an Order, is listed here, with why. Nothing
else happens: the Order stays as it was and no Payout goes out. Talk with the Buyer and sort it out by hand (for example a refund from the
Xendit dashboard), then enter **What was done** and press **Mark sorted out**.
It leaves the list and is audited as `PAYMENT_SORTED_BY_STAFF` with your note.

### Open Deliveries no Mover has chosen for 48 hours

Open Deliveries no Mover has chosen for 48 hours (counted from acceptance,
or from the last time a Mover released one). `process_order_deadlines` also
emails the addresses in `STAFF_ALERT_EMAILS` once per Delivery (again only
if it is released and unchosen for another 48 hours). Try to find a Mover.
If it is still unchosen on its Pickup Date, the Buyer is asked to cancel it
or to collect it themselves with no Delivery Fee, and Movers no longer see
it; nothing has been paid, so neither moves money, and no Staff action is
needed. Cancelling this way is free: the Buyer gets no Strike, because no
Mover came. If the Buyer doesn't answer within 2 days, the Order is
cancelled for them the same way, free (audited
`ORDER_CANCELLED_UNANSWERED`). A Buyer Pickup that the Buyer hasn't
collected within 3 days after its Pickup Date (or, if they switched to it
later, after the day of the switch) lapses automatically: its stock goes back to the
Crop and the Buyer gets an "uncollected Buyer Pickup" Strike, listed under
Buyer Strikes.

### Mover Strikes and no-shows

A **Strike** is recorded automatically when a Mover releases a Delivery less
than 24 hours before its Pickup Date. The page shows each Mover's count of
Strikes that count (not removed after a Strike Review) with the latest date,
and the 50 most recent Strikes with the reason and who recorded them, a
removed one marked "Removed after review". Use them to judge which Movers to
trust.

To **record a no-show** (the Mover who chose a Delivery did not come to the
Farm), enter the **Order #** and an optional note under **Record a no-show**.
This records a `no_show` Strike against that Mover, reopens the Delivery for
other Movers, notifies the Buyer and Farmer, tells the Mover what to do now
and that they may ask for a Strike Review, and is audited as
`MOVER_NO_SHOW_STRIKE`. It works only while the Order is still Paid (not
picked up).

### Strike Reviews

A Buyer or a Mover who thinks a Strike was a mistake may ask Staff to look
again (GLOSSARY: Strike Review): once per Strike, within 30 days of it, with
a reason. Their open reviews wait on the **Strike Reviews** page
(`/dashboard/strike-reviews/`, under Accounts; also on Needs attention) and on
the Buyer's or Mover's own Staff page, beside the Strike. Deciding needs
`businesses.review_strikes`, which no group includes: grant it person by
person. Staff without it see the review but no form.

Check the Order and decide:

- **Remove the Strike** if it was a mistake. It stops counting against them
  everywhere (a Buyer's record that Farmers and Movers see, Strike counts on
  Staff pages) but stays in the history, marked "Removed after review".
- **Keep the Strike** with a reply (needed) saying why. They read the reply
  beside the Strike.

Either way the Buyer or the Mover Manager is told, in the app and by email,
and the decision is audited (`BUYER_STRIKE_REMOVED_AFTER_REVIEW` /
`BUYER_STRIKE_KEPT_AFTER_REVIEW` for a Buyer's Strike,
`MOVER_STRIKE_REMOVED_AFTER_REVIEW` / `MOVER_STRIKE_KEPT_AFTER_REVIEW` for a
Mover's). A review is decided once. The page also lists the 30 latest
decisions.

## Ratings

After an Order is Completed, its Buyer, Farmer and Mover rate each other
(GLOSSARY: Rating). The **Ratings** page (`/dashboard/ratings/`, under
Accounts) is where Staff with `businesses.moderate_ratings` check them. The
permission is in no group: grant it person by person.

- **Comments waiting for approval.** Every comment waits here before anyone
  but its writer sees it; the stars count as soon as the Rating is revealed.
  **Approve** shows it to the person rated and beside their average.
  **Reject** needs a reason: abusive, gives personal details, not about this
  Order, or Other (with a note for the writer). The person rated never sees
  a rejected comment; its writer sees "Not shown" with the reason, is told in
  the app, and may rewrite it until the Rating's 7 days end, when it comes
  back to this list. If the writer changes a comment while you read it, the
  decision is refused: read it again.
- **Rating Reviews.** The person rated may ask once per Rating, saying why it
  is unfair. Check the Order and decide: **Remove the stars** (they stop
  counting in every average; you still see them, struck through, on the
  Account's page), **Remove the comment**, **Remove both**, or **Keep the
  Rating** with a note (needed), which the person who asked reads. They are
  told either way. A review is decided once.
- **Low averages.** Anyone whose average is below 2.5 across at least 5
  revealed Ratings with stars. This is information only: nothing happens to
  the Account. Use it, like Strikes, to decide whether to talk to them.
- Needs attention shows the waiting comments, the open Rating Reviews and the
  low averages to Staff with the permission.
- Every approval, rejection and Rating Review decision is in the audit log:
  `RATING_COMMENT_APPROVED`, `RATING_COMMENT_REJECTED`,
  `RATING_REMOVED_AFTER_REVIEW`, `RATING_KEPT_AFTER_REVIEW` (target table
  `RATINGS`).
- A Rating never gives a Strike or blocks anyone; only Staff and the
  system's own rules do that.

## Scheduled Jobs, Logs And The Health Check

Two cron jobs keep the marketplace moving: `process_order_deadlines` every
15 minutes and `run_daily_maintenance` once a day.

**A failed run.** Render shows the run as failed (exit code 1). For
`process_order_deadlines` it means at least one of its seven sweeps (payment
reminders, overdue payments, unchosen Delivery alerts, unchosen Delivery
offers, unanswered Delivery offers, uncollected Buyer Pickups, Payouts)
raised an error. The other sweeps still ran. The last line names the ones
that failed, for example
`CommandError: 1 of 7 deadline sweeps failed: Payouts`. What it means for
Staff: whatever that sweep does didn't happen this time (for example, no
Payout was sent or resent). The next run, 15 minutes later, tries again, so
one failure after a database hiccup is not a worry; the same sweep failing
run after run is, and needs a developer.

**Where to look.** In Render, open the cron job, then the failed run's logs.
Each failure is a line like
`ERROR businesses.management.commands.process_order_deadlines: Deadline sweep Payouts failed`
followed by its traceback. The web service's logs (same format) show
notification and email failures (`shared.notifications`), payment gateway and
Payout problems (`payments.*`) and server errors (`django.request`). Set
`LOG_LEVEL=WARNING` to see less, or `DEBUG` level only when investigating.

**Health check.** `https://<host>/` answers `200 {"message": "FTH API is
running."}` when the database and the cache table work, and
`503 {"message": "FTH API is unavailable."}` otherwise. With `/` as its
health check path, Render uses it to decide whether the service is healthy.
The reason for a 503 is in the service's logs
(`shared.views: Health check failed`).

## Production Checklist

- In Render's build command, run `python manage.py collectstatic --noinput`
  after installing requirements and before starting the server. WhiteNoise
  serves the collected dashboard assets. Do not rely on `DEBUG` to
  serve static files in production. This step is required: it writes the
  fingerprinted file names (`staff.<hash>.js`) and their manifest, and without
  them every page fails with a server error.
- Set a unique, high-entropy `SECRET_KEY` in the deployment environment; do not
  use the development fallback.
- Set `DEBUG=False` and configure `ALLOWED_HOSTS` for the deployed domains.
- Serve the dashboard only over HTTPS; enable secure session and CSRF cookies
  and the appropriate HSTS policy at the application or trusted proxy.
- Apply and verify migrations in staging before production, and back up the
  database before applying schema changes.
- Keep the physical code-mailing process restricted to authorized staff and
  review audit events regularly.
- Delivery Fees use OpenRouteService when `OPENROUTESERVICE_API_KEY` is set,
  and the public OSRM server otherwise (ADR 0006). Schedule
  `python manage.py process_order_deadlines` every 15 minutes alongside the
  daily `run_daily_maintenance` job. Without it unchosen Deliveries are not
  flagged, and Payouts are not resent.
- Set `XENDIT_SECRET_KEY` (a test key) and `XENDIT_CALLBACK_TOKEN`, register
  the webhook `https://<host>/api/payments/xendit/webhook/` in Xendit, and
  leave `PAYMENTS_LIVE_MODE` off until real payments are allowed. Optionally
  set `STAFF_ALERT_EMAILS` for unchosen-Delivery alerts.
- Grant the Payout Numbers, Payouts and Marketplace Orders permissions to the
  staff who need them.
- Before deploying the deny-by-default change (ops-safety ticket 02), run
  `python manage.py list_ungrouped_staff` against production and put every
  listed account in a group: after the deploy they open no dashboard page.
- Run the test suite and lint before deployment:

```powershell
..\env\Scripts\python.exe manage.py test farmers businesses movers payments shared.tests dashboard
..\env\Scripts\python.exe -m ruff check .
```