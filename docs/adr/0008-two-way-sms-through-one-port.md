# Two-way SMS through one port, with senders known by phone and changes confirmed by a texted code

Farmers on keypad phones must be able to use Farm to Home by text (the paper's Objective 2): get Order updates, post and update Listings, log expenses and answer proposals. So SMS is two-way. Every text goes in and out through one port, `shared/sms.py`, the way Payments go through `payments/gateway.py`; no other code talks to an SMS provider. `SMS_PROVIDER` chooses the provider: `fake` (development and tests) sends nothing and records every text; empty, the production default until the owner chooses a provider (capstone ticket 20), turns SMS off, which is logged and never an error. The real provider's adapter (ticket 21) is the only code that knows its API.

**A sender is identified by their phone number.** One phone belongs to at most one Account, and a text is believed to come from the Account whose phone is Verified and matches. Caller ID on SMS can be spoofed, so **every command that changes something is confirmed**: the server replies to the Account's phone with a summary and a one-time 4-digit code ("Reply YES 4821 to confirm"), valid 10 minutes, usable once, and only from that same phone. A spoofer never receives the code, because it goes to the real phone. Read-only commands (HELP, ORDERS, SUGGEST) answer at once, also only to the Account's own phone.

**Every text comes from one message catalogue** (`shared/sms_catalogue.py`), keyed by message id, one dict per language. English is the only language now; two more come later. Each Account has an SMS language (default `en`). Adding a language is adding catalogue entries only, no code change: the choice of languages comes from the catalogue, and a message a language lacks yet is sent in English. Command words (HELP, ORDERS, YES, LIST, STOCK, PRICE, OFF, ON, EXP, SUGGEST, ACCEPT, DECLINE, PICKED, SHARE, NOSHARE, RATE, MOVER, BUYER, SKIP, ALL, VERIFY) are the same in every language, so instructions and parsing never depend on the language. A text is at most 160 characters of plain ASCII, so it is one SMS in GSM 7-bit: values are made ASCII ("Peñaranda" becomes "Penaranda"), money is written "P49.00", and names and notes are cut to fit while numbers never are.

**A leading service keyword is accepted.** A shared provider number may deliver a text only if it starts with our keyword, so `FTH LIST tomato 100 45` and `LIST tomato 100 45` mean the same. The keyword is the `SMS_KEYWORD` setting (default `FTH`, any case; empty means none).

The inbound webhook (`/api/sms/inbound/`) is authenticated by a shared token compared in constant time, rate-limited, and idempotent on the provider's message id. It answers the provider the same way whoever sent the text, and an unknown number gets at most one help text a day, so nothing reveals whether a number has an Account. Every command and its outcome is in the audit log. Log lines name records by id, never phone numbers or texts.

Farmers without smartphones are registered by Staff and verify by texting `VERIFY <code>` with the Verification Code that is still mailed on paper (ADR 0001 stands).

## Considered Options

- **One-way SMS (notifications only).** Cheaper and needs no inbound number, but keypad-phone Farmers could not post Listings or answer proposals, which the paper requires.
- **Trust the sender's number without confirmation.** Simpler for the Farmer, but a spoofed number could create Listings, accept or decline Orders in someone else's name.
- **A PIN set at registration instead of a texted code.** One message fewer, but a PIN has to be remembered and reset, and a spoofer who learns it can act at any time; a texted code proves the phone itself.
- **Texts written in code per message.** Faster to start, but every new language would mean code changes in many places.

## Consequences

- Every change by SMS costs two texts out and two in (the command, the code, YES, the result). Ticket 20 weighs this in the provider's price.
- The fake provider and the Fake SMS page (`/api/sms/fake/`, DEBUG only) let the whole flow be tried without a provider.

## Amendment: a Staff SMS tester while the fake provider is on (2026-12-20, capstone ticket 29)

The provider is chosen later (ticket 20), and until then the Render server is for testing only. So that Staff can try two-way SMS there, with `DEBUG` off, the **SMS tester** (`/dashboard/sms-tester/` and its JSON endpoints) works while `SMS_PROVIDER=fake`, for Staff with `api.test_sms`, a permission no group includes. It texts the server as any phone, handled exactly like a Text to the inbound webhook (the fake provider parses it and the same `receive()` handles it), and shows the latest Texts with Confirmation Codes in full.

- **The fake provider keeps the full text** of what it sent in its own table (`FAKE_SMS_TEXTS`, a day at most), so codes show from any gunicorn worker or cron process. Only the tester and the DEBUG-only Fake SMS page read it. `SMS_MESSAGES` still never stores a code, and log lines still never name a phone or text.
- **The tester is gone once any real provider is set**, or SMS is off: every route answers 404, and the menu does not show it. No real provider's code path can reach it.
- **Every use is audited** (`SMS_TESTER_TEXTED`, `SMS_TESTER_READ`): who and which phone, never the text or code.
- **This weakens the confirmation rule on purpose, on test servers only.** A tester sees every code, so they can act as any Farmer by text. That is acceptable only while the server holds test Accounts; the README and ADMIN_GUIDE say so. The guarantee above (a spoofer never gets the code) holds again as soon as a real provider is set.
- The Fake SMS page stays for local development (DEBUG only, no permission, not audited).
- A 4-digit code has 10,000 values. Throttles per phone and a limit on wrong codes keep guessing hopeless within 10 minutes; a Farmer who gets a code they did not ask for can ignore it.
- SMS commands call the same services as the API and the Order flow, so the rules are never written twice.

## Amendment: Ratings by text, and Ratings Due on SMS Commands (2026-12-20, capstone ticket 41)

SMS-only Farmers rate and skip by text: `RATE <order> <stars>` rates the Buyer, `RATE <order> MOVER <stars>` the Mover, and `SKIP <order>` / `SKIP ALL` answer "No opinion" for everyone not yet rated. Each is confirmed with a Confirmation Code like any change; for the skips, the code's text is the "Are you sure?" step.

- **The same rules as the API.** `RATE` calls `businesses.ratings.answer` and `SKIP` `businesses.ratings_due.skip`, so the window, hidden-until-both-answer and the reveal are never written twice.
- **Ratings Due holds up New Commitments by text too.** While the Farmer has Ratings Due, `LIST`, `STOCK`, `PRICE`, and `YES` for their codes, reply with a prompt to rate first and change nothing, the SMS form of `403 ratings_pending`. Every other command runs as usual, so an Order under way never waits. (Architecture ticket 02, 2026-12-21: the Listing operations behind those commands now ask the one New Commitment gate themselves, and the SMS adapter only renders its refusal; the commands still ask it before sending a code. The replies are unchanged.)
- **One Ratings Due text a day at most.** SMS-only Farmers are texted the Orders to rate once a day while due; every Account's `rating.due` text counts toward the same limit (`SMS_SETTINGS.rating_texted_on`).
- **HELP still fits one Text.** `reply.help` was reworded shorter rather than split into a second reply, so a keypad phone gets the whole list at once.

## Amendment: the catalogue holds the in-app wording of Order notices too (2026-12-22, architecture ticket 06)

One table of Order notices (`businesses/order_notices.py`) says who is told what of each Order event; its in-app titles and bodies are catalogue entries too (`IN_APP`, ids `notice.<event>.<party>.title` / `.body`), English only for now, rendered by `render_in_app()`: never cut and never made ASCII, since they are not Texts. Push keeps showing those words (ADR 0010). An Order notice hands its Text over with the notification, values worked out at the moment of the event, so the SMS channel never reads the Order after commit. Translating in-app wording later is adding entries to `IN_APP`, like a new SMS language.
