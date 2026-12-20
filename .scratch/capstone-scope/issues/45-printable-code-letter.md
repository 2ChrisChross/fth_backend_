# 45: A printable code letter (PDF) when Staff issue a Verification Code

**Source:** Owner, 2026-12-20: "make it so that the creation of a new code makes a printable official looking PDF for FTH". Decisions taken the same day: short bond paper, window envelope, a text wordmark, contact details from a server setting.

**Owner, 2026-12-20:** Staff can see a code more than once: code issuers only; until used or expired; hidden behind Show, each reveal audited (ADR 0011).

**What to build:** When Staff issue (or reissue) a Verification Code, the page that shows the code also offers **Download letter (PDF)**: an official-looking letter Staff print, fold into a window envelope and mail. While the code works, Staff who issue codes can show it again and download its letter again from the Code Requests page and the request's own page.

**Keeping the code (replaces the earlier "shown once, never stored" rule):** codes are still redeemed against their hash. An encrypted copy (Fernet, key `CODE_ENCRYPTION_KEY`) is kept beside the hash only while the code works, and wiped the moment it is redeemed, expires, is reissued or is otherwise cleared. Only Staff who may issue codes see it: on the Code Requests page it shows as ••••-•••• with **Show code** and **Download letter (PDF)**, both POSTs, each audited (`CODE_REVEALED`, `CODE_LETTER_DOWNLOADED`; never the code). The PDF is built on demand and **never stored**. Without a key nothing is kept and a code is shown once, as before, and the page says so. Codes issued before this change: "Issued before codes could be shown again; reissue to see it".

**The letter (one page, Letter / "short bond" 8.5 × 11 in):**
- **Letterhead:** "Farm to Home" as a green text wordmark with a simple leaf mark drawn in the PDF (no image file), and a thin rule.
- **Recipient block** placed for a standard #10 window envelope (tri-fold), so the window shows the name and mailing address: the Account holder's name and the address the code is mailed to (the same address Staff mail it to today: find which one the flow uses for each role: Farmer, Buyer, Mover Manager).
- **Date issued**, and a reference: the Code Request number and the role.
- **Title:** "Your Farm to Home Verification Code" (or "Your account recovery code" for a Farmer recovery code).
- **The code**, large, in a monospace face, easy to copy; it may be shown in two groups of four (a dash is ignored when typed).
- **Valid until** the expiry date (14 days), in Manila time, as a plain date.
- **How to use it**, by role and kind: in the app (sign in, enter the code); an SMS-only Farmer texts `VERIFY <code>` (see the SMS-only flow); a recovery code in the app's recovery screen. Use the words the apps and GLOSSARY use.
- **Safety:** the code proves this letter reached this address; never share it; Farm to Home never asks for it by phone, text or message; if you did not apply, contact us.
- **Contact line** from new server settings (help phone, email, mailing address; e.g. `CODE_LETTER_CONTACT_PHONE`, `CODE_LETTER_CONTACT_EMAIL`, `CODE_LETTER_CONTACT_ADDRESS`). Any that is unset is left out; nothing made up is printed.
- English for now (SMS languages may follow later).

**How:** ReportLab (BSD licence, free; pinned in `requirements.txt`, pure Python, works on Render). One module builds the PDF from plain values (no database access), so it is easy to test; the dashboard views call it.

**Blocked by:** none

**Status:** resolved (branch cap-45-code-letter)

- [x] Letter module: Letter size, window-envelope address position (a named constant), wordmark, all the content above, contact lines only when set
- [x] Download letter (PDF) beside every just-issued code (Farmer and account Code Requests, issue and reissue), only for Staff who may issue codes; the PDF is never stored
- [x] Show code and Download letter again while the code works (owner, 2026-12-20): encrypted copy, issuers only, POST, audited, wiped when the code stops working; shown once without a key
- [x] Settings for the contact lines and the key, documented in docs/ARCHITECTURE.md §3 and render.yaml comments
- [x] Tests: the PDF starts `%PDF`, is one Letter page, holds the code, name, address, expiry and instructions for each role and kind; contact lines appear only when set; show and download only for issuers, audited, refused once the code is redeemed, expired or replaced; the copy is encrypted and wiped; no-key fallback
- [x] Docs in the same change: dashboard/ADMIN_GUIDE.md (print, fold, window envelope), docs/ARCHITECTURE.md, docs/CHANGELOG.md, ADR 0011 (and a note on ADR 0001); GLOSSARY.md needed no new term

## Comments

### 2026-12-20, agent

- **Scope change from the owner mid-build:** codes can now be seen again (see the top). This replaced the first design (the PDF embedded in the shown-once page as a data link, nothing kept), which survives only as the no-key fallback.
- **Where the copy lives:** `USERS.verification_code_copy` (migration `api.0032_user_verification_code_copy`), beside the hash, not on the two Code Request tables: the hash is on the Account for both Farmer and Account Code Requests, and `User.save()` wipes the copy whenever the code is cleared, so every existing clearing path (redeem by app, website or `VERIFY` text, recovery, verify by hand, a new Code Request, a phone change) wipes it without touching each one. A copy also names its Account inside the ciphertext.
- **When a code may be shown:** its request is issued or mailed, it is the Account's current code (same purpose and expiry), not expired, the copy opens and still matches the hash (`dashboard/issued_codes.py`). An expired copy is wiped on the first attempt to show it; `run_daily_maintenance` wipes the rest (respects `--dry-run`). A refused show or download redirects to the queue with "This code can no longer be shown…" and writes no audit entry.
- **Download design:** `POST /dashboard/code-requests/<kind>/<id>/show-code/` renders a page with the code, the mailing name and address, and the letter button; `POST …/letter/` returns the PDF as an attachment (`fth-code-letter-<kind>-<id>.pdf`, no code in the name), `Cache-Control: no-store`. Both need `farmers.issue_farmer_codes` (others get 403), are CSRF-protected, and audit to `AUDIT_LOGS` with target `FARMER_CODE_REQUESTS` / `ACCOUNT_CODE_REQUESTS`. Right after issuing, the banner shows the code and a POST download button. Without a key, the banner instead carries the PDF itself as a `data:` link (`download` attribute): nothing can make it again, nothing is kept, and no endpoint takes a code from the browser, so a letter cannot be forged for any code.
- **Address:** the Account holder's home address (`USERS.personal_address`) for all three roles, as the registration pages promise ("We post your Verification Code here"). Name: first, middle and last. "Philippines" is left off the envelope lines (domestic mail); another country is printed.
- **Instructions:** app and website users: Sign in, "Trouble signing in?", "I have a Verification Code", mobile number and code (the portals' words). SMS-only Farmer (`SmsSetting.sms_only`): text `VERIFY <code>` from the registered number to the number Farm to Home texts from. Recovery: the app's account recovery, then set a new password. There is no setting for Farm to Home's SMS number yet, so the letter does not print one.
- **Contact lines:** `CODE_LETTER_CONTACT_PHONE` and `CODE_LETTER_CONTACT_EMAIL` default to `CONTACT_PHONE` / `CONTACT_EMAIL` (already shown on the sign-in pages), `CODE_LETTER_CONTACT_ADDRESS` has no default; any unset line is left out.
- **Layout:** Letter page, 0.8 in margins, wordmark with a leaf drawn as two curves, recipient block at 2.1 in from the top and 0.8 in from the left (inside a #10 window with room to shift; constant `ADDRESS_WINDOW`), date and reference to its right outside the window, fold marks at the thirds. Following the UI/UX research (§8, clear print): body text 12 pt, headings 14-18 pt, near-black on white, the code in 38 pt Courier Bold as two groups of four (`ABCD-EFGH`; every redeem path runs `normalize_code`, so the dash and spaces are ignored: farmers' `verify-code/`, `recover/` and `VERIFY` text through the serializer, Buyers and Mover Managers in `verify_account_code`), and a line that codes never use O, I, 0 or 1. Checked by rendering each role and kind to PNG. ReportLab 5.1.3 (pulls in Pillow).
- **Optional house number and street** (owner, the same day, built on another branch): blank or missing parts of the address are left out, so the window block never shows "None", an empty line or a stray comma (tested with no street at all).
- **Also:** the Farmer Code Request page is now `never_cache` like the others; the copy is excluded from Django admin.
