# 42: GCash payments through Xendit's Payments API

**Source:** Owner, setting up Xendit (ticket 38), 2026-12-20. The account's Webhooks page lists only the newer products: Payments API (Payment Token Status, Payment Request Status, Payment Status, Payment Verified), Payment Session, Payment Links, Payouts v2, Payouts v3 and others. It has **no e-wallet row**, and nothing in Developers settings mentions e-wallets. So the older e-wallet API the server uses (`POST /ewallets/charges`, `ewallet.capture` webhooks) is not available to this account, and Buyers cannot pay with GCash on Render.

**What to build:** Start a GCash Payment through the Payments API instead, and accept its webhooks. Nothing else changes: the Payment, the Order and the Payouts behave exactly as now.

- **Starting a Payment** (`payments/xendit.py`, `create_gcash_charge`): `POST /v3/payment_requests` with `reference_id` (the Payment's reference, as now, and also the idempotency key), `type: PAY`, `country: PH`, `currency: PHP`, `request_amount`, `capture_method: AUTOMATIC`, `channel_code: GCASH`, and `channel_properties` with the success and failure return URLs. The response is `REQUIRES_ACTION` with a redirect action: its URL is the checkout page. The `payment_request_id` is the gateway reference.
- **Webhooks** (`parse_charge_event`): accept `payment.capture` (paid), `payment.failure` (failed) and `payment_request.expiry` (expired, as a failure), matched by `reference_id` (or by `payment_request_id`), with the captured amount checked as now. The token check (`x-callback-token`) is unchanged.
- **Keep** the e-wallet parsing only if it costs nothing; no account can reach it any more.
- **Payouts are unchanged:** they already use Payouts v2, which the account has.
- **Fake GCash** (`PAYMENTS_GATEWAY=fake`) is unchanged.

**Check against Xendit, not only the docs:** the docs' sample payloads use placeholder values. Before closing, send one test payment in Xendit test mode and compare the real webhook with the parser: the field names of the amount, the reference and the status. The ticket stays open until that check is done.

**Owner's dashboard step that follows** (ticket 38): put `https://<host>/api/payments/xendit/webhook/` in **Payments API → Payment Status** (and **Payment Request Status**, for expiries) as well as **Payout → Payouts v2**.

**Blocked by:** none (the live check needs the owner's test key on Render or locally).

**Status:** ready-for-agent

- [ ] `create_gcash_charge` uses `POST /v3/payment_requests` and returns the redirect URL and the payment request id
- [ ] Webhooks: `payment.capture`, `payment.failure`, `payment_request.expiry` change the Payment as today's success and failure do; a repeat is ignored; a wrong amount is refused as now
- [ ] Tests over HTTP at the webhook and at `pay/`, with Xendit replaced at the HTTP edge as today
- [ ] One real test-mode payment checked against the parser
- [ ] Docs in the same change: ADR 0002 amendment, docs/ARCHITECTURE.md (Payments), API_GUIDE.md if anything visible changes, docs/CHANGELOG.md, ticket 38's webhook rows

Sources (checked 2026-12-20): [How Payments API work](https://docs.xendit.co/docs/how-payments-api-work), [Pay (one-off payment)](https://docs.xendit.co/docs/pay-one-off-payment), [Payments API webhooks](https://docs.xendit.co/docs/payments-api-webhooks), [Payment webhook notification](https://docs.xendit.co/apidocs/payment-webhook-notification).

## Comments
