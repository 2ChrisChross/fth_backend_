# 20: Choose an SMS provider

**Paper:** Delimitation 2

**What to build:** The owner chooses a Philippine SMS provider that supports both sending and receiving (an inbound long number or a shortcode with a webhook), and sets up the account: sender name registration where required, pricing per text, a test number, and the inbound webhook pointing at `/api/sms/inbound/`. Compare at least two providers on inbound support, price per text in and out, sender name rules and API. Record the choice and costs here, then add the credentials to Render.

**Blocked by:** None (can start immediately)

**Status:** ready-for-human

- [ ] At least two providers compared (inbound support, price, sender name, API)
- [ ] Account created; test sending and receiving work in the provider's console
- [ ] Monthly cost estimate for the pilot
- [ ] Credentials set on Render (never in the repo)

## Comments

- 2026-12-20 (lead): Research is in `sms-providers.md` beside this folder's spec (sources checked 2026-12-20). Its suggestion is engageSPARK's Philippine 2-way number at USD 0.02 per text each way, plus USD 50 a month for a shared number or USD 250 a month for a dedicated one. Fallbacks are m360 and Twilio. On a shared number, a farmer's first text must start with our keyword, so the SMS parser (ticket 16) accepts an optional leading keyword (`SMS_KEYWORD`, default `FTH`). The owner decides: provider, shared or dedicated number, and who pays.
