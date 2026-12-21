# 06: One list of who gets told what (candidate F)

**Source:** Architecture review of 2026-12-21 (candidate F), decisions Q33–Q37 in `../spec.md`.

**Status:** resolved (branch arch-06-order-notices)

**Blocked by:** 03 (the lifecycle names the events)

## Problem

33 `notify_order(...)` and about 20 `notify(...)` calls compose English inline across 10+ modules; SMS is a second table (`shared/sms_notifications.py` `SMS_KINDS`, `shared/sms_catalogue.py`, `message_values`) that re-reads the Order after commit through `shared → businesses` imports. Seven Order events have no SMS kind (ARCHITECTURE §20 item 7), so SMS-only Farmers are never texted them.

## What to build

- One table of Order notices: for each event, who is told, the in-app wording, the SMS message and its values, and the default (Q33). Push keeps reusing the in-app text (ADR 0010).
- SMS for the seven missing events (Q34):

  | Event | Told by text |
  |---|---|
  | Order lapsed | Farmer, Buyer |
  | Problem reported | Farmer, Mover |
  | Problem settled | Farmer, Buyer, Mover |
  | Closed as Unpaid | Farmer, Buyer, Mover |
  | Delivery given back | Farmer, Buyer |
  | No Mover chose the Delivery | Buyer, Farmer |
  | Preorder short | Buyer, Farmer |

  Defaults: SMS-only Accounts get all (existing rule); app users off, **except "No Mover chose the Delivery" on by default for Buyers**.
- In-app wording moves into the message catalogue, English only for now (Q35; ADR 0008).
- The event hands over its details (who, amounts, Farm, Pickup Date); no re-reading the Order after commit; `shared` stops importing `businesses` for this (Q36).
- Each new SMS message fits one SMS and gets reply/notice entries in the SMS guide.

## Tests (Q37)

- One exhaustive table test: every event has wording for every party it names, in-app and SMS; every SMS fits 160 GSM characters with long realistic names; every event the lifecycle can raise is in the table.
- A few end-to-end tests that an event reaches the in-app, SMS (fake port) and push (fake) channels.

## Checklist

- [x] Notice table; callers name events only
- [x] Seven new SMS kinds with the agreed defaults (data migration if defaults are stored)
- [x] In-app wording in the catalogue
- [x] Events carry their details
- [x] Exhaustive table test
- [x] Docs: SMS guide, ADMIN_GUIDE (new texts), API_GUIDE (notification kinds), farmers/MOBILE_API_CHANGELOG.md, ARCHITECTURE §20 item 7, docs/CHANGELOG.md

## Comments

### 2026-12-22 — built (branch arch-06-order-notices)

Built as specified. `businesses/order_notices.py` holds the table
(`EVENTS`, 27 `OrderEvent`s; per party a `Notice(kind, text, name)`), and
`tell(event, terms, buyer=, farmer=, mover=, **facts)` is the only way the
Order code tells anyone: order_flow, payment_window, problems, ratings,
ratings_due, movers/releases, movers/open_deliveries, farmers/shared_pickup.
Decisions:

- **Where things live.** The table is in `businesses` (it needs the Order's
  names and totals); its in-app wording is `shared/sms_catalogue.IN_APP`
  (`notice.<event>.<party>.title/.body`, `notice.part.*`), rendered by
  `render_in_app()` (never cut, keeps ₱). Defaults stay in `SMS_KINDS`, the
  SMS Setting's own list; the table test checks the two agree.
- **Handing the Text over.** `notify(..., text=(id, values))` keeps the
  Text on the in-memory notification for the after-commit channels (not
  stored, so the API's `data` and push data are unchanged). Values are
  worked out at the event from the locked `terms` plus the facts handed
  over (`strike`, `was_picked_up`, `old_fee`, `released_mover`,
  `mover_company`, `pool`, `rate_by`, `pay_by`, `short`, `farmer_carried`,
  `carrier`). `order_values` moved to `order_notices` for the SMS Command
  replies (`farmers/sms_commands.py`, `farmers/sms_ratings.py`: import lines
  only). `shared/sms_notifications.py` imports nothing from `businesses`.
- **Variants are separate events or parts:** Problem settled at an amount
  and at nothing are two events (different words for everyone); smaller
  differences (to pay once arrived/collected, a decline reason, the Staff
  Strike sentence, "and no Delivery Fee is paid", since the Pickup Date /
  the switch, problem words, Payout lines) are `notice.part.*` pieces. The
  Strike module's `strike_notice()` still writes its own sentences.
- **Scope of "about an Order":** the v3 lifecycle, the payment window,
  Problems, Delivery chosen/given back/unchosen, the no-show Strike
  (`strike.recorded`, keeps `data` `{strike_id, order_id}`), the shared
  pickup nudge and the two Ratings notices. The v1/v2 notices
  (`order.placed`, `delivery.assigned`, v1/v2 `order.cancelled`,
  `trip.*`), Payout, Strike Review, Rating moderation and crop type notices
  are not Order events and are unchanged.
- **New Texts.** Seven kinds, 16 catalogue messages (per-party wording):
  `order.lapsed`/`_farmer`, `order.problem`, `order.problem_settled`/`_free`/
  `_farmer`/`_mover`/`_no_payout`, `order.unpaid`/`_no_payout`,
  `delivery.released`, `delivery.unchosen`/`_farmer`/`_pickup`,
  `preorder.short`/`_buyer`.
- **Not in the spec, chosen closest to its intent:**
  - *Switched to Buyer Pickup* shares the kind `delivery.unchosen`, so it
    is texted to the Farmer (`delivery.unchosen_pickup`, "Reply PICKED 12
    when they do"), so an SMS-only Farmer learns the Buyer will come; the
    Buyer chose it in the app and is not texted it (otherwise every app
    Buyer, on by default, would get a text for their own tap).
  - *Preorder short* names the Buyer, who had no notice before: each short
    Preorder's Buyer now also gets an in-app `preorder.short` (`data`
    `{order_id, version: 3}`, title "Order #12: the harvest is short of
    your Preorder"). The Farmer's stays one notice for the Crop.
  - The no-Mover Text to the Buyer says to answer *in the app* (Buyers have
    no SMS Commands) and leaves out the fee amount to fit one Text.
  - Payment reminder/overdue and the no-show Strike stay in-app only (not
    among the seven).
- **No migration:** SMS defaults are not stored (`kinds` null = the role's
  defaults), so Buyers who never chose get `delivery.unchosen`; an Account
  that saved its own `kinds` keeps its choice (as for the ticket 43/48
  kinds). Noted in ARCHITECTURE §20 item 7.
- **Import layers:** `order_notices` sits just above `order_core` in
  `test_import_order.LAYERS` (the Ratings raise events and the gate asks
  the Ratings), so it takes `pay_by` as a fact instead of importing the
  Order policy.
- **Tests:** `businesses/test_order_notices.py`: the table tests (in-app
  wording for every party; every Text fits 160 with `LONG_VALUES` and ends
  as written; texted kinds = `SMS_KINDS` roles; the seven and their
  defaults; every `OrderEvent` named by the Order code is in the table and
  back; no `notify(` in the Order code; `shared/sms_notifications` imports
  no `businesses`) and four end-to-end tests (closed Unpaid to the inbox,
  SMS and push; no Mover chose texted to an app Buyer by default; a Text
  keeps the values of the moment; a lapse texts only the SMS-only Farmer).
  `shared/test_sms_only_texts.FARMER_KINDS` gains the seven kinds. Every
  notification and Text the whole suite produced before was compared with
  after (numbers normalised): see the verification below.

