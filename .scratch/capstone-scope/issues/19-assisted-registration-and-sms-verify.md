# 19: Staff-assisted registration and SMS VERIFY

**Paper:** Farmer 1, Admin 1

**What to build:** Farmers without smartphones are registered by Staff: a dashboard form takes the V2 registration fields and the documents Staff scan or photograph, and marks the Account SMS-only (no app password is shown to the Farmer; they can set one later). Review and the mailed Verification Code work as today (ADR 0001). The Farmer verifies by texting `VERIFY <code>` from the registered phone, which runs the same check as `verify-code/`. Record who registered the Farmer in the audit log.

**Blocked by:** 16

**Status:** resolved (branch cap-19-assisted-registration)

- [x] Staff registration form with document upload (permission-guarded)
- [x] SMS-only flag; SMS turned on by default for these Accounts
- [x] `VERIFY` command using the existing code check and throttles
- [x] Tests
- [x] Docs in the same change: API_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md, docs/ARCHITECTURE.md, docs/CHANGELOG.md, GLOSSARY.md for new terms

## Comments

- Built 2026-12-20. Page: `/dashboard/register-farmer/` ("Register a Farmer", menu group Accounts), permission `farmers.register_farmers` declared on `FarmerCodeRequest` with the other Farmer Staff permissions, in no group (like the page permissions in ADMIN_GUIDE.md). Migrations `farmers.0017_staff_registers_farmers` (permission) and `api.0027_sms_only_accounts` (`SMS_SETTINGS.sms_only`).
- SMS-only flag lives on the SMS Setting (`sms_only`), created with `enabled=True` and the role's default kinds (Farmer: `order.proposed`, `payout.sent`). **Owner to confirm** whether SMS-only Farmers should get more kinds by default (for example `order.withdrawn`, `order.cancelled`, `order.payment_requested`), since they have no app to see those in.
- No password is shown: a random 32-byte password is stored, so nobody can sign in until the Farmer sets one through the existing account recovery (a recovery Code Request). A "set a password later" flow beyond recovery is not built.
- Username: Staff may type one; empty makes `farmer_<last 7 digits>` (with `_2`, `_3` … if taken).
- Documents: five file inputs, one per V2 document type, checked as V2 uploads are (JPG/PNG/PDF, 10 MB, profile photo an image, first bytes match the type), stored by the server with the new `r2.put_object` because Staff upload through the form rather than presigned links. A failure after storing removes the stored files.
- Audit: create_farmer_registration's existing Staff `CREATE` entry on `USERS` now carries `registered_by: "Staff"` and `sms_only: true`; the entry's staff user is who registered the Farmer.
- VERIFY: `farmers/verification.verify_farmer_code` is the check extracted from `verify_user_code` (the API view now calls it; responses unchanged). By text it runs after `FarmerCodeRecoverySerializer` (same normalizing) under `CodeAccountThrottle` keyed on the phone, so texts and API calls with the same spelling share the `code_account` budget; `CodeIPThrottle` has no meaning for texts, whose per-phone hourly limit (`SMS_TEXTS_PER_HOUR`) applies instead. A wrong code gets the same reply from any number. A sender that is already Verified is told so.
- Region III address check for Farmer registration (owner's answer) is not part of this ticket; the page uses the same serializer as V2 registration, so it gets that check when it lands there.
