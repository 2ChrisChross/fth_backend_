# Buyer and logistics APIs

These endpoints are an initial backend workflow, not a payment or delivery
platform. They use JSON and require an `Authorization: Bearer <access>` header
except for registration, verification, login, and refresh.

Run `python manage.py migrate` before using the new endpoints. The migrations
add order-reservation and delivery-assignment tables without altering existing
orders.

## Accounts

For buyers use `/api/businesses/`; for logistics managers use `/api/logistics/`.
Each base URL provides:

- `POST register/`: creates a pending account and staff verification request.
  Required fields are defined in the respective registration serializers.
- `POST verify-code/`: submit `{"phone_number": "...", "verification_code": "..."}`.
  New accounts can verify only after staff review, issue a code, and record
  mailing. Issued codes expire after 14 days and are single-use.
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

### Buyer registration with private uploads (V2)

The buyer website is at `/users/frontend_access/businesses/`. The V1
URL-based registration endpoint remains available. The website uses:

1. `POST v2/register/upload-urls/` with `{"files": [{"doc_type":
   "birth_certificate", "content_type": "image/png", "size": 1234}]}`. Document
   types are `birth_certificate`, `business_utility_bill`, `business_permit`,
   and `national_id`. Each slot contains an upload URL, headers and token.
2. PUT each file to its slot URL with the supplied headers.
3. `POST v2/register/` with the V1 account fields, `password_confirm`, and
   `uploads` containing the four tokens instead of `documents`. Both
   `personal_address` and `business_address` must be valid Region III
   addresses with GPS coordinates. One token is required per document type.

Documents are JPG, PNG or PDF, up to 10 MB each. Upload tokens last one hour;
PUT URLs last ten minutes. The API checks file size, type and signature and
binds the copy to the verified object. Staff application views generate
short-lived links and audit access. No malware scanning is currently provided.
The PUT signature includes the exact declared content length; upload clients
must send that length. Browsers set it automatically when uploading a `File`.

Run `python manage.py purge_rejected_buyer_documents --dry-run` to preview,
then schedule `python manage.py purge_rejected_buyer_documents` daily. It purges
private V2 files at least 90 days after the latest rejection, unless the
document was subsequently approved. It leaves approved files and applications
in place; legacy external document URLs are not controlled by this command.
Failures are reported and require investigation.

If files have been purged, a normal `code-requests/` call cannot reopen the
application. After obtaining and uploading four fresh slots, submit
`POST v2/reapply/` with `username`, `password` and `uploads`. This replaces
the documents and creates a new review request. The sign-in page provides
both the normal code-request and replacement-document flows.

### Two-way conversations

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
- `GET conversations/<id>/messages/?after=0`: up to 100 messages after the
  supplied message ID, oldest first; use the last ID for the next page.
- `POST conversations/<id>/messages/`: `{"body": "Hello", "uploads": []}`.
  Supply text or at least one image; at most five images per message.
- `POST conversations/<id>/read/`: `{"message_id": 123}` advances the
  caller's read cursor through that conversation's message.
- `POST` / `DELETE conversations/<id>/block/`: block / unblock the other
  participant. A block by either party stops sending in both directions but
  preserves history.
- `POST conversations/<id>/report/`: `{"reason": "..."}` reports the whole
  conversation. Staff with dashboard reports access can inspect it and its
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

## Buyer marketplace and orders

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

  `delivery_date` and `delivery_company_id` are optional. Omitting the company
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

### Retry-safe reservations (V2)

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

## Logistics vehicles and deliveries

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

  `eta` is optional. The supplied order of IDs is the drop-off sequence.
  The manager is recorded as the driver. The total order weight must fit the
  vehicle; volume is not calculated. There is no automatic routing or dispatch.
- `PATCH trips/<trip_id>/` changes `trip_status` in sequence from `1` (planned)
  to `2` (in transit) to `3` (completed), for example `{"trip_status": 2}`.
  Completing a trip marks its reservations delivered. There is no proof of
  delivery, dispute handling, trip cancellation, or partial delivery.

These APIs do not charge buyers, pay farmers or carriers, provide refunds, or
send notifications. Review these assumptions before using them for real orders.
