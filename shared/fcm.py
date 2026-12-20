"""Firebase Cloud Messaging, through its HTTP v1 API (capstone ticket 35,
ADR 0010).

The only module that knows FCM's URLs, message format and errors; the rest
of Farm to Home pushes through ``shared/push.py``. It signs in as the
owner's Firebase service account (ticket 38): it signs a JWT with the
account's private key (RS256), trades it at Google's token endpoint for an
access token, keeps that token until shortly before it expires, and sends
each push to ``projects/<project_id>/messages:send``.

Signing needs the ``cryptography`` library, which is not in requirements.txt
yet (ADR 0010): without it the adapter refuses to start, and push stays off,
which is logged. Add it in the same change that sets the service account.

Log lines never contain the private key, the access token or device tokens.
"""

import base64
import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

from .push import InvalidToken, PushFailed, PushUnavailable

logger = logging.getLogger(__name__)
NAME = "fcm"
# Pushes go out in the request, after commit: keep a slow FCM short.
TIMEOUT_SECONDS = 5
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token"
SEND_URL = "https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
ASSERTION_SECONDS = 3600
# An access token this close to expiry is not used.
EXPIRY_MARGIN_SECONDS = 60
# FCM's answers that mean the token will never work again (FCM docs,
# "Manage FCM registration tokens").
GONE_ERRORS = {"UNREGISTERED", "SENDER_ID_MISMATCH"}
REQUIRED_FIELDS = ("project_id", "private_key", "client_email")

_access_tokens = {}
_lock = threading.Lock()


def forget_access_tokens():
    with _lock:
        _access_tokens.clear()


def service_account():
    """The service account from FCM_SERVICE_ACCOUNT_JSON or the file named by
    FCM_SERVICE_ACCOUNT_FILE, or PushUnavailable."""
    text = getattr(settings, "FCM_SERVICE_ACCOUNT_JSON", "")
    path = getattr(settings, "FCM_SERVICE_ACCOUNT_FILE", "")
    if not text and not path:
        raise PushUnavailable("Push is off: no FCM service account is set.")
    try:
        if not text:
            with open(path, encoding="utf-8") as file:
                text = file.read()
        credentials = json.loads(text)
    except (OSError, ValueError) as error:
        # The error's type only: its text could quote the key.
        logger.warning(
            "The FCM service account could not be read (%s); push is off",
            type(error).__name__,
        )
        raise PushUnavailable("Push is off: the FCM service account is unusable.")
    missing = [
        field
        for field in REQUIRED_FIELDS
        if not isinstance(credentials, dict) or not credentials.get(field)
    ]
    if missing:
        logger.warning(
            "The FCM service account lacks %s; push is off", ", ".join(missing)
        )
        raise PushUnavailable("Push is off: the FCM service account is unusable.")
    return credentials


def provider_from_settings():
    return FcmProvider(service_account())


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def error_details(error):
    """``(FCM error code, fields named as wrong)`` from a refusal's body."""
    try:
        body = json.loads(error.read().decode(errors="replace"))
        details = body["error"].get("details") or []
    except ValueError, KeyError, TypeError, AttributeError:
        return "", []
    code, fields = "", []
    for detail in details:
        if not isinstance(detail, dict):
            continue
        code = detail.get("errorCode") or code
        for violation in detail.get("fieldViolations") or []:
            if isinstance(violation, dict):
                fields.append(violation.get("field") or "")
    return code, fields


class FcmProvider:
    name = NAME

    def __init__(self, credentials):
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding
        except ImportError:
            logger.warning(
                "The FCM adapter needs the cryptography library; push is off"
            )
            raise PushUnavailable(
                "Push is off: the FCM adapter needs the cryptography library "
                "(add it to requirements.txt, ADR 0010)."
            ) from None
        self._hashes, self._padding = hashes, padding
        self._serialization = serialization
        self.project_id = credentials["project_id"]
        self.client_email = credentials["client_email"]
        self.private_key = credentials["private_key"]
        self.private_key_id = credentials.get("private_key_id") or ""
        self.token_uri = credentials.get("token_uri") or DEFAULT_TOKEN_URI

    def _assertion(self):
        now = int(time.time())
        header = {"alg": "RS256", "typ": "JWT"}
        if self.private_key_id:
            header["kid"] = self.private_key_id
        claims = {
            "iss": self.client_email,
            "scope": SCOPE,
            "aud": self.token_uri,
            "iat": now,
            "exp": now + ASSERTION_SECONDS,
        }
        signing_input = ".".join(
            b64(json.dumps(part, separators=(",", ":")).encode())
            for part in (header, claims)
        )
        try:
            key = self._serialization.load_pem_private_key(
                self.private_key.encode(), password=None
            )
            signature = key.sign(
                signing_input.encode(), self._padding.PKCS1v15(), self._hashes.SHA256()
            )
        except (ValueError, TypeError, AttributeError) as error:
            raise PushFailed("The FCM private key cannot sign.") from error
        return f"{signing_input}.{b64(signature)}"

    def _access_token(self):
        with _lock:
            cached = _access_tokens.get(self.client_email)
        if cached and cached[1] - EXPIRY_MARGIN_SECONDS > time.time():
            return cached[0]
        request = urllib.request.Request(
            self.token_uri,
            data=urllib.parse.urlencode(
                {
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": self._assertion(),
                }
            ).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                data = json.loads(response.read().decode())
            token = data["access_token"]
            expires_at = time.time() + int(data.get("expires_in") or 0)
        except urllib.error.HTTPError as error:
            logger.warning("FCM sign-in refused (%s)", error.code)
            raise PushFailed("FCM refused the service account.") from error
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as error:
            logger.warning("FCM sign-in unreachable: %s", type(error).__name__)
            raise PushFailed("FCM sign-in is unavailable.") from error
        with _lock:
            _access_tokens[self.client_email] = (token, expires_at)
        return token

    def send(self, token, title, body, data):
        notification = {"title": title}
        if body:
            notification["body"] = body
        message = {
            "token": token,
            "notification": notification,
            "data": dict(data),
            # Ring on a closed app, with the phone's default sound.
            "android": {"priority": "high", "notification": {"sound": "default"}},
            "apns": {"payload": {"aps": {"sound": "default"}}},
        }
        request = urllib.request.Request(
            SEND_URL.format(project_id=urllib.parse.quote(self.project_id, safe="")),
            data=json.dumps({"message": message}).encode(),
            headers={
                "Authorization": f"Bearer {self._access_token()}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode()).get("name", "")
        except urllib.error.HTTPError as error:
            code, fields = error_details(error)
            if code in GONE_ERRORS or (
                code == "INVALID_ARGUMENT" and "message.token" in fields
            ):
                raise InvalidToken(code) from error
            if error.code == 401:
                with _lock:
                    _access_tokens.pop(self.client_email, None)
            logger.warning("FCM refused a push (%s %s)", error.code, code)
            raise PushFailed("FCM refused the push.") from error
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            logger.warning("FCM unreachable: %s", type(error).__name__)
            raise PushFailed("FCM is unavailable.") from error
