# Farm to Home API guide

This document combines the farmer API, buyer and logistics APIs, and mobile
API changelog. It describes the current repository implementation; deployments
may differ until their code, migrations, and configuration are updated.

## Contents

- [Farmer API](#farmer-api)
- [Buyer and logistics APIs](#buyer-and-logistics-apis)
- [Mobile API changelog](#mobile-api-changelog-web-farmer-portal-work)

## Farmer API

Base URL: `/api/farmers/`

All request and response bodies are JSON unless noted otherwise. Farmer access
tokens must be sent as `Authorization: Bearer <access>`.

### Optional mock buyers

Set `ENABLE_MOCK_BUYERS=true` and apply migration `api.0018` to enable this
test feature. It is disabled by default. Each verified farmer can create private
mock buyer accounts with `POST mock-buyers/` and `{"name":"Demo buyer"}`.
The response contains the mock `id` and an already-created `conversation`;
`GET mock-buyers/` lists only that farmer's mock accounts. Mock users cannot
log in and cannot be contacted by other accounts. They are labeled as mock,
not verified, in conversation participant responses.

After sending a message in that conversation, the web dashboard chooses a
10–20 second delay and calls `POST mock-buyers/<id>/replies/<message_id>/`.
The server allows one preset reply per farmer message, no earlier than ten
seconds after the message was created. Closing or reloading the dashboard
cancels pending replies; browser throttling or network delays may make replies
later than 20 seconds. Mobile clients wishing to simulate replies must schedule
this request themselves while their screen is active. The endpoint does not
schedule a background job.

The five preset replies ask about availability, quantity, price, harvest timing
and delivery arrangements. They are selected randomly.

`DELETE mock-buyers/<id>/` permanently removes the mock user, its conversations,
messages, reports and image objects. If image deletion fails, the account is
locked and marked `deleting`; retry deletion to finish cleanup. Previously
deleted image files cannot be restored if a later deletion fails. Unattached
pending uploads are left for the R2 `pending/` lifecycle rule. This feature
creates actual test user and conversation rows, which can affect administrative
counts. Rate limiting is not currently implemented.

### Farmer Authentication

#### Log in

`POST /api/farmers/login/`

```json
{
  "username": "farmer-name",
  "password": "your-password"
}
```

Successful response (`200`):

```json
{
  "access": "<access-jwt>",
  "refresh": "<refresh-jwt>"
}
```

Only verified, active farmer accounts can log in. Access tokens expire after 15
minutes. Refresh tokens expire after 7 days and rotate when refreshed.

#### Refresh tokens

`POST /api/farmers/token/refresh/`

```json
{
  "refresh": "<refresh-jwt>"
}
```

Successful response (`200`) contains a new `access` and rotated `refresh`
token. Store the returned refresh token and stop using the submitted one.

#### Log out

`POST /api/farmers/logout/`

Requires a valid access token and the matching refresh token:

```json
{
  "refresh": "<refresh-jwt>"
}
```

Successful response is `204 No Content`. The refresh token is revoked. The
current access token remains valid until its short expiry.

#### Read or update the farmer profile

`GET /api/farmers/me/` requires a farmer access token. The response includes the
farmer's `user_id`, `username`, name, registered phone number, and farm size and
address when present. Passwords and verification codes are never returned.

`PATCH /api/farmers/me/` accepts any subset of these fields:

```json
{
  "username": "new-farmer-name",
  "first_name": "First",
  "middle_name": "Middle",
  "last_name": "Last",
  "new_password": "a-new-password"
}
```

The username must be unique. Password changes use the Django-configured
password validators. Changing the password, here or through the V2 endpoint
below, signs the farmer out everywhere: every access and refresh token issued
before the change stops working. A response that changes the password also
contains a new `access` and `refresh` pair for the device that made the change;
store it and discard the old tokens. The password itself is never returned.

The web portal uses two V2 endpoints that do not change the mobile contract
(both need a farmer bearer token and the current password, limited to 10
requests per hour per farmer):

- `POST /api/farmers/v2/me/password/` with `current_password` and
  `new_password` (Django validators apply). Returns `detail` and a new
  `access`/`refresh` pair; all earlier tokens stop working.
- `POST /api/farmers/v2/me/phone/` with `current_password` and `phone_number`.
  The number must not belong to another account. The account is set to
  unverified, and a verification request is opened for staff if one is not
  already open. Existing tokens cannot be used while the account is unverified;
  they are not revoked and may work again after verification if still valid.

### Registration And Verification

#### Register

`POST /api/farmers/register/` creates the farmer, farm, phone, and submitted
documents. It also creates a `verification` code request in `pending_review`
status. Registration does not issue or expose a verification code, and does not
issue JWTs. The mobile client must upload documents to its document-storage
service separately and send the resulting URLs in this request. The V2 flow
below supports direct private uploads; neither flow accepts multipart files.

```json
{
  "phonenumber": "+639123456789",
  "username": "farmer-name",
  "password": "your-password",
  "firstname": "First",
  "lastname": "Last",
  "role": "Farmer",
  "region": "Region name",
  "province": "Province name",
  "municipality": "Municipality name",
  "baranggay": "Barangay name",
  "house_number": "12",
  "street": "Farm Road",
  "postal_code": "1000",
  "farm_size": "2.50",
  "farm_region": "Region name",
  "farm_province": "Province name",
  "farm_municipality": "Municipality name",
  "farm_barangay": "Barangay name",
  "farm_house_number": "12",
  "farm_street": "Farm Road",
  "farm_postal_code": "1000",
  "documents": [
    "https://files.example/utility-bill.jpg",
    "https://files.example/valid-id.jpg",
    "https://files.example/owner-address.jpg",
    "https://files.example/farm-ownership.jpg"
  ],
  "document_types": [
    "Utility Bills",
    "Valid_ID",
    "Owner_Address",
    "Farm_Ownership"
  ]
}
```

`role` must be `Farmer`; at least four non-empty HTTP or HTTPS document URLs
are required. Only the first four are saved. `/api/register/` is a legacy alias
for this endpoint; `/api/verify-code/` is an alias for farmer verification.

#### Farmer private registration uploads (V2)

1. `POST /api/farmers/v2/register/upload-urls/` with, for example,
   `{"files":[{"doc_type":"Valid_ID","content_type":"image/jpeg","size":1234}]}`.
   The response is `{"uploads":[...]}`; each slot contains `doc_type`,
   `upload_url`, `upload_headers`, `upload_token`, `expires_in`, and
   `max_bytes`. Request each document type at most once per batch.
2. PUT each file's raw bytes to its `upload_url` with the returned headers,
   without the farmer bearer token.
3. `POST /api/farmers/v2/register/` using the V1 fields shown above except
   `role`, `documents`, and `document_types`, plus `uploads` containing one
   token for each of `Utility Bills`, `Valid_ID`, `Owner_Address`,
   `Farm_Ownership`, and `Profile_Photo`.

The four verification documents accept JPEG, PNG, or PDF; the profile photo
accepts JPEG or PNG. Each file is limited to 10 MiB. PUT URLs expire after ten
minutes and upload tokens after one hour. The server verifies the uploaded
size, content type, and file signature. Slots are limited to 60 requests per
hour and registration to 20 per hour, using anonymous throttles.

`password_confirm` is optional in the API; if supplied, it must match
`password`, which must pass Django's configured validators. The website asks
for confirmation. `farm_size_unit` may be `hectare` (default), `square_meter`,
or `square_yard`.
`farm_size` is converted to hectares and must be 0.1–1000 ha. `house_number`
max 30, `street` max 220, `farm_house_number` optional, and `farm_street` max
220. Unlike the website's address-check step and the V2 farm creation endpoint,
V2 registration itself does **not** validate the Region III catalogue, postal
code against locality, or GPS pin. `personal_gps_coordinates` and
`farm_gps_coordinates` are optional API fields. Clients wanting the website's
address rules must validate addresses separately.
Optional fields include `middle_name`, `language`, `preferred_language`,
`onboarding_status`, `payment_method`, `preferred_payment_method`,
`municipality_city`, `barangay`, `country`, and `farm_country`. A successful
response (`201`) includes `user_id`, `phone_id`, `farm_id`, and
`code_request_id`.

After staff review, approval, code issuance, and mailing, submit:

`POST /api/farmers/verify-code/`

```json
{
  "phone_number": "+639123456789",
  "verification_code": "ABCD2345"
}
```

Successful response: `{"valid": true}`. This consumes the one-time code and
verifies the account; it does not log the farmer in. The farmer then uses the
username/password login endpoint. An invalid, expired, or not-yet-mailed code
returns HTTP 200 with `{"valid": false}`. A valid code is also blocked while
additional document requests are pending, with `valid: false` and a `detail`
message. Invalid input can return 400.

#### Request a verification or recovery code

`POST /api/farmers/code-requests/`

```json
{
  "phone_number": "+639123456789",
  "first_name": "First",
  "last_name": "Last",
  "purpose": "recovery"
}
```

`purpose` is `verification` or `recovery`. Verification requests are for
unverified farmers; recovery requests are for verified farmers. Registration
creates the initial verification request automatically. The endpoint always
returns `202` with a generic message so it does not disclose whether an account
matches the submitted details, provided the input passes validation; malformed
input returns 400. Staff review and mail approved codes.

#### Recover access

`POST /api/farmers/recover/`

```json
{
  "phone_number": "+639123456789",
  "verification_code": "ABCD2345"
}
```

A valid mailed recovery code is consumed and returns normal farmer `access` and
`refresh` JWTs. These tokens grant full farmer API access. Use `GET /me/` to
retrieve a forgotten username and `PATCH /me/` to change the password or
username. Invalid or expired codes return `400`.

Codes are stored as password hashes, expire 14 days after staff issue them, and
can be used only once. A replacement request invalidates any outstanding code
for that purpose.

#### Respond to staff document requests

These endpoints use username and password in the JSON body rather than a JWT,
so an unverified farmer can use them:

1. `POST /api/farmers/document-requests/` with `{"username":"farmer-name",
   "password":"your-password"}` returns `{"requests":[...]}` for pending
   requests, including `request_id`, `doc_type`, `doc_type_label`, `message`,
   and `requested_at`.
2. `POST /api/farmers/v2/document-requests/<request_id>/upload-url/` with the
   same credentials, `content_type`, and integer byte `size` returns one upload
   slot. PUT the file to its `upload_url` using `upload_headers`.
3. `POST /api/farmers/v2/document-requests/<request_id>/submit/` with the same
   credentials and `upload_token` attaches it and returns `request_id` and
   `status`. The upload token must belong to that request.

The V2 document limits and expiry times above apply; both request-specific V2
endpoints use the 60/hour anonymous upload throttle. Invalid credentials return
401; unavailable requests return 404, and a request that is no longer pending
can return 409. Alternatively, the legacy
`POST /api/farmers/document-requests/<request_id>/submit/` accepts credentials
and `file_url` starting with `http://` or `https://`.

### Farms, Listings, Orders And Messages

The following paths start with `/api/farmers/` and require a verified farmer's
access token. Each endpoint limits results and changes to that farmer's records.

- `GET farms/` lists active farms. `POST farms/` creates a farm with
  `farm_size_hectares` and an `address` object containing `street_address`,
  `barangay`, `municipality_city`, `province`, and `postal_code`. `country`
  and `gps_coordinates` are optional. Farm IDs are generated by the database;
  do not provide `farm_id` when creating a farm. Multiple farms may have the
  same address.
- `PATCH farms/<farm_id>/` updates `farm_name`, `farm_size_hectares`, and/or address fields.
  An address change creates a new farm address; it does not change pickup
  addresses saved on existing crop calendars or orders.
- `GET crop-types/` lists crop type IDs. `GET crops/` lists the farmer's active
  crops, including those without a marketplace listing. `GET listings/` lists
  the farmer's crop listings. `POST listings/` can create a crop, calendar, and
  listing:

  ```json
  {
    "farm_id": 1,
    "crop_type_id": 1,
    "batch_number": "TEST-1",
    "title": "Tomatoes",
    "available_stock_kg": "50.00",
    "price_per_kg": "25.00",
    "is_active": true
  }
  ```

  Alternatively, replace `farm_id` and `crop_type_id` with an owned `crop_id`
  to list an existing crop. Its most recent calendar is copied as the initial
  schedule, or a new calendar is created if needed. Omit `available_stock_kg` when listing an existing
  crop; its stock remains unchanged. Stock is shared by all listings for the
  crop and can be changed separately through a listing update. The batch
  number is optional. A new
  calendar uses the farm's current address as its pickup address and has no
  growing-stage dates by default.
  `PATCH listings/<listing_id>/` changes any of `batch_number`, `title`,
  `available_stock_kg`, `price_per_kg`, and `is_active`. Stock is the remaining
  **unreserved** quantity; changing it does not alter existing reservations.
  Deactivate a listing to remove it from the buyer marketplace.
- `GET listings/<listing_id>/calendar/` reads the listing's schedule.
  `PATCH` accepts any subset of `land_preparation_start`, `land_preparation_end`,
  `planting_start`, `planting_end`, `harvesting_start`, `harvesting_end`,
  `packing_duration_days`, `expected_quantity_kg`, `actual_harvested_kg`,
  `preorder_lead_time_days`, and `delivery_date`. Dates use `YYYY-MM-DD`;
  fields can be cleared with `null`, durations and quantities must be
  non-negative, and each end date must be on or after its corresponding start.
  Scheduling resets the stored manual stage so dashboard stage calculation uses
  dates. The dashboard's crop-level stage uses the crop's most recently created
  calendar. The delivery date is planned; the existing stage calculation calls
  it delivered once that date arrives, not as confirmation of an actual delivery.
  If the calendar is shared by other listings or referenced by an order, a copy
  is made before updating it, preserving the other listing and past order.
  Harvest quantities are informational and do not change marketplace stock.
- `GET listings/<listing_id>/expenses/` lists operating expenses for a listing
  of an active crop on the farmer's active farm. `POST` to the same path adds an expense, for
  example `{"tag": "Fertilizer", "amount": "500.00", "expense_date": "2026-12-01"}`.
  `expense_date` is an optional, nullable `YYYY-MM-DD` date; existing entries
  and older clients without a date remain supported. Tags are free text,
  amounts are non-negative totals (not per kilogram), and multiple entries,
  including repeated tags, are allowed. Use the same currency as the listing
  price. Expenses belong to the listing, not other listings of the same crop;
  they do not automatically change prices.
  `PATCH listings/<listing_id>/expenses/<expense_id>/` updates any subset of
  `tag`, `amount`, and `expense_date` (use `null` to clear the date);
  `DELETE` permanently removes the entry and returns 204. Both require the
  farmer's owned, non-deleted listing and return 404 for another listing or
  farmer. Migration `farmers.0012` adds the date column without inventing dates
  for existing expenses. The former crop-expense API is no longer available. The legacy crop
  expense table is retained; migration `farmers.0009` stops if it contains
  records, so they can be reviewed rather than silently reassigned.
- `GET listings/<listing_id>/pricing/` returns the farmer's saved `markup_per_kg`,
  `total_expenses`, `expected_quantity_kg`, and `suggested_price_per_kg`, as
  decimal strings, plus `listing_id` and `unavailable_reason`. The suggested
  price is `(sum of listing expenses / expected kilograms) + markup_per_kg`,
  rounded half up to two decimal places. When no expenses exist or expected
  quantity is missing or zero, the suggested price is `null` and the reason is
  respectively `no_expenses` or `missing_quantity`. A missing expense total or
  expected quantity is also `null`. Zero-valued expenses are valid.
  `PATCH` the same URL with `{"markup_per_kg": "2.50"}` to save the non-negative
  fixed peso markup per kg (up to 10 digits before and 2 after the decimal);
  it returns the updated pricing object. Both operations require farmer JWT
  authentication and the farmer's own listing; another farmer's listing
  returns 404. The calculation reads current expenses and calendar each time.
  Markup does not change `price_per_kg`. Migration `farmers.0013` sets existing
  listings to zero; previous browser-only markups are not imported.

  Example response to `GET listings/1/pricing/`:

  ```json
  {
    "listing_id": 1,
    "markup_per_kg": "2.50",
    "total_expenses": "750.00",
    "expected_quantity_kg": "100.00",
    "suggested_price_per_kg": "10.00",
    "unavailable_reason": null
  }
  ```
- `GET orders/` lists orders created through the buyer reservation workflow
  for the farmer's crops, including `reservation_status` and `delivery_status`.
  The latter is `not_assigned`, `awaiting_trip`, `planned`, `in_transit`,
  `completed`, or `unknown`. Historical orders without a reservation are not
  included. The separate legacy `order_status` may be null.
- The former `GET messages/` one-way inbox has been removed. Use the
  conversation endpoints in [buyer API documentation](#buyer-and-logistics-apis).
  Existing one-way message records are retained but are not shown or migrated.

### V2 Farms And Photos

All endpoints are under `/api/farmers/`, need `Authorization: Bearer <access>`, and are additive except for the removed one-way inbox noted above. Photo URLs in responses are presigned and expire after 5 minutes, so re-fetch rather than cache them. If object storage is not configured, URLs are `null` and `POST v2/uploads/` returns 503. Throttle: 120 photo requests per hour per user.

#### Upload flow (all photo types)

1. `POST v2/uploads/` with `{"purpose": "farm_photo" | "crop_photo" | "stage_photo", "content_type": "image/jpeg", "size": 123456}` returns `upload_url`, `upload_headers`, `upload_token`.
2. `PUT` the raw file bytes to `upload_url` with exactly `upload_headers` (no Authorization header).
3. Send `upload_token` to the attach endpoint below. Tokens last 1 hour and are bound to the user and purpose.

Limits: JPEG, PNG or WebP; 5 MB maximum; the file contents must match the declared type.

#### Farms

- `POST v2/farms/` creates a farm. Body: `farm_name` (optional, 100), `farm_size`, `farm_size_unit` (`hectare` | `square_meter` | `square_yard`), `house_number` (optional), `street`, `barangay`, `municipality_city`, `province`, `postal_code`, `gps_coordinates`. Size must be between 0.1 and 1000 hectares after conversion. The address must be Region III with a confirmed pin; address errors come back under `address`. Returns the farm (`farm_id`, `farm_name`, `farm_size_hectares`, `address`, `photo_url`) with 201. There is no limit on farms per farmer.
- `PUT v2/farms/<id>/photo/` `{"upload_token"}` sets the farm photo (replaces the old one). `DELETE` removes it (204).
- `GET farms/` (V1) now also returns `farm_name` and `photo_url`.

#### Crop photo

- `PUT v2/crops/<crop_id>/photo/` `{"upload_token"}` sets the single crop picture, replacing the old one. `DELETE` removes it (204).
- `GET listings/` and `GET crops/` now return `image_url` (the new picture, or the legacy `crop_image_url`).

#### Growth (stage) photos

Stages: `land_preparation`, `planting`, `growing`, `harvesting`, `packing`. Maximum 10 photos per crop per stage.

- `GET v2/crops/<crop_id>/stage-photos/?stage=` lists photos (`photo_id`, `stage`, `stage_label`, `taken_on`, `caption`, `photo_url`).
- `POST v2/crops/<crop_id>/stage-photos/` with `{"upload_token", "stage", "taken_on" (YYYY-MM-DD, not in the future), "caption" (optional, 255)}` returns the photo with 201.
- `DELETE v2/crops/<crop_id>/stage-photos/<photo_id>/` returns 204.

Buyers see `image_url` and `stage_photos` on each available listing. Buyer
stage photo entries contain `stage`, `stage_label`, `taken_on`, `caption`, and
`photo_url` but not `photo_id`. Staff view photos on the farmer detail page.

### Staff Code Administration

Staff endpoints use Django session authentication and require an active,
authenticated staff account (`is_staff`). The dashboard permission check
allows superusers and staff with no groups; other staff need the corresponding
dashboard permission.
Unsafe requests also require the Django CSRF token.
These endpoints are intended for the existing Django dashboard, not the Flutter
client. The farmer `User` model is separate from Django's staff-user model.

- `GET /api/farmers/admin/code-requests/` lists requests. Optional `?status=`
  accepts `pending_review`, `approved`, `rejected`, `code_issued`, `mailed`,
  `completed`, or `expired`.
- `GET /api/farmers/admin/code-requests/{request_id}/` returns request details,
  submitted documents, and staff audit events.
- `POST /api/farmers/admin/code-requests/{request_id}/review/` accepts
  `{"decision":"approve","reason":"..."}` or
  `{"decision":"reject","reason":"..."}`. Rejection requires a reason.
- `POST /api/farmers/admin/code-requests/{request_id}/issue-code/` issues a code
  for an approved request. The plaintext code is returned only in this staff
  response so staff can mail it. Do not log or expose this response to farmers.
- `POST /api/farmers/admin/code-requests/{request_id}/mark-mailed/` records the
  staff member and time the code was mailed.
- `GET /api/farmers/admin/farmers/{user_id}/document-requests/` lists requests
  and configured document types. `POST` to the same URL with
  `{"doc_types":[1],"message":"Please provide this document."}` requests
  configured type IDs; select IDs from the GET response rather than assuming
  specific values. `POST /api/farmers/admin/document-requests/{request_id}/revoke/`
  with `{"reason":"..."}` revokes a pending request.
- `POST /api/farmers/admin/farmers/{user_id}/verify/` manually verifies an
  account; the request must include a non-empty `reason`.

Request transitions are enforced by the API. Repeated review, issue, or mailing
actions that do not match the current state return `409 Conflict`. Pending
document requests prevent verification-code issuance and verification.

---

## Buyer and logistics APIs

These endpoints are an initial backend workflow, not a payment or delivery
platform. They use JSON and require an `Authorization: Bearer <access>` header
except for registration and its upload slots, reapplication, verification,
code requests, login, and refresh.

Run `python manage.py migrate` before using the new endpoints. The migrations
add order-reservation and delivery-assignment tables without altering existing
orders.

### Accounts

For buyers use `/api/businesses/`; for logistics managers use `/api/logistics/`.
Each base URL provides:

- `POST register/`: creates a pending account and staff verification request.
  Required fields are defined in the respective registration serializers.
- `POST verify-code/`: submit `{"phone_number": "...", "verification_code": "..."}`.
  New accounts can verify only after staff review, issue a code, and record
  mailing. Issued codes expire after 14 days and are single-use. The response
  is HTTP 200 with `{"valid": true}` or `{"valid": false}`.
- `POST code-requests/`: submit `{"username": "...", "password": "..."}` to
  request another review after rejection or expiry. The response is always
  generic for validly formatted input. Existing accounts created before this
  workflow retain their original verification path.
- `POST login/`: `{"username": "...", "password": "..."}`. Only verified,
  active accounts of the corresponding role can log in. Returns `access` and
  `refresh` tokens.
- `POST token/refresh/`: `{"refresh": "..."}`. Returns a new access token and
  a rotated refresh token; the old refresh token cannot be reused.
- `POST logout/`: submit the current refresh token. It is revoked; the access
  token remains valid until it expires.
- `GET me/`: user details, phone number and basic business or company details.
- `PATCH me/`: update `username`, `first_name`, `middle_name`, `last_name`,
  and/or `new_password`. Changing the password invalidates existing access and
  refresh tokens; log in again.

Access tokens expire after 15 minutes; refresh tokens after seven days.

Staff must deliver the code outside the application. Neither verification nor
code requests currently have rate limiting; add abuse protection and a secure
delivery process before relying on this workflow for production onboarding.
Account verification does not change the separate business or company approval
status.

#### V1 buyer and logistics registration fields

Both `POST register/` endpoints require `username`, `password`, `first_name`,
`last_name`, `date_of_birth` (`YYYY-MM-DD`), `phone_number`, `role`,
`personal_address`, and `documents`. `middle_name` is optional. Each address
requires `street_address`, `barangay`, `municipality_city`, `province`, and
`postal_code`; `country` defaults to `Philippines` and `gps_coordinates` is
optional. These V1 endpoints do not apply the V2 Region III address checks.

- Buyer: `role` must be `Bulk_Buyer`; also supply `business_name` and
  `business_address`. `documents` is an array of `{"type":"...",
  "url":"..."}` objects including `birth_certificate`,
  `business_utility_bill`, `business_permit`, and `national_id`.
- Logistics: `role` must be `Logistics_Manager`; also supply `company_name`,
  `company_phone`, `company_email`, `company_address`, and `vehicle`. The
  vehicle requires `model`, `plate_number`, `max_weight_capacity_kg`,
  `max_volume_capacity_m3`, `body_type` (a configured body type name or
  ordering value supplied as a string), and `is_refrigerated` (a JSON boolean).
  Registration accepts nonnegative capacities; the separate vehicle-management
  API requires positive capacities.
  Document types must include `ltfrb_franchise_for_trucking`, `vehicle_photo`,
  `vehicle_driver_license`, `national_id`, `official_receipt`,
  `certificate_of_registration`, and `nbi_clearance`.

Document type input is lowercased and spaces are replaced with underscores.
The V1 `url` field is a nonempty string, not a private upload token; clients
must arrange storage separately. Both V1 registrations return 201 with an empty
body, create a pending verification request, and do not issue tokens.

#### Buyer registration with private uploads (V2)

The buyer website is at `/users/frontend_access/businesses/`. The V1
URL-based registration endpoint remains available. The website uses:

1. `POST v2/register/upload-urls/` with `{"files": [{"doc_type":
   "birth_certificate", "content_type": "image/png", "size": 1234}]}`. Document
   types are `birth_certificate`, `business_utility_bill`, `business_permit`,
   and `national_id`. One to four distinct types may be requested per batch.
   The `uploads` response array contains the type, upload URL, headers, token,
   expiry and maximum size for each slot.
2. PUT each file to its slot URL with the supplied headers.
3. `POST v2/register/` with the V1 account fields, `password_confirm`, and
   `uploads` containing the four tokens instead of `documents`. Both
   `personal_address` and `business_address` must be valid Region III
   addresses with GPS coordinates. One token is required per document type.
   `role` must be `Bulk_Buyer` and `password_confirm` must match `password`.
   Success is HTTP 201 with `{"user_id": ...}`.

Documents are JPG, PNG or PDF, up to 10 MB each. Upload tokens last one hour;
PUT URLs last ten minutes. The API checks file size, type and signature and
binds the copy to the verified object. Staff application views generate
short-lived links and audit access. No malware scanning is currently provided.
The PUT signature includes the exact declared content length; upload clients
must send that length. Browsers set it automatically when uploading a `File`.
Slot requests are throttled to 60/hour and registration and reapplication to
20/hour using anonymous throttles.

Run `python manage.py purge_rejected_buyer_documents --dry-run` to preview,
then schedule `python manage.py purge_rejected_buyer_documents` daily. It purges
private V2 files at least 90 days after the latest rejection, unless the
document was subsequently approved. It leaves approved files and applications
in place; legacy external document URLs are not controlled by this command.
The command also retries deletion of replaced files that could not be removed
earlier. Failures are reported and require investigation.

If files have been purged, a normal `code-requests/` call cannot reopen the
application. After obtaining and uploading four fresh slots, submit
`POST v2/reapply/` with `username`, `password` and `uploads`. This replaces
the documents and creates a new review request. The sign-in page provides
both the normal code-request and replacement-document flows.

#### Two-way conversations

The following paths are available under each of `/api/farmers/`,
`/api/businesses/` and `/api/logistics/`, with the corresponding role's bearer
token. Only verified, active accounts of different roles can start a private
two-person conversation. The website offers contextual starts from listings
and orders; logistics apps can use delivery participant IDs. The old
`farmer-messages/` and farmer `messages/` endpoints have been removed. Their
existing records remain in the database and are not moved into conversations.
Mobile clients should use the conversation endpoints below.

- `GET conversations/`: conversations, participant name, role, verified flag,
  unread count, and block state.
- `POST conversations/`: `{"recipient_id": 123}` starts or retrieves a pair.
  It returns 201 when created or 200 for an existing pair. Mock buyers are
  created through the farmer mock-buyer endpoint, not this endpoint.
- `GET conversations/<id>/messages/?after=0`: up to 100 messages after the
  supplied message ID, oldest first; use the last ID for the next page.
- `POST conversations/<id>/messages/`: `{"body": "Hello", "uploads": []}`.
  Supply text or at least one image; text is limited to 4,000 characters and
  each message can contain at most five images.
- `POST conversations/<id>/read/`: `{"message_id": 123}` advances the
  caller's read cursor through that conversation's message.
- `POST` / `DELETE conversations/<id>/block/`: block / unblock the other
  participant. A block by either party stops sending in both directions but
  preserves history.
- `POST conversations/<id>/report/`: `{"reason": "..."}` reports the whole
  conversation; the reason is required and limited to 2,000 characters.
  Staff with dashboard reports access can inspect it and its
  images; each conversation or image view is audited.

For each image, `POST conversations/<id>/uploads/` with `content_type` and
byte `size`, PUT to the returned URL, then send its `upload_token` in the
message. JPEG, PNG and WebP are accepted, each up to 5 MB. Tokens are bound
to the sender and conversation and can be used once. For an image ID returned
by the message list, `GET conversations/<id>/images/<image_id>/` returns a
private, five-minute view URL only to participants. Message history is kept;
deleted users appear unavailable. Unread indicators are in-app only.
As with buyer registration uploads, the PUT must use the exact signed length.

Images are not malware-scanned, and messaging has no rate limiting. Address
these limitations and review abuse-handling operations before production use.

### Buyer marketplace and orders

All paths below start with `/api/businesses/`.

- `GET listings/` lists active, unexpired listings with a matching crop calendar,
  available stock, and a nonnegative price.
- `GET delivery-companies/` lists companies whose manager account is verified and
  active. This does not imply the company itself has been approved.
- `GET orders/` lists orders created by this API, including cancelled orders.
- `POST orders/` reserves stock and creates a single-item order:

  ```json
  {
    "listing_id": 1,
    "quantity_kg": "12.50",
    "delivery_date": "2027-01-15",
    "delivery_company_id": 1
  }
  ```

  `delivery_date` and `delivery_company_id` are optional; the date cannot be
  in the past for a new order. Omitting the company
  leaves delivery to be arranged outside this workflow. When a company is chosen,
  the calendar must have a pickup address and the buyer must have a business
  address. The first active business address is used as the destination.
  The current listing price is stored per kilogram, and the total is rounded
  half up to two decimal places. The total is a quote, **not a payment**.
- `POST orders/<order_id>/cancel/` cancels a reservation and restores stock,
  provided it has not been assigned to a trip. A second cancellation is rejected.

Orders have `reservation_status` values `reserved`, `cancelled`, or `delivered`.
The separate legacy `order_status` field is not set by this workflow. Historical
orders without reservations are not shown by this API. Ordering the same listing
twice creates two orders; clients must avoid retrying a request blindly.

#### Retry-safe reservations (V2)

`POST /api/businesses/v2/orders/` accepts the same order fields plus a required
`idempotency_key` (a client-generated UUID). Reuse the same key and order fields
when retrying a submission: a completed request returns the existing order with
HTTP 200 rather than reserving stock again. Reusing the key with different order
fields returns HTTP 409. Generate a new key for each intentional new order.
Keep the key and request fields until the outcome is known, including across a
page reload, so a lost response can be retried safely.

If the buyer already has a reserved order for the same crop type on the same
farm, the endpoint responds with HTTP 409, code
`repeat_order_confirmation_required`, and the matching `order_ids`. To proceed,
resubmit the same request and key with `"confirm_repeat": true`. If either crop
has no recorded type, the endpoint warns conservatively about active reservations
on that farm. Cancelled and delivered reservations do not trigger this warning.
Legacy `orders/` behavior is unchanged; clients using it do not obtain these
protections. Deploy migration `businesses.0005_orderrequest` before using V2.
Simultaneous legacy orders do not participate in V2's per-buyer locking, so a
repeat warning may miss a concurrently created legacy reservation.

### Logistics vehicles and deliveries

All paths below start with `/api/logistics/`.

- `GET vehicles/` and `POST vehicles/` list and create the manager's vehicles.
  Example creation body:

  ```json
  {
    "truck_model": "Truck",
    "plate_number": "ABC-123",
    "max_weight_capacity_kg": "500.00",
    "max_volume_capacity_m3": "10.00",
    "body_type": 1,
    "is_refrigerated": 0
  }
  ```

  `body_type` must be a configured `body_type` ordering value. Boolean-like
  vehicle fields use `0` or `1`. `PATCH vehicles/<vehicle_id>/` updates a vehicle
  and `DELETE vehicles/<vehicle_id>/` soft-deletes it. Neither is allowed while
  that vehicle has a planned or in-transit trip.
- `GET deliveries/` lists only orders explicitly assigned to this company by
  buyers, including their pickup and destination addresses.
- `GET trips/` lists this company's trips. `POST trips/` creates a trip with
  an owned vehicle and one or more unassigned orders:

  ```json
  {"vehicle_id": 1, "order_ids": [1, 2], "eta": "2027-01-15T10:00:00Z"}
  ```

  `eta` is optional. Provide 1–100 distinct order IDs; their supplied order is
  the drop-off sequence.
  The manager is recorded as the driver. The total order weight must fit the
  vehicle; volume is not calculated. There is no automatic routing or dispatch.
- `PATCH trips/<trip_id>/` changes `trip_status` in sequence from `1` (planned)
  to `2` (in transit) to `3` (completed), for example `{"trip_status": 2}`.
  Completing a trip marks its reservations delivered. There is no proof of
  delivery, dispute handling, trip cancellation, or partial delivery.

These APIs do not charge buyers, pay farmers or carriers, provide refunds, or
send notifications. Review these assumptions before using them for real orders.

---

## Mobile API changelog (web farmer portal work)

Historical notes from building the web farmer portal, corrected to reflect the
current implementation. Most V1 endpoints continue
to work; the legacy one-way messaging endpoints have been removed as noted below.
Full payloads are in [API.md](#farmer-api). Base path: `/api/farmers/`.

### Migrations to apply

`manage.py migrate` (farmers 0010 audit action, farmers 0011 farm/crop photos,
farmers 0012 expense date, farmers 0013 listing markup, api 0014 document object
storage, api 0017 conversations, businesses 0005 order requests and 0006 buyer
upload claims, api 0018 mock buyers).

### Buyer portal and conversations

See [buyer and logistics API documentation](#buyer-and-logistics-apis) for private
buyer registration uploads, reapplication after document purge, retry-safe
orders, and two-way conversations across all three roles. The old farmer
`GET messages/` and buyer/logistics `POST farmer-messages/` endpoints have been
removed; their stored records are retained, not migrated into conversations.
Farmer and buyer web dashboards now include Messages;
the logistics messaging interfaces are APIs for the mobile team. Schedule the
document retention command described there.

Optional private mock buyers use `mock-buyers/` and are disabled unless
`ENABLE_MOCK_BUYERS=true`; see [API.md](#farmer-api) for scheduling replies,
deletion semantics, and limitations.

### 1. Registration with image uploads (V2)

- `POST v2/register/upload-urls/` returns presigned R2 upload slots for the
  profile photo and verification documents; the client `PUT`s the files to R2.
- `POST v2/register/` registers using the returned upload tokens instead of URLs.
  V1 `register/` (URL based) is untouched.
- The V2 registration API checks password strength, matching confirmation if
  supplied, field lengths, and farm size 0.1 to 1000 ha (units: hectare,
  square_meter, square_yard); farm house number is optional. The website
  additionally requires password confirmation and validates Region III
  addresses, postal codes and confirmed GPS pins before calling the API.
  Those address checks are not enforced by the V2 registration endpoint itself.
- Postal codes are looked up from the Region III data set
  (`dashboard/static/dashboard/region3_postal_codes.json`) by locality code.
- The `purge_rejected_documents` management command must be scheduled to remove
  private files for accounts with rejected verification status. Its default
  90-day clock begins when the command first observes that status, not at
  rejection. It does not purge external URLs. Even `--dry-run` updates rejection
  timestamps; preview carefully. The command targets rejected-status accounts
  generally, not only farmers.
- Document re-requests by staff: `v2/document-requests/<id>/upload-url/` and
  `v2/document-requests/<id>/submit/`.

### 2. Login, verification code and tokens

- `verify-code/` then `login/` as before. After registration the user is sent to
  login.
- **Fix:** `token/refresh/` returned HTTP 500 (`FieldError: user_id`). It now
  works with rotation and blacklisting (access 15 min, refresh 7 days). Mobile
  refresh was affected by the same bug; retest it.

### 3. Profile

- `GET/PATCH me/` for name and username (unchanged endpoint).
- New `POST v2/me/password/` `{current_password, new_password}`; common/weak
  passwords are rejected by Django validators.
- **Behaviour change:** changing the password through `PATCH me/` or
  `v2/me/password/` now invalidates every existing farmer token. Both responses
  include a new `access` and `refresh`; the app must save them. Tokens issued
  before this release are not bound to a password and are rejected, so every
  farmer has to sign in again once after the deploy.
- New `POST v2/me/phone/` `{phone_number, current_password}`; this signs the
  user out, so the app must send them to login.

### 4. Staff code re-issue

Staff can reissue a previously issued code through the staff dashboard; a
reissue is recorded as `CODE_REISSUED`. Initial issuance is `CODE_ISSUED`.

### 5. Farms (V2)

- `POST v2/farms/` adds a farm (optional `farm_name`, same size rules as V2
  registration, plus Region III address and pin validation). Unlimited farms
  per farmer.
- `GET farms/` now also returns `farm_name` and `photo_url` (additive).
- `PUT/DELETE v2/farms/<id>/photo/` sets or removes the farm photo.

### 6. Crop pictures and growth photos (V2)

- `PUT/DELETE v2/crops/<crop_id>/photo/`: one main picture per crop.
- Stage photos: `GET/POST v2/crops/<crop_id>/stage-photos/`,
  `DELETE v2/crops/<crop_id>/stage-photos/<photo_id>/`. Stages:
  land_preparation, planting, growing, harvesting, packing. Each photo has a
  taken-on date and optional caption. Max 10 per crop per stage.
- `listings/` and `crops/` gain `image_url` (additive).
- Buyer listing responses gain `image_url` and `stage_photos` (additive; ignore
  unknown keys). Stage photos belong to the crop, so every listing of the same
  crop shows the same photos.

### 7. Upload flow and limits (all photos)

1. `POST v2/uploads/` `{purpose, content_type, size}` gives `upload_url`,
   `upload_headers`, `upload_token`.
2. `PUT` the bytes to `upload_url` with `upload_headers` (no bearer token).
3. Send `upload_token` to the attach endpoint.

JPEG, PNG or WebP, max 5 MB, content must match the type. Tokens last 1 hour and
are tied to the user and purpose. View URLs expire after 5 minutes; refetch
instead of caching. When storage is not configured, URLs are `null` and slot
requests return 503.

### 8. Calendars

Existing `listings/<id>/calendar/` GET/PATCH is used by the web (add/edit
calendar, packing days, expected quantity, delivery date). No change.

### 9. Listing operating expenses

- `GET/POST listings/<listing_id>/expenses/` lists and adds expenses as before.
  Responses now include the additive `expense_date` field (`YYYY-MM-DD` or
  `null`); POST accepts this optional field so older mobile clients still work.
- `PATCH listings/<listing_id>/expenses/<expense_id>/` updates `tag`, `amount`
  and/or `expense_date` (`null` clears the date). `DELETE` permanently deletes
  the expense and returns 204. Both are limited to the farmer's own listing.
- Existing expenses have no recorded date after migration. The web form requires
  a date for new entries but permits editing an older undated entry without
  inventing a date. Expenses are per listing and do not change listing prices.
- The web form defaults new expense dates to the device's local date. The web
  dashboard uses `GET listings/<listing_id>/pricing/` for the server-calculated
  suggestion and `PATCH` with `{"markup_per_kg": "2.50"}` to save a fixed peso
  markup per kg. It is stored per listing, shared across devices, and does not
  change the listing price. Existing listings start at zero; previous
  browser-only markups must be re-entered. The response includes decimal-string
  markup, expense total, expected kilograms and suggested price; the suggestion
  is `null` with `unavailable_reason` (`no_expenses` or `missing_quantity`) if
  prerequisites are missing. See [API.md](#farmer-api) for calculation and limits.

### Staff web changes (no app impact)

Farmer detail page shows profile photo, documents, farm and crop photos, and
stage photos via `dashboard/farmer-photos/<kind>/<id>/`.
