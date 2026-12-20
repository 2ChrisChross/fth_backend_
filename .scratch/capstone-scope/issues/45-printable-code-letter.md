# 45: A printable code letter (PDF) when Staff issue a Verification Code

**Source:** Owner, 2026-12-20: "make it so that the creation of a new code makes a printable official looking PDF for FTH". Decisions taken the same day: short bond paper, window envelope, a text wordmark, contact details from a server setting.

**What to build:** When Staff issue (or reissue) a Verification Code, the page that shows the code once also offers **Download letter (PDF)**: an official-looking letter Staff print, fold into a window envelope and mail.

**The one hard rule:** codes are stored only hashed, so the letter can only be made while the plain code is in hand: on the page right after issuing, the same moment the code is shown once. The PDF is built from that code and **never stored** (not on disk, not in R2, not in the database), and no URL can produce it again later. A lost letter means reissuing the code, as today. Keep the plain code's lifetime no longer than it is now (it passes through the session once).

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

**Status:** ready-for-agent

- [ ] Letter module: Letter size, window-envelope address position (a named constant), wordmark, all the content above, contact lines only when set
- [ ] Download letter (PDF) beside every shown-once code (Farmer and account Code Requests, issue and reissue), only for Staff who may issue codes; nothing stored; no way to get it again
- [ ] Settings for the contact lines, documented in docs/ARCHITECTURE.md §3 and render.yaml comments
- [ ] Tests: the PDF starts `%PDF`, is one Letter page, holds the code, name, address, expiry and instructions for each role and kind; contact lines appear only when set; the download is offered only with the shown-once code and only to issuers; the plain code is not stored anywhere new
- [ ] Docs in the same change: dashboard/ADMIN_GUIDE.md (print, fold, window envelope), docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md only if a new term is needed

## Comments
