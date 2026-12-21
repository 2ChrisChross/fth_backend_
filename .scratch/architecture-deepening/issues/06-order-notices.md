# 06: One list of who gets told what (candidate F)

**Source:** Architecture review of 2026-12-21 (candidate F), decisions Q33–Q37 in `../spec.md`.

**Status:** ready-for-agent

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

- [ ] Notice table; callers name events only
- [ ] Seven new SMS kinds with the agreed defaults (data migration if defaults are stored)
- [ ] In-app wording in the catalogue
- [ ] Events carry their details
- [ ] Exhaustive table test
- [ ] Docs: SMS guide, ADMIN_GUIDE (new texts), API_GUIDE (notification kinds), farmers/MOBILE_API_CHANGELOG.md, ARCHITECTURE §20 item 7, docs/CHANGELOG.md

## Comments
