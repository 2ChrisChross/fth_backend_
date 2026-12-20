# 38: Server setup and data fixes the owner does

**Source:** Frontend team request A1, A2, A4, A5 (2026-12-20)

**What to build:** Not code: steps on Render, Xendit, Firebase and the Staff dashboard. (1) Xendit: put the secret key and webhook token on Render, and register the webhook URL in Xendit, so GCash payments and payouts can be tested. (2) Set `PAYMENT_RETURN_URL` so Buyers come back to the app after paying (the API guide's open question). (3) Fix the two addresses the frontend team named (a Farm address missing its pin; a residence address whose GPS is a place name instead of a pin) in Django admin; the exact rows are in the team's note, kept out of this public repo. (4) Review the waiting Farmer, Buyer and Mover accounts. (5) For ticket 35 later: create a Firebase project and put its service-account key on Render.

**Blocked by:** None

**Status:** ready-for-human

- [ ] Xendit keys, webhook token and webhook URL. The URL goes in **Payout → Payouts v2** now, and in **Payments API → Payment Status** and **Payment Request Status** once ticket 42 is built (the account has no e-wallet row). Fake GCash (`PAYMENTS_GATEWAY=fake`) runs only with `DEBUG` on, so it cannot be used on Render: until ticket 42 is built, test payments on a local demo.
- [ ] PAYMENT_RETURN_URL
- [ ] The two address fixes
- [ ] Waiting accounts reviewed
- [ ] After deploying ticket 30: run `python manage.py repair_calendar_pickup_addresses --dry-run`, then `--apply`, once on Render (Shell)
- [ ] Grant a Staff member `businesses.moderate_ratings` (ticket 39), or no Rating comment is shown to anyone but its writer
- [ ] Grant `api.test_sms` to whoever tests SMS on the Render server (ticket 29)
- [ ] Firebase project (ticket 35): add the apps, upload an APNs key for iOS, generate a service-account key; put it on Render as `FCM_SERVICE_ACCOUNT_JSON` (web service and the Order deadlines cron job); `cryptography` is already in requirements.txt

## Comments
