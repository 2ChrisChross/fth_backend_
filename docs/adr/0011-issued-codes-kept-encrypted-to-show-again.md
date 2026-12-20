# Issued Verification Codes are kept encrypted so Staff who issue them can see them again

Until now a Verification Code (ADR 0001) was stored only as a hash and shown once, on the page right after it was issued: a code that was not copied, or a letter that was lost before it was posted, meant issuing a new code. The owner decided on 2026-12-20 that Staff must be able to see an issued code more than once, and print its letter again, so a lost page or a jammed printer does not mean a new code. This reverses the earlier choice to keep no recoverable copy, so it is recorded here.

**A copy is kept, encrypted, next to the hash, only while the code works.** Redeeming still checks the hash (`check_password`), exactly as before. Issuing a code also stores `USERS.verification_code_copy`: the code and the Account's id, encrypted with Fernet (`cryptography`, AES-128-CBC with an HMAC) under the `CODE_ENCRYPTION_KEY` setting, in one small module, `shared/code_vault.py`. The copy goes the moment the code stops working: `User.save()` wipes it whenever the code is cleared (redeemed by app, website or text, recovery used, verified by hand, replaced by a new Code Request, phone number changed), a reissue replaces it, an expired copy is wiped when anyone tries to show it and by the daily maintenance job, and it is never shown after expiry even before that job runs. A copy is shown only if its Code Request is the Account's current one (issued or mailed, same purpose and expiry), it opens with the key, it names the same Account, and it still matches the hash.

**Only Staff who may issue codes see it, behind a button, and every look is audited.** The Code Requests page shows an issued code as ••••-•••• with **Show code** and **Download letter (PDF)**. Both are POSTs (CSRF-protected, never a link), need `farmers.issue_farmer_codes`, and write an audit log entry (`CODE_REVEALED`, `CODE_LETTER_DOWNLOADED`: who, when, which Code Request, never the code). The letter is built on demand and never stored.

**Without a key, nothing changes.** With `CODE_ENCRYPTION_KEY` unset (or not a valid Fernet key) no copy is kept, the code is shown once as before, and the page says so. The key is optional, like the R2 and Xendit keys, so a deploy without it still starts.

## Considered Options

- **Keep hash-only and reissue when a code is lost (the old way).** No recoverable code at rest, but every lost page or letter costs a new code and the Account holder a longer wait. Rejected by the owner.
- **Store the plain code.** Simplest, but a database leak, backup or debug query would expose every live code. Rejected.
- **Encrypt with a key derived from `SECRET_KEY`.** One secret fewer, but rotating `SECRET_KEY` (sessions, JWTs) would silently hide every live code, and a leaked `SECRET_KEY` would expose them. A separate key keeps the two apart.
- **Keep the copy on each Code Request instead of beside the hash on `USERS`.** The hash lives on the Account and every place that clears it is there; keeping the copy beside it lets one rule (`User.save()`) wipe both together, so no clearing path can forget the copy.

## Consequences

- A database leak together with `CODE_ENCRYPTION_KEY` exposes the codes that still work (at most 14 days' worth). Keep the key only in Render's environment, never in the repository, and rotate it if it may have leaked; rotating hides codes already issued, which then need reissuing.
- Codes issued before this change, or while no key was set, have no copy: the page says "Issued before codes could be shown again; reissue to see it".
- Every reveal and download is in the audit log, so Staff access to codes can be reviewed.
