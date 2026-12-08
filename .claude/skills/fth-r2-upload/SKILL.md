---
name: fth-r2-upload
description: Add a new file or image upload to the Farm to Home backend using the Cloudflare R2 presigned-upload pattern in farmers/r2.py (slot, then direct PUT, then verify, then copy to a permanent key). Use for any new document, photo or attachment feature.
---

# Add an R2 upload

Files never pass through Django. Reuse `farmers/r2.py`, and don't create a
second S3 client.

## The pattern

1. **Slot endpoint.** Validate the purpose, `content_type` and `size`, then call
   one of:
   - `r2.create_upload_slot(doc_type, content_type, size, bind_size=True)` for
     documents (jpeg/png/pdf, up to 10 MB);
   - `r2.create_image_slot(purpose, user_id, content_type, size, bind_size=True)`
     for images (jpeg/png/webp, up to 5 MB, token tied to the user).

   It returns a presigned PUT (`upload_url`, `upload_headers`), an
   `upload_token` (signed, valid 1 h) and `max_bytes`. The object lands in
   `pending/<uuid>.<ext>`.
2. **Client** PUTs the file straight to R2, with the exact `Content-Type`.
3. **Claim endpoint.** Receives `upload_token`(s), then:
   - decodes the token with `r2.read_upload_token(token)` and checks that its
     purpose/doc type and user match this request;
   - calls `r2.verify_upload(payload, require_stable=True)` (HEAD + range GET:
     size, type, magic bytes, ETag);
   - inside `transaction.atomic()`: `r2.copy_object(source, dest, expected_etag=..., content_type=...)` to a
     **permanent key** (it passes `CopySourceIfMatch` on the verified ETag), and saves only the
     **key**, never a URL;
   - on any failure, deletes the copies it made. On success, deletes the
     `pending/` object.
   - Rejects a token that is reused (use a unique `upload_key` column, as in
     `BuyerDocumentUpload` and `MessageImage`).
4. **Viewing.** Return `r2.safe_view_url(key)` (presigned GET, 5 min) only after
   an ownership or permission check. For staff views, write a `DOCUMENT_VIEWED`
   audit entry.
5. **Replacing or deleting.** Only delete the old object (`r2.delete_object`)
   after the database commit succeeds, then clear the key.

## Key layout (keep it consistent)

```
farmers/<uid>/<doctype>/<uuid>.<ext>
farmers/<uid>/requests/<request_id>/…
farmers/<uid>/farms/<farm_id>/…
farmers/<uid>/crops/<crop_id>/[<stage>/]…
businesses/<uid>/documents/…
messages/<conversation_id>/…
```

## Errors and limits

| Condition | Response |
|---|---|
| `r2.UploadError` | 400 |
| `r2.R2NotConfigured` | 503 |
| Uniqueness race | 409 |

- Add a throttle to both the slot and claim endpoints (see `PhotoThrottle`,
  `UploadThrottle`).
- If a rejected user's files must be deleted, extend the purge commands
  (`purge_rejected_documents`, `purge_rejected_buyer_documents`) instead of
  using R2 lifecycle rules, because the rejection date lives in the database.

## Test

- Mock the boto3 client, as `farmers/test_r2_uploads.py` does. Test: wrong
  type, wrong size, a token from another user or purpose, a reused token,
  cleanup when a copy fails.
- `python manage.py check_r2` runs a real round trip against the configured
  dev bucket, and only works if the user has set the `R2_*` env vars.

Then run `fth-update-docs` (ARCHITECTURE.md §8, plus the feature's section).
