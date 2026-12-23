# 01: Every delete of user data is a soft delete

**Status:** ready-for-agent

**Blocked by:** none

**Source:** the owner, 2026-12-24: "we never delete anything. Everything is just a soft delete and we use the data they provide us to give them statistics and information on how to do their job better."

Already soft: Vehicles, Drivers, unsent messages, Orders, Listings (`deleted_at`). These still erase data a person gave us:

| Where | Today |
|---|---|
| `dashboard/farmer_views.py` `dashboard_user_delete` (Staff "Delete Farmer") | `user.delete()`: the account row and whatever cascades from it are erased |
| `farmers/marketplace.py` Listing expense `DELETE` | `expense.delete()` |
| `farmers/photos_v2.py` `CropStagePhotoDetailView.delete` | row deleted and its R2 file erased (`_discard`) |
| `farmers/photos_v2.py` crop main photo and Farm photo, `PUT` (replace) and `DELETE` | the old R2 file is erased (`_discard(old_key)`) |

## What to build
- Staff "Delete Farmer" marks the account deleted the way accounts are already marked (`USERS.deleted_at`; read how deleted accounts are treated today in `shared/account_api.active_user`, logins and the Farmer list) and keeps every row; the Staff audit entry stays. The confirmation wording stays; the page says the Farmer is deleted, not erased. A deleted Farmer can't log in and is gone from Buyers' views, exactly like other deleted accounts.
- Expense lines: add `deleted_at`; `DELETE` marks it; a deleted line leaves the expenses list and the pricing/total-expenses figures the Farmer sees, but stays stored. Same answers (204, 404) as today.
- Crop growth (stage) photos: add `deleted_at`; `DELETE` marks it and keeps the file; it leaves the photos list and can't be fetched by the Farmer or Buyers. Same answers as today.
- Crop main photo and Farm photo: replacing or removing keeps the old file and records it (a small history of past photos: owner, key, replaced/removed time), so nothing is orphaned; the API answers are unchanged.
- Leave alone (not user-provided, or decided elsewhere): cleanup of a just-uploaded file when its request fails, expired tokens, push device tokens, seed/demo/mock-buyer tools, Staff settings tables, and `purge_rejected_documents` (a privacy decision for the owner).
- A guard test: no `.delete()` on these models in non-test code (or the closest practical check), so a future hard delete fails a test.

## Tests
Test-first per item at its HTTP route (and the Staff page): the answer is unchanged, the row/file is still stored, and it no longer shows where it used to.

## Docs
API_GUIDE.md (say soft delete where these routes are described), dashboard/ADMIN_GUIDE.md, farmers/MOBILE_API_CHANGELOG.md (only if anything the app sees changes), docs/ARCHITECTURE.md, docs/CHANGELOG.md, and GLOSSARY.md only if a term changes (no implementation detail).

## Comments
