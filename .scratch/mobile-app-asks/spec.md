# Mobile app asks (2026-12-23)

Status: ready-for-agent

**Source:** the mobile team's guide "FTH backend guide: what the mobile app uses and when" (private folder, 2026-12-23), checked against fth-web-v3 by the lead the same day; the owner said "Continue" to the lead's proposal to build these four.

Four small, add-only backend changes the mobile app (build v27) needs, plus a
note for the mobile developers. Not in scope: password reset for Buyers and
logistics, profile photos, a delivery code for QR handover, a combined
logistics refresh, a staging server (each a larger feature or a cost; for the
owner to decide).

| Ticket | What |
|---|---|
| [01 DELETE a Listing](issues/01-delete-a-listing.md) | `DELETE /api/farmers/listings/{id}/` |
| [02 Calendar in the Listings list](issues/02-calendar-in-listings.md) | `GET /api/farmers/listings/` items carry the calendar |
| [03 A Farmer's profile for Buyers](issues/03-farmer-profile-for-buyers.md) | `GET /api/businesses/farmers/{id}/` |
| [04 Codes on errors the app matches by words](issues/04-codes-on-word-matched-errors.md) | add `code`, keep the words; plus the mobile changelog note |
