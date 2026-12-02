# Mobile API changelog (web farmer portal work)

Everything added while building the web farmer portal. All V1 endpoints keep
working unchanged; new behaviour is on `v2/` URLs or is additive in responses.
Full payloads are in [API.md](./API.md). Base path: `/api/farmers/`.

## Migrations to apply

`manage.py migrate` (farmers 0010 audit action, farmers 0011 farm/crop photos,
api 0014 document object storage).

## 1. Registration with image uploads (V2)

- `POST v2/register/upload-urls/` returns presigned R2 upload slots for the
  profile photo and verification documents; the client `PUT`s the files to R2.
- `POST v2/register/` registers using the returned object keys instead of URLs.
  V1 `register/` (URL based) is untouched.
- Rules enforced by the server (mirror them in the app): password entered twice,
  field lengths match the database, farm size 0.1 to 1000 ha (units: hectare,
  square_meter, square_yard), farm house number optional, 4-digit postal code,
  Region III addresses only, GPS pin must be confirmed.
- Postal codes are looked up from the Region III data set
  (`dashboard/static/dashboard/region3_postal_codes.json`) by locality code.
- Rejected registrations stay in the database with a rejected verification
  status; their files are purged after 90 days. Approved files are kept.
- Document re-requests by staff: `v2/document-requests/<id>/upload-url/` and
  `v2/document-requests/<id>/submit/`.

## 2. Login, verification code and tokens

- `verify-code/` then `login/` as before. After registration the user is sent to
  login.
- **Fix:** `token/refresh/` returned HTTP 500 (`FieldError: user_id`). It now
  works with rotation and blacklisting (access 15 min, refresh 7 days). Mobile
  refresh was affected by the same bug; retest it.

## 3. Profile

- `GET/PATCH me/` for name and username (unchanged endpoint).
- New `POST v2/me/password/` `{current_password, new_password}`; common/weak
  passwords are rejected by Django validators.
- New `POST v2/me/phone/` `{phone_number, current_password}`; this signs the
  user out, so the app must send them to login.

## 4. Staff code re-issue

Staff can generate a new verification code for a registrant; each issue is
written to the audit trail as `CODE_REISSUED`.

## 5. Farms (V2)

- `POST v2/farms/` adds a farm (optional `farm_name`, same address and size
  rules as registration). Unlimited farms per farmer.
- `GET farms/` now also returns `farm_name` and `photo_url` (additive).
- `PUT/DELETE v2/farms/<id>/photo/` sets or removes the farm photo.

## 6. Crop pictures and growth photos (V2)

- `PUT/DELETE v2/crops/<crop_id>/photo/`: one main picture per crop.
- Stage photos: `GET/POST v2/crops/<crop_id>/stage-photos/`,
  `DELETE v2/crops/<crop_id>/stage-photos/<photo_id>/`. Stages:
  land_preparation, planting, growing, harvesting, packing. Each photo has a
  taken-on date and optional caption. Max 10 per crop per stage.
- `listings/` and `crops/` gain `image_url` (additive).
- Buyer listing responses gain `image_url` and `stage_photos` (additive; ignore
  unknown keys). Stage photos belong to the crop, so every listing of the same
  crop shows the same photos.

## 7. Upload flow and limits (all photos)

1. `POST v2/uploads/` `{purpose, content_type, size}` gives `upload_url`,
   `upload_headers`, `upload_token`.
2. `PUT` the bytes to `upload_url` with `upload_headers` (no bearer token).
3. Send `upload_token` to the attach endpoint.

JPEG, PNG or WebP, max 5 MB, content must match the type. Tokens last 1 hour and
are tied to the user and purpose. View URLs expire after 5 minutes; refetch
instead of caching. When storage is not configured, URLs are `null` and slot
requests return 503.

## 8. Calendars

Existing `listings/<id>/calendar/` GET/PATCH is used by the web (add/edit
calendar, packing days, expected quantity, delivery date). No change.

## Staff web changes (no app impact)

Farmer detail page shows profile photo, documents, farm and crop photos, and
stage photos via `dashboard/farmer-photos/<kind>/<id>/`.
