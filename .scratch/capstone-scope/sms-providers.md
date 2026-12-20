# SMS providers for two-way farmer SMS (ticket 20)

Research for `.scratch/capstone-scope/issues/20-choose-an-sms-provider.md`. All pages checked 2026-12-20 with web search and fetch. Prices are as published on that date. Where a provider's page loads only with JavaScript or refused the fetch, this file says so. "Not published" means I found no primary source for the fact.

## Answer

**For the pilot, use engageSPARK's Philippine 2-way number.** It is the only provider whose own pages publish all of these:

- a Philippine inbound number: 8 digits, starting 22585, toll-free for the person texting it
- network support: Globe, TM, Smart, Sun and TnT
- forwarding of incoming texts to our URL, where the body of our HTTP response is sent back to the farmer as the reply
- a flat price: USD 0.02 per text sent and USD 0.02 per text received. A shared number costs USD 50 a month with one keyword. A dedicated number costs USD 250 a month.

Before you choose between the shared and the dedicated number, note how the shared one routes texts. A farmer's text reaches us only if it starts with our keyword, or if we texted that farmer in the last 24 hours. So on a shared number, `LIST tomato 100 45` sent cold would need a keyword in front of it, such as `FTH LIST tomato 100 45`. A dedicated number removes that limit.

Fallbacks, in order:

1. **m360**, a Globe affiliate. It publishes two-way messaging through numeric sender IDs or access codes, and a "shared access code" in every plan from ₱299 a month. Its per-text rate, inbound handling and API callback are not published. You must go through sales, and there is a lock-in.
2. **Twilio**. Philippine long codes with inbound texts are documented, but they are about 10× dearer (USD 0.241 out, USD 0.024 in, USD 142 a month for the number). Buying one needs DTI or SEC papers, or a Philippine ID and a local address.

Semaphore, Movider, PhilSMS and Plivo publish no inbound SMS for the Philippines, so they cannot serve Objective 2. For development and the panel demo only, an Android phone with a local SIM and the open-source SMSGate app can deliver signed webhooks for free. It is not a production route (see the notes).

## Comparison

Currencies are as each page states them: "$" is assumed USD. ₱ is PHP.

| Provider | Inbound for PH numbers | Outbound price | Inbound price | Number / shortcode cost | Sender name rules | Signup requirements |
|---|---|---|---|---|---|---|
| **engageSPARK** | **Yes.** Toll-free 8-digit 22585… number, shared or dedicated. Forwards to our webhook; our HTTP response is sent as the reply. Globe, TM, Smart, Sun, TnT listed; DITO not mentioned | $0.02/text sent from the 2-way number | $0.02/text received; free for the farmer (Smart users need ≥ ₱1 load) | Shared: $50/mo incl. 1 keyword, +$20 per extra keyword. Dedicated: $250/mo. Setup: not published. Ready in up to 48 h | Not published for the 2-way number (recipient sees the number itself) | Sign up, then contact support. Documents: not published |
| **m360** (Globe affiliate) | Yes per FAQ: two-way through a numeric sender ID or an access code. Replies visible in the platform. API "receives inbound messages" (from an m360 article, not the API reference) | Not published (consumable wallet) | Not published. Auto-replies are charged as outbound | Plans from ₱299/mo (₱450 credit, 1 sender ID). All plans list an "allocated shared access code". Lock-in: early cancellation charges 100% of the remaining amount | Alphanumeric sender IDs are one-way only; numeric ones can be two-way. Approval needed; time not published | Contact-us form, then an account manager is assigned. Documents: not published |
| **Twilio** | **Yes.** Domestic long codes support inbound (MO). Two-way: yes. Short codes not offered | $0.241/segment | $0.024/segment | "Clean Mobile Numbers" $142.00/mo | Alphanumeric IDs must be pre-registered (about 2 weeks). URLs only from a registered alphanumeric ID, not from long codes. P2P-looking content is filtered | Number needs a Philippine government ID and a local address (individual), or DTI or SEC certificate plus mayor's permit (business) |
| **Infobip** | Yes in principle. 2-way in PH via short codes and virtual long numbers (VLN). Inbound "Forward to HTTP" per number | Not published (pricing page refused the fetch) | Not published | One-time + monthly fee shown only inside the buy-number flow | Registration with Smart, Globe and DITO through an LOA. DITO: ≤ 11 alphanumeric chars, no numeric senders | Local sender: SEC GIS and AOI (corporation), DTI certificate and ID (sole proprietor), or CDA (cooperative) |
| **Vonage** | Uncertain. PH mobile numbers "on request", 1–3 business days, "local messaging within the Philippines only". A second copy of the same table says A2P is blocked by Globe for Globe subscribers | Not published (pricing page refused the fetch) | Not published | Not published | Not published | Not published |
| **Globe Labs** | Yes for its app short codes (2158xxxx): POST to the app's Notify URI. Each subscriber must opt in (text INFO, then reply YES) before we can message them | Not published ("standard SMS API rates"); 400-series errors deduct 0.50 | Not published | Short code comes with the app; cost not published | Not published | Developer account; current requirements not published (portal is JavaScript-only) |
| **Telerivet** | Yes: a shortcode, a virtual number, or its Android gateway with a local SIM. Webhook API for new messages | Plan-based: free (50 msgs/day); Starter $49/mo (5,000 msgs). SIM network charges extra on the Android route | Counts toward plan | PH virtual number or shortcode price not published. Two-way access codes through RUSH (Globe affiliate) need a domestic Philippine company | Alphanumeric IDs must be registered with the networks | Free plan sign-up. The RUSH route needs a PH company |
| **SMSGate** (Android app, open source) | Yes, through the phone's own SIM: `sms:received` webhook signed with HMAC-SHA256 | SIM's own rates (not checked) | SIM's own rates | Free, Apache-2.0 | Sends from the SIM's mobile number | None from the app. The SIM must be registered to a person (RA 11934) |
| **Semaphore** | **No.** Docs, FAQ and home page describe sending only. Numeric sender IDs are not allowed | ₱0.56/credit (home: "ex. VAT"; FAQ: "inclusive of VAT") | — | — | ≤ 11 alphanumeric chars; approval up to 5 business days; must be a business use | Email, company name, reason. Non-business accounts may be rejected |
| **Movider** | **Not published.** PH page and webhooks cover sending and delivery reports only. SMPP mentions "reception" but no inbound (MO) texts | $0.0180–$0.0210/SMS (PH page shows both) | — | — | Free sender name | Free trial; requirements not published |
| **PhilSMS** | **Not published.** The API "send and receive" claim has no inbound endpoint or webhook | Not published | — | — | Phone number or ≤ 11 alphanumeric chars | Free account |
| **Plivo** | **No.** "Two-Way SMS: Not supported"; inbound on PH local numbers not supported | $0.1733–$0.2133/SMS by carrier | — | — | Alphanumeric only, pre-registered (7–15 business days, charged) | — |
| **iTexMo** | Could not verify. Site returned no content; no primary docs found | — | — | — | — | — |
| **D7 Networks** | "Two Way SMS supported: Yes", method not published | $0.037 local / $0.19 international | Not published | Not published | Registration required | Free trial |

## Notes per provider

**engageSPARK.**
- Inbound texts arrive at a URL on our server. The body of our response is sent back to the farmer, so a `YES 4821` confirmation can be answered in the same request. The Send SMS API can also reply.
- The API uses `Authorization: Token …`. The OpenAPI page documents no webhook signature, so the inbound URL should carry a long secret path or query token, and we should check the sender number.
- Delivery receipts go to a per-send `clientPushURL`.
- The OpenAPI page warns that networks often cap texts at about 5 SMS per number per minute.
- The country pricing page shows only global "from $0.02" figures. The 2-way page is the one with PH prices. Footer © 2025; no page date.
- Shared number: an outbound text opens a 24-hour window per contact, and each text we send restarts it. If another client already holds an open window with that farmer, our text fails. The page calls this "quite rare".

**m360.**
- It is a local provider, and Globe announced m360 premium A2P inbound on the Globe network.
- The FAQ confirms two-way messaging through a numeric sender ID or an access code, and Unicode in both directions. It also says auto-replies are charged as outbound and the plan has a lock-in.
- The API reference is linked from the FAQ but did not load for me. Webhook format and auth for inbound texts: not published.

**Twilio.**
- Most mature API. Inbound webhook signed with `X-Twilio-Signature` (HMAC-SHA1 by default).
- Philippine numbers need local identity or business documents, and the address must match the number's area.
- Price: about USD 0.27 per in-and-out text pair, plus USD 142 a month for the number.

**Infobip.**
- 2-way coverage for the Philippines through short codes and VLNs was announced (undated news item).
- The buy-number docs show "Forward to HTTP" per number, with keywords.
- Prices and the trial terms for PH were not published to an anonymous visitor.
- The registration documents need SEC, DTI or CDA papers, which a student project without a registered business would not have.

**Vonage.** The support articles refused the fetch (403). The rows above come from the search-result text of those articles, which disagree with each other. Treat this one as unconfirmed.

**Globe Labs.**
- The SMS API is still listed among Globe Labs solutions (Globe newsroom, late 2025). The docs repository describes the inbound Notify URI, payloads split into parts, and STOP/STOPSVC opt-out.
- The opt-in step (subscriber texts INFO and replies YES) means each farmer must subscribe before we can text them.
- Which networks can reach the short code, and the price, were not published.

**Telerivet / SMSGate (SIM-based).**
- Cheapest way to send and receive real texts. SMSGate signs webhooks (`X-Signature`, HMAC-SHA256 of body + `X-Timestamp`) and retries for about 2 days.
- Weaknesses: the phone must stay online. The SIM is registered to one person under RA 11934. Twilio's PH guidance says P2P-looking traffic is filtered, and Telerivet's 2025 compliance post says carriers filter suspicious traffic more aggressively. Whether network terms allow A2P from a prepaid SIM was not published.
- Use it for development and the panel demo, not for the pilot.

**Semaphore.** A good outbound-only gateway. API: 120 sends per minute; texts over 160 ASCII characters split; texts starting with "TEST" are silently dropped. It cannot receive.

## Rough monthly cost for the pilot (assumption, not a quote)

Assume 50 farmers, each sending 20 texts and receiving 20 a month: 1,000 inbound and 1,000 outbound.

| Option | Estimate (USD/mo) |
|---|---|
| engageSPARK shared | 50 + 2,000 × 0.02 = **90** (+ $20 per extra keyword) |
| engageSPARK dedicated | 250 + 40 = **290** |
| Twilio | 142 + 1,000 × 0.241 + 1,000 × 0.024 = **407** |
| m360 | From ₱299/mo plus wallet use; per-text rate not published |

## Open questions for the owner

1. **Shared or dedicated number?** A shared number (about USD 90 a month in total) means every cold text must start with a keyword, so the SMS command parser (ticket 16) would need an optional leading keyword. A dedicated number (about USD 290 a month) avoids this.
2. **Can you sign up as a student project?** engageSPARK and m360 do not publish their documents rules. Telco sender registration (Infobip's LOA page) asks for SEC, DTI or CDA papers. Do you or the university have a registered entity that can own the account?
3. **Is DITO coverage needed?** engageSPARK's 2-way page lists Globe and Smart brands only.
4. **Is USD billing acceptable?** engageSPARK and Twilio bill in USD; m360 bills in PHP.
5. **Webhook security for engageSPARK.** No signature is documented. Ask support whether they sign requests or can send a fixed header. Otherwise use a secret URL token.
6. **Questions to send engageSPARK support:**
   - setup fee
   - documents needed
   - whether delivery to DITO works
   - what sender a recipient sees on the shared number
   - the inbound webhook payload fields
7. **Ask m360 sales** for its per-text rate, whether the shared access code receives inbound texts through the API, and the length of the lock-in.

## Sources (all checked 2026-12-20)

- engageSPARK, 2-way SMS in the Philippines: https://www.engagespark.com/support/2-way-sms-philippines
- engageSPARK, "How can I use your API?": https://www.engagespark.com/support/how-can-i-use-your-api
- engageSPARK OpenAPI: https://openapi.engagespark.com/
- engageSPARK PH pricing (global figures only): https://www.engagespark.com/pricing/country/ph/sms-text-voice-call-ivr/philippines
- m360 FAQ: https://www.m360.com.ph/frequently-asked-questions
- m360 pricing: https://m360.com.ph/pricing
- m360 inbound via Globe (newsroom, title only seen): https://www.globe.com.ph/about-us/newsroom/business/m360-premium-a2p-inbound-messages-via-globe-network
- Twilio PH SMS pricing ("current as of November 2026"): https://www.twilio.com/en-us/sms/pricing/ph
- Twilio PH SMS guidelines: https://www.twilio.com/en-us/guidelines/ph/sms
- Twilio PH regulatory: https://www.twilio.com/en-us/guidelines/ph/regulatory
- Twilio webhook security: https://www.twilio.com/docs/usage/webhooks/webhooks-security
- Infobip 2-way coverage news: https://www.infobip.com/news/2-way-sms-coverage-expanded-to-bangladesh-and-philippines
- Infobip PH LOA guidelines: https://www.infobip.com/docs/essentials/asia-registration/philippines-letter-of-authorization-loa-guidelines
- Infobip SMS numbers: https://www.infobip.com/docs/sms/get-started/buy-sms-numbers
- Infobip SMS pricing (403, not read): https://www.infobip.com/pricing/sms
- Vonage SMS numbers overview (403; search-result text only): https://api.support.vonage.com/hc/en-us/articles/115011451687-SMS-Numbers-Features-Overview
- Globe Labs docs repository: https://github.com/globelabs/gl-docs
- Globe Labs developer portal (JavaScript-only, no content read): https://developer.globelabs.com.ph/
- Telerivet PH: https://www.telerivet.com/product/messaging/country/PH
- Telerivet pricing: https://telerivet.com/pricing
- Telerivet PH compliance post (dated Dec 12, 2025): https://www.telerivet.com/blog/business-sms-messaging-compliance-in-the-philippines
- SMSGate webhooks: https://docs.sms-gate.app/features/webhooks/
- SMSGate home (licence): https://sms-gate.app/
- Semaphore docs: https://semaphore.co/docs
- Semaphore FAQ: https://semaphore.co/faq
- Semaphore home: https://semaphore.co/
- Movider PH: https://movider.co/philippines/
- Movider SMPP reference: https://developer.movider.co/reference/smpp-connection
- PhilSMS API docs: https://app.philsms.com/developers/documentation
- Plivo PH coverage: https://www.plivo.com/sms/coverage/ph/
- D7 Networks PH: https://d7networks.com/sms/philippines/
- iTexMo home (no content returned): https://www.itexmo.com/
