# Staff dashboard: UI audit findings

111 findings: 22 high, 56 medium, 33 low. Templates in dashboard/templates/dashboard/ unless stated. `→` = direction hint. The All Orders list had no screenshot (template only).

## 1. Login (login.html)
- [visual / high] No styling: browser serif, 170px inputs, no card/brand; doesn't extend base.html (login.html:1-31).
- [layout-phone / medium] At 390px inline labels, ~20px-tall inputs and button.
- [confusing / low] "Dashboard sign in" never says Farm to Home or Staff.
- [visual / low] Unstyled Django error list (login.html:12, 20, 25).

## 2. Farmers list (records.html)
- [layout-phone / high] Tables `min-width:760px` (records.html:164); at 390px only Name and Created visible; Account/Delete off-screen, no scroll cue.
- [layout-phone / high] First record at y≈1360 on phone: ~470px menu + ~560px always-open filters.
- [clutter / medium] Nine always-open filters; "From/To date" unclear. → search + status chips visible; rest behind "Filters".
- [confusing / medium] Sort = two selects ("Last name" + "Ascending/Descending"); "Newest" + "Ascending" = oldest first (records.html:182-206).
- [confusing / medium] Chip "Registered" maps to `verified` (records.html:247-248); Buyers call it "Approved", rows "Verified", Reports "registered". Glossary: Verified.
- [visual / medium] Solid red Delete on every row is the loudest element (records.html:410).
- [bug / low] Created "-" on every row of Farmers, Movers, Buyers (records.html:399-404, 419-425, 446-452).
- [missing / low] Phone hidden by default (records.html:366).
- [confusing / low] "Search records..." doesn't say what it searches (records.html:180).

## 3. Movers list (records.html)
- [confusing / high] Each row is a Vehicle: "Bautista, Juan" three times; Mover name "Bautista Hauling" nowhere; column "Driver" holds the Mover Manager; sort says "Owner name" (records.html:188, 370).
- [layout-phone / high] Stage select + Save (only action) off-screen at 390px.
- [confusing / medium] Vehicle condition labelled "Stage"/"Health stage" Pending/Healthy/Maintenance/Disabled (records.html:189, 374); Mover Manager verification not shown.
- [missing / medium] Rows link nowhere; no Mover page (Payout number, Strikes, verification); Vehicle "-" on every row.
- [confusing / low] Per-row select + Save, little feedback (records.html:427-437).
- [layout-phone / low] Full-width Min/Max capacity boxes add ~140px.

## 4. Bulk Buyers list (records.html)
- [confusing / medium] "Bulk Buyers"/"Bulk Buyer"/"Bulk buyer name" under `/businesses/`; Glossary: Buyer, avoid "Bulk buyer" (permissions.py:17, services.py:32, records.html:193, 379).
- [confusing / medium] Chips Pending/Approved/Rejected vs rows "Verified" (records.html:330 vs :454).
- [layout-phone / high] At 390px only Bulk Buyer and Owner visible.
- [missing / medium] Names not links (records.html:443): no Strikes, Unpaid block, address, phone.
- [bug / low] Registration and Created "-" on every row.

## 5. Users
- [missing / medium] No list of all Accounts; finding a phone means three pages.

## 6. Verification Requests (verification_requests.html)
- [confusing / medium] Title "Verification Requests", empty text "No code requests found." (lines 3, 92). Glossary: Code Request.
- [confusing / medium] Status filter defaults to "All" (verification_views.py:50), not the pending ones the badge counts.
- [layout-phone / high] 8 columns; Purpose, Status, Code expiry, Approve/Reject off-screen.
- [confusing / medium] Approve/Reject/"Rejection reason" on every row (lines 80-82); can approve without opening the Account/documents. → act from detail page.
- [visual / medium] Filter bar unlike record lists (lines 28-53).
- [clutter / low] Purpose "Account verification" on every non-Farmer row (line 71).
- [bug / low] JS off: second submit "Apply filters" (line 52).
- [visual / low] Banner mixes case: "farmer", "bulk buyer", "Mover Manager" (line 23).

## 7. Audit Logs (records.html)
- [bug / medium] Empty message "No audit_logs match your search." (records.html:470).
- [confusing / medium] "Target table"/"Action" free text; raw `ORDER_TERMS`, no id/link (services.py:532). → dropdowns, plain names, links.
- [confusing / low] "Newest" + "Descending" redundant.
- [confusing / low] Log empty in seeded app though Rate Card says every change is logged; check logging.
- [layout-phone / medium] 760px minimum width.

## 8. Reports (reports.html)
- [bug / high] "Mover vehicles 3" over all-zero breakdown: `current_health_status__in=[0, None]` never matches NULL (views.py:393); same pattern for Farmers (views.py:381).
- [missing / high] Only Account counts; nothing on open Problems, overdue Payments, failed Payouts, waiting Payout number changes, flagged Payments.
- [confusing / medium] "Back to dashboard" goes to Farmers list (reports.html:96).
- [confusing / medium] "Message reports" only a button here (reports.html:95); not in menu, no badge.
- [confusing / medium] Recent audit activity shows raw action type and table (reports.html:152-153).
- [clutter / low] Zero rows and filler; stat cards don't link.

## 9. Rate Card (rate_card.html)
- [layout-phone / high] ~613px wide at 390px.
- [clutter / medium] Two help paragraphs incl. "(OpenStreetMap via OpenRouteService)" and repo path `docs/adr/0004-...md` (lines 6-7). → one-line formula.
- [visual / medium] Unstyled inputs, table, button.
- [confusing / medium] Bands show only "Up to (kg)", no lower bound, no example fee.
- [confusing / medium] Delete is a checkbox applied on Save, no confirmation; one Save for edits, deletions, new band (lines 18, 24-31).
- [bug / medium] Flash messages twice (line 5).
- [missing / low] No last-changed by/when.
- [confusing / low] Menu "Rate Card" vs title "Delivery Fee Rate Card".

## 10. Payout Numbers (payout_numbers.html)
- [clutter / medium] 60-word intro above a usually empty queue (line 6). → "call before approving" next to Approve.
- [missing / medium] Phone to call not shown; Account not linked (line 13).
- [visual / medium] Unstyled tables; empty headers run together.
- [confusing / medium] Approve unconfirmed though it changes where money goes; Reject without reason fails after submit (lines 21-23).
- [layout-phone / medium] Decision cell and 6-column table will overflow.
- [missing / low] Recent decisions: no date, username only.
- [confusing / low] Menu "Payout Numbers" vs title "Payout number changes".

## 11. Payouts (payouts.html)
- [layout-phone / high] ~511px wide at 390px; failure reason wraps to 5 lines.
- [visual / high] Four unstyled tables; empty ones show header line + "None.".
- [confusing / medium] Intro mentions only "the Farmer's Payout"; first row is a Mover Delivery Fee Payout (line 6).
- [clutter / medium] "Payments for Staff to sort out" here and on Marketplace Orders; actionable only there.
- [confusing / medium] Order numbers not links (lines 15, 34, 46, 58); recipients as usernames.
- [missing / low] Needs attention doesn't show the GCash number a Retry sends to; Retry unconfirmed.
- [confusing / low] "Failed on the Fake GCash page." repeats Failed; "₱16000.00" no separator.
- [clutter / low] Empty sections still show heading, header row, "None.".
- [bug / medium] Flash messages twice (line 5).

## 12. Marketplace Orders (marketplace_orders.html)
- [clutter / high] ~845 words, mostly explanation (lines 9-10 ~150 words, 34, 56-57, 67, 81, 94, 106, 125). → one line per heading + one collapsible "How this works".
- [confusing / high] Hand-typed Order number forms: Cancel (lines 58-64) and No-show (lines 107-111); confirmation doesn't name the Order; both exist on Order detail.
- [layout-phone / high] ~700px wide; Reported problems has 10 columns with a form in one cell.
- [visual / high] Unstyled tables; destructive buttons look ordinary.
- [confusing / medium] Called "Marketplace Orders" but not the list; list behind "Browse all Marketplace Orders →" (line 6).
- [confusing / medium] Developer wording: "v3 makes no refunds…", "Xendit dashboard", "It is audited" (line 67).
- [confusing / medium] Full settle form inside a table cell (settle_problem_form.html:1-8).
- [confusing / medium] "Who asked" pre-filled "The Farmer asked" (line 60).
- [missing / medium] Buyer Strikes don't link to the Buyer or mark Unpaid blocks; lifting only on Order detail.
- [confusing / low] Mover Strike Order numbers not links, Buyer Strike ones are (lines 117, 141).
- [bug / medium] Flash messages twice (line 5).

### 12b. All Marketplace Orders (marketplace_order_list.html; template only)
- [clutter / low] "(v3)" in intro (line 6).
- [visual / medium] Unstyled toolbar; "Apply filters" vs "Search" elsewhere.
- [layout-phone / medium] 9 columns overflow.

## 13. Order detail (marketplace_order_detail.html)
- [confusing / high] Explanations come after their buttons (lines 34-38, 55-61).
- [visual / high] Close as Unpaid and Cancel order stacked with no heading or warning style.
- [confusing / medium] "Who asked" pre-filled "The Farmer asked" (line 56).
- [confusing / medium] "Carried by: A Mover delivers · demo_mover" (line 15) vs "Bautista Hauling".
- [confusing / medium] "demo_buyer2 (#3)": username + id; no name, Business, phone, link (lines 13-14).
- [missing / medium] Unchosen Accepted Order doesn't say how long it's been open or whether the Buyer was offered a choice.
- [missing / low] Status is run-on text; no badge or "what happens next" (line 11).
- [visual / low] "Dec. 18, 2026" (line 19) vs "2026-12-16 11:43".
- [clutter / low] Empty Money tables show headers; "Order" heading repeats title.
- [layout-phone / medium] Labels wrap; cancel row breaks; Mover table squeezed.
- [confusing / low] "Released -" and "Trip #6" unexplained/unlinked.
- [bug / medium] Flash messages twice (line 5).

## 14. Fake GCash payouts (payments/templates/payments/fake_gcash_payouts.html; dev only)
- [missing / low] No page title; no link back to Payouts.
- [confusing / low] "fth-payout-4-1" vs "#4"; failure reason not shown.
- [layout-phone / low] Payout ID wraps to 3 lines.
- [visual / low] Looks different from (better than) the real Payouts page.

## Across the dashboard
- [layout-phone / high] 11-link menu takes ~470px at the top of every phone page (base.html:27-33); "Sign out" is the first button. → top bar with menu, or bottom tabs for work queues.
- [layout-phone / high] Every table wider than a phone. → rows as cards on phones.
- [visual / high] Three styles: lists/Reports styled inline, Verification half-styled, the rest raw defaults (base.html:23 styles only buttons). → table/form/badge styles in base.
- [missing / high] No "needs attention" home; only Code Requests has a badge (base.html:53).
- [bug / medium] Flash messages twice on 5 pages: base.html:86-90 plus line 5 of rate_card, payouts, payout_numbers, marketplace_orders, marketplace_order_detail.
- [confusing / medium] Glossary drift: "Bulk Buyers", "Verification Requests", "Stage", Registered/Approved/Verified, "Marketplace Orders".
- [confusing / medium] Menu heading "DASHBOARD FEATURES" (base.html:45), bare "FTH". → group by job (Accounts / Orders / Money).
- [confusing / medium] People named four ways, rarely links.
- [clutter / medium] ~1,400 words of policy text across Marketplace Orders, Payouts, Payout Numbers, Rate Card: the main "too much text".
- [visual / medium] Destructive actions don't stand out; "Sign out" most prominent.
- [visual / medium] Inconsistent dates, amounts, empty states.
- [confusing / low] Filters work four ways.
- [missing / low] Header doesn't show who's signed in.
