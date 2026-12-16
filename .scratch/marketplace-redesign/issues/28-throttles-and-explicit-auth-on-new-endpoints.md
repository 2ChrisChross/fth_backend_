# 28: Throttles and explicit authentication on the new endpoints

**What to build:** Close the access-control gaps the 2026-12-16 review found in new endpoints. The project rules are: "public endpoints that check credentials or codes are throttled", "throttle both slot and claim" for uploads, and "every new view sets `authentication_classes` and `permission_classes`".
- The payment gateway's webhook is open to anyone, checks a token, and has no throttle.
- The arrival-photo endpoints (`photo-slot/` and `arrived/`, for both Movers and Farmers) have no throttle.
- The Payout-number and own-Payouts views set no authentication classes themselves and rely on the route to supply them. If a future route mounts them without that, DRF's default authentication applies. The Farmer profile view has the same pattern.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The webhook has its own throttle scope, with a rate high enough for the gateway's retries; a wrong token is still rejected.
- [ ] `photo-slot/` and `arrived/` are throttled for Movers and Farmers.
- [ ] The Payout-number, own-Payouts and Farmer profile views declare their authentication and permission classes themselves.
- [ ] Tests show each throttled endpoint returning 429 past its rate.

## Comments
