import os
import uuid

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError
from django.core import signing

REQUIRED_VARIABLES = (
    "R2_ACCOUNT_ID",
    "R2_ACCESS_KEY_ID",
    "R2_SECRET_ACCESS_KEY",
    "R2_BUCKET_NAME",
    "R2_ENDPOINT_URL",
)
ALLOWED_CONTENT_TYPES = {
    "image/jpeg": ("jpg", b"\xff\xd8\xff"),
    "image/png": ("png", b"\x89PNG\r\n\x1a\n"),
    "application/pdf": ("pdf", b"%PDF-"),
}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
IMAGE_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
MAX_IMAGE_BYTES = 5 * 1024 * 1024
UPLOAD_URL_SECONDS = 600
UPLOAD_TOKEN_SECONDS = 3600
VIEW_URL_SECONDS = 300
PENDING_PREFIX = "pending/"
PROFILE_PHOTO = "Profile_Photo"
TOKEN_SALT = "farmers.r2.upload"


class R2NotConfigured(Exception):
    pass


class UploadError(Exception):
    pass


def missing_variables():
    return [name for name in REQUIRED_VARIABLES if not os.environ.get(name)]


def bucket_name():
    return os.environ["R2_BUCKET_NAME"]


def get_client():
    missing = missing_variables()
    if missing:
        raise R2NotConfigured(f"Missing environment variables: {', '.join(missing)}")
    return boto3.client(
        "s3",
        endpoint_url=os.environ["R2_ENDPOINT_URL"],
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
        config=Config(signature_version="s3v4"),
    )


def _presigned_slot(key, content_type, size, claims, limit, bind_size=False):
    client = get_client()
    params = {"Bucket": bucket_name(), "Key": key, "ContentType": content_type}
    if bind_size:
        params["ContentLength"] = size
    url = client.generate_presigned_url(
        "put_object",
        Params=params,
        ExpiresIn=UPLOAD_URL_SECONDS,
    )
    token = signing.dumps(
        {"k": key, "c": content_type, "s": size, **claims}, salt=TOKEN_SALT
    )
    return {
        "upload_url": url,
        "upload_headers": {"Content-Type": content_type},
        "upload_token": token,
        "expires_in": UPLOAD_URL_SECONDS,
        "max_bytes": limit,
    }


def _check_size(size, limit):
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise UploadError("Provide the file size in bytes.")
    if size > limit:
        raise UploadError(f"Files must be {limit // (1024 * 1024)} MB or smaller.")


def check_document(doc_type, content_type, size):
    """A registration document's type and size, before it is stored."""
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise UploadError("Only JPG, PNG or PDF files are allowed.")
    if doc_type == PROFILE_PHOTO and not content_type.startswith("image/"):
        raise UploadError("The profile photo must be a JPG or PNG image.")
    _check_size(size, MAX_UPLOAD_BYTES)


def create_upload_slot(doc_type, content_type, size, bind_size=False):
    """Issue a presigned PUT for one file plus a signed token naming the object."""
    check_document(doc_type, content_type, size)
    extension = ALLOWED_CONTENT_TYPES[content_type][0]
    key = f"{PENDING_PREFIX}{uuid.uuid4()}.{extension}"
    slot = _presigned_slot(
        key, content_type, size, {"d": doc_type}, MAX_UPLOAD_BYTES, bind_size
    )
    return {"doc_type": doc_type, **slot}


def create_image_slot(purpose, user_id, content_type, size, bind_size=False):
    """Issue a presigned PUT for a farm, crop or stage photo owned by one farmer."""
    if content_type not in IMAGE_TYPES:
        raise UploadError("Only JPG, PNG or WebP images are allowed.")
    _check_size(size, MAX_IMAGE_BYTES)
    key = f"{PENDING_PREFIX}{uuid.uuid4()}.{IMAGE_TYPES[content_type]}"
    slot = _presigned_slot(
        key,
        content_type,
        size,
        {"d": purpose, "u": user_id},
        MAX_IMAGE_BYTES,
        bind_size,
    )
    return {"purpose": purpose, **slot}


def read_upload_token(token):
    try:
        data = signing.loads(
            str(token or ""), salt=TOKEN_SALT, max_age=UPLOAD_TOKEN_SECONDS
        )
        return {
            "key": data["k"],
            "doc_type": data["d"],
            "content_type": data["c"],
            "size": data["s"],
            "user_id": data.get("u"),
        }
    except (signing.BadSignature, KeyError, TypeError) as exc:
        raise UploadError("Upload token is invalid or expired.") from exc


def content_matches(content_type, header):
    """True when a file's first bytes are those of its claimed type."""
    return _matches_type(content_type, header)


def put_object(key, body, content_type):
    """Store a file the server received itself (Staff uploads, ticket 19)."""
    get_client().put_object(
        Bucket=bucket_name(), Key=key, Body=body, ContentType=content_type
    )


def _matches_type(content_type, header):
    if content_type == "image/webp":
        return header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    if content_type in ALLOWED_CONTENT_TYPES:
        return header.startswith(ALLOWED_CONTENT_TYPES[content_type][1])
    return False


def verify_upload(payload, require_stable=False):
    """Confirm the object exists and matches what the token promised."""
    client = get_client()
    key = payload["key"]
    try:
        head = client.head_object(Bucket=bucket_name(), Key=key)
        start = client.get_object(Bucket=bucket_name(), Key=key, Range="bytes=0-15")
        header = start["Body"].read()
    except ClientError as exc:
        raise UploadError("A document was not uploaded. Upload it again.") from exc
    except BotoCoreError as exc:
        raise UploadError("Document storage is unavailable. Try again.") from exc
    if head["ContentLength"] != payload["size"]:
        raise UploadError("Uploaded file size does not match.")
    if head.get("ContentType") != payload["content_type"]:
        raise UploadError("Uploaded file type does not match.")
    if not _matches_type(payload["content_type"], header):
        raise UploadError("An uploaded file does not match its file type.")
    if require_stable:
        etag = head.get("ETag")
        if not etag or start.get("ETag") != etag:
            raise UploadError("The uploaded file changed. Upload it again.")
        return etag


def copy_object(source_key, destination_key, expected_etag=None, content_type=None):
    client = get_client()
    params = {
        "Bucket": bucket_name(),
        "Key": destination_key,
        "CopySource": {"Bucket": bucket_name(), "Key": source_key},
    }
    if expected_etag is not None:
        params["CopySourceIfMatch"] = expected_etag
    if content_type is not None:
        params["MetadataDirective"] = "REPLACE"
        params["ContentType"] = content_type
    try:
        client.copy_object(**params)
    except ClientError as exc:
        if expected_etag is not None and exc.response.get("ResponseMetadata", {}).get(
            "HTTPStatusCode"
        ) in (404, 412):
            raise UploadError("The uploaded file changed. Upload it again.") from exc
        raise


def delete_object(key):
    get_client().delete_object(Bucket=bucket_name(), Key=key)


def presigned_view_url(key):
    return get_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket_name(), "Key": key},
        ExpiresIn=VIEW_URL_SECONDS,
    )


def safe_view_url(key):
    """A short-lived link, or None when there is no key or storage is not set up."""
    if not key:
        return None
    try:
        return presigned_view_url(key)
    except R2NotConfigured:
        return None
