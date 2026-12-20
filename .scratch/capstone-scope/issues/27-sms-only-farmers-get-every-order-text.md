# 27: SMS-only Farmers get every Order text that concerns them

**Source:** Grilling Q5 (owner, 2026-12-20)

**What to build:** An SMS-only Account (Staff-registered, ticket 19) gets by default every Order notification that concerns its Farmer: proposed, withdrawn, cancelled, picked up, completed, and payout sent (plus any new kind added for Farmers later, such as ticket 28's). Farmers with the app keep today's two defaults. The SMS setting stays editable. Each text fits 160 characters (catalogue test).

**Blocked by:** None (can start immediately)

**Status:** resolved (branch cap-27-28-farmer-texts-and-shared-pickup)

- [x] SMS-only defaults cover every Farmer Order notification
- [x] App Farmers' defaults unchanged
- [x] Tests: an SMS-only Farmer is texted on withdraw, cancel, pickup and completion; an app Farmer is not
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- 2026-12-20 (agent): Built. Defaults are now kept per role (`SmsKind.defaults` in `shared/sms_notifications.py`); an SMS-only Account's defaults are every kind its role may have texted, so a kind added for Farmers later (ticket 28's `order.shared_pickup_suggested`) is on for them with no data change (their `kinds` stays null). Farmers had no `order.picked_up` notification at all, so the Farmer now gets one in the app when a Mover marks the Order Picked Up (not when the Farmer marked it); app Farmers have it off by SMS. `delivery.chosen` was already a Farmer kind and is included.
- Decision (no one to ask): the kinds covered are those the ticket lists plus `delivery.chosen`. Other Farmer notifications with no SMS text yet (`order.lapsed`, `order.problem`, `order.problem_settled`, `order.unpaid`, `delivery.released`, `delivery.unchosen`, `preorder.short`) are still not texted; noted in ARCHITECTURE §20 for a later ticket.
- `payout.sent` was already on for every Farmer; it fires when the gateway confirms the Payout, so the test covers it through the existing SMS tests rather than the completion flow.
