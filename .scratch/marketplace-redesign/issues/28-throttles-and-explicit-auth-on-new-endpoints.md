# 28: Throttles and explicit authentication on the new endpoints

**What to build:** Close the access-control gaps the 2026-12-16 review found in new endpoints. The project rules are: "public endpoints that check credentials or codes are throttled", "throttle both slot and claim" for uploads, and "every new view sets `authentication_classes` and `permission_classes`".
- The payment gateway's webhook is open to anyone, checks a token, and has no throttle.
- The arrival-photo endpoints (`photo-slot/` and `arrived/`, for both Movers and Farmers) have no throttle.
- The Payout-number and own-Payouts views set no authentication classes themselves and rely on the route to supply them. If a future route mounts them without that, DRF's default authentication applies. The Farmer profile view has the same pattern.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] The webhook has its own throttle scope, with a rate high enough for the gateway's retries; a wrong token is still rejected.
- [x] `photo-slot/` and `arrived/` are throttled for Movers and Farmers.
- [x] The Payout-number, own-Payouts and Farmer profile views declare their authentication and permission classes themselves.
- [x] Tests show each throttled endpoint returning 429 past its rate.

## Comments

- 2026-12-17 (implementer, branch `ticket-28`): Done.
  - Webhook: `PaymentWebhookIPThrottle` (`payment_webhook_ip`, 600/minute per IP, `THROTTLE_PAYMENT_WEBHOOK_IP`). Xendit sends from a few addresses, so the rate sits well above its callback and retry volume. Wrong-token requests count, and still get 401.
  - `photo-slot/` and `arrived/` for Movers and Farmers share `ArrivalPhotoThrottle` (`arrival_photo`, 120/hour per user, `THROTTLE_ARRIVAL_PHOTO`).
  - Explicit classes: one subclass per role (`FarmerPayoutNumberView`/`MoverPayoutNumberView`, `FarmerPayoutsView`/`MoverPayoutsView`). The routes no longer pass `authentication_classes`. The shared bases set `authentication_classes = []`, so mounted bare they refuse everyone.
  - "Farmer profile view": `farmers.views.farmer_profile` already declared `FarmerJWTAuthentication` and `IsAuthenticated`. The view with this pattern was the shared `ProfileView` (Buyer and Mover `me/`), so I split that into `BuyerProfileView`/`MoverProfileView`.
  - Not done, same pattern, outside this ticket: `LogoutView` (Buyer/Mover `logout/`), and the conversation and notification views mounted by `conversation_patterns`/`notification_patterns`. These still take their authentication from the route.

- 2026-12-17 (Claude): Resolved. Merged into `marketplace-v3` (tip `86a5c28`); 534 tests and 25 portal JS tests pass there.
