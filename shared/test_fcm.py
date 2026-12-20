"""The FCM adapter (capstone ticket 35, ADR 0010), with Google's two
endpoints answered by a stand-in for ``urlopen``: tests never reach FCM."""

import base64
import io
import json
import os
import sys
import tempfile
import urllib.error
import urllib.parse
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from shared import fcm
from shared.push import InvalidToken, PushFailed, PushUnavailable

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
except ImportError:  # pragma: no cover - the library comes with ticket 38
    rsa = None

TOKEN_URI = "https://oauth2.googleapis.com/token"
SEND_URL = "https://fcm.googleapis.com/v1/projects/fth-test/messages:send"
DEVICE = "fGx1:APA91bH-phone-one_token"
PEM_START = "-----BEGIN PRIVATE KEY-----"


def unpadded(segment):
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


class Answer:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def refusal(url, code, status, error_code=None, field=None):
    details = []
    if error_code:
        details.append(
            {
                "@type": "type.googleapis.com/google.firebase.fcm.v1.FcmError",
                "errorCode": error_code,
            }
        )
    if field:
        details.append(
            {
                "@type": "type.googleapis.com/google.rpc.BadRequest",
                "fieldViolations": [{"field": field, "description": "Invalid"}],
            }
        )
    body = {"error": {"code": code, "message": "refused", "status": status}}
    body["error"]["details"] = details
    return urllib.error.HTTPError(
        url, code, status, {}, io.BytesIO(json.dumps(body).encode())
    )


@skipUnless(rsa is not None, "The FCM adapter needs the cryptography library")
class FcmAdapterTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.credentials = {
            "type": "service_account",
            "project_id": "fth-test",
            "private_key_id": "key-1",
            "private_key": cls.key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ).decode(),
            "client_email": "push@fth-test.iam.gserviceaccount.com",
            "token_uri": TOKEN_URI,
        }

    def setUp(self):
        fcm.forget_access_tokens()
        self.addCleanup(fcm.forget_access_tokens)
        self.requests = []
        self.answers = []
        urlopen = patch("shared.fcm.urllib.request.urlopen", side_effect=self.answer)
        urlopen.start()
        self.addCleanup(urlopen.stop)

    def answer(self, request, timeout=None):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Answer(answer)

    def access_token(self, token="ya29.first", expires_in=3599):
        return {"access_token": token, "expires_in": expires_in, "token_type": "Bearer"}

    def provider(self):
        return fcm.FcmProvider(self.credentials)

    def test_a_push_signs_in_with_the_service_account_and_sends_a_v1_message(self):
        self.answers = [
            self.access_token(),
            {"name": "projects/fth-test/messages/0:1"},
        ]

        name = self.provider().send(
            DEVICE, "Order #12 was accepted", "Pay", {"order_id": "12"}
        )

        self.assertEqual(name, "projects/fth-test/messages/0:1")
        sign_in, push = self.requests
        self.assertEqual(sign_in.full_url, TOKEN_URI)
        form = urllib.parse.parse_qs(sign_in.data.decode())
        self.assertEqual(
            form["grant_type"], ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
        )
        header, claims, signature = form["assertion"][0].split(".")
        self.assertEqual(
            json.loads(unpadded(header)),
            {"alg": "RS256", "typ": "JWT", "kid": "key-1"},
        )
        claims_data = json.loads(unpadded(claims))
        self.assertEqual(claims_data["iss"], "push@fth-test.iam.gserviceaccount.com")
        self.assertEqual(
            claims_data["scope"], "https://www.googleapis.com/auth/firebase.messaging"
        )
        self.assertEqual(claims_data["aud"], TOKEN_URI)
        self.assertEqual(claims_data["exp"] - claims_data["iat"], 3600)
        # Raises if the signature is not the service account's.
        self.key.public_key().verify(
            unpadded(signature),
            f"{header}.{claims}".encode(),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )

        self.assertEqual(push.full_url, SEND_URL)
        self.assertEqual(push.get_method(), "POST")
        self.assertEqual(push.get_header("Authorization"), "Bearer ya29.first")
        message = json.loads(push.data)["message"]
        self.assertEqual(message["token"], DEVICE)
        self.assertEqual(
            message["notification"], {"title": "Order #12 was accepted", "body": "Pay"}
        )
        self.assertEqual(message["data"], {"order_id": "12"})

    def test_the_access_token_is_reused_until_it_nearly_expires(self):
        self.answers = [
            self.access_token(),
            {"name": "one"},
            {"name": "two"},
            self.access_token("ya29.second", expires_in=30),
            {"name": "three"},
            self.access_token("ya29.third"),
            {"name": "four"},
        ]
        self.provider().send(DEVICE, "One", "", {})
        self.provider().send(DEVICE, "Two", "", {})
        self.assertEqual(len(self.requests), 3)

        fcm.forget_access_tokens()
        self.provider().send(DEVICE, "Three", "", {})
        # 30 seconds left is too close to expiry: sign in again.
        self.provider().send(DEVICE, "Four", "", {})

        self.assertEqual(
            [request.full_url for request in self.requests],
            [TOKEN_URI, SEND_URL, SEND_URL, TOKEN_URI, SEND_URL, TOKEN_URI, SEND_URL],
        )
        self.assertEqual(
            self.requests[-1].get_header("Authorization"), "Bearer ya29.third"
        )

    def test_an_empty_body_is_left_out(self):
        self.answers = [self.access_token(), {"name": "one"}]
        self.provider().send(DEVICE, "Your account is verified", "", {})
        message = json.loads(self.requests[1].data)["message"]
        self.assertEqual(message["notification"], {"title": "Your account is verified"})

    def test_tokens_fcm_no_longer_knows_are_invalid(self):
        for code, status, error_code, field in (
            (404, "NOT_FOUND", "UNREGISTERED", None),
            (400, "INVALID_ARGUMENT", "INVALID_ARGUMENT", "message.token"),
            (403, "PERMISSION_DENIED", "SENDER_ID_MISMATCH", None),
        ):
            with self.subTest(error_code):
                self.answers = [
                    self.access_token(),
                    refusal(SEND_URL, code, status, error_code, field),
                ]
                fcm.forget_access_tokens()
                with self.assertRaises(InvalidToken):
                    self.provider().send(DEVICE, "Title", "", {})

    def test_other_refusals_fail_without_calling_the_token_invalid(self):
        for code, status, error_code, field in (
            (400, "INVALID_ARGUMENT", "INVALID_ARGUMENT", "message.data"),
            (503, "UNAVAILABLE", "UNAVAILABLE", None),
            (429, "RESOURCE_EXHAUSTED", "QUOTA_EXCEEDED", None),
        ):
            with self.subTest(error_code):
                self.answers = [
                    self.access_token(),
                    refusal(SEND_URL, code, status, error_code, field),
                ]
                fcm.forget_access_tokens()
                with self.assertRaises(PushFailed) as raised:
                    self.provider().send(DEVICE, "Title", "", {})
                self.assertNotIsInstance(raised.exception, InvalidToken)

    def test_a_refused_access_token_is_forgotten(self):
        self.answers = [
            self.access_token(),
            refusal(SEND_URL, 401, "UNAUTHENTICATED"),
            self.access_token("ya29.second"),
            {"name": "two"},
        ]
        with self.assertRaises(PushFailed):
            self.provider().send(DEVICE, "One", "", {})
        self.provider().send(DEVICE, "Two", "", {})
        self.assertEqual(
            self.requests[-1].get_header("Authorization"), "Bearer ya29.second"
        )

    def test_a_failed_sign_in_fails_the_push(self):
        self.answers = [refusal(TOKEN_URI, 400, "invalid_grant")]
        with self.assertRaises(PushFailed):
            self.provider().send(DEVICE, "One", "", {})
        self.answers = [urllib.error.URLError("no network")]
        with self.assertRaises(PushFailed):
            self.provider().send(DEVICE, "One", "", {})

    def test_the_service_account_comes_from_a_setting_or_a_file(self):
        with override_settings(
            FCM_SERVICE_ACCOUNT_JSON=json.dumps(self.credentials),
            FCM_SERVICE_ACCOUNT_FILE="",
        ):
            self.assertEqual(fcm.provider_from_settings().project_id, "fth-test")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "service-account.json")
            with open(path, "w", encoding="utf-8") as file:
                json.dump(self.credentials, file)
            with override_settings(
                FCM_SERVICE_ACCOUNT_JSON="", FCM_SERVICE_ACCOUNT_FILE=path
            ):
                self.assertEqual(fcm.provider_from_settings().project_id, "fth-test")


class FcmSettingsTests(SimpleTestCase):
    """Without a usable service account push is off, never an error."""

    @override_settings(FCM_SERVICE_ACCOUNT_JSON="", FCM_SERVICE_ACCOUNT_FILE="")
    def test_without_credentials_push_is_off(self):
        with self.assertRaisesMessage(PushUnavailable, "Push is off"):
            fcm.provider_from_settings()

    def test_unusable_credentials_turn_push_off_with_a_warning(self):
        for settings in (
            # Cut short: not JSON, and the error must not quote it.
            {"FCM_SERVICE_ACCOUNT_JSON": '{"private_key": "' + PEM_START},
            {"FCM_SERVICE_ACCOUNT_JSON": json.dumps({"project_id": "fth-test"})},
            {"FCM_SERVICE_ACCOUNT_FILE": os.path.join("no", "such", "file.json")},
        ):
            with (
                self.subTest(settings),
                override_settings(
                    **{
                        "FCM_SERVICE_ACCOUNT_JSON": "",
                        "FCM_SERVICE_ACCOUNT_FILE": "",
                        **settings,
                    }
                ),
            ):
                with self.assertLogs("shared.fcm", "WARNING") as logs:
                    with self.assertRaises(PushUnavailable):
                        fcm.provider_from_settings()
                self.assertNotIn("BEGIN PRIVATE KEY", logs.output[0])

    def test_without_the_cryptography_library_the_adapter_refuses_to_start(self):
        credentials = {
            "project_id": "fth-test",
            "private_key": PEM_START,
            "client_email": "push@fth-test.iam.gserviceaccount.com",
        }
        hidden = {
            name: None
            for name in [*sys.modules, "cryptography"]
            if name.split(".")[0] == "cryptography"
        }
        with patch.dict("sys.modules", hidden):
            with self.assertRaisesMessage(PushUnavailable, "cryptography"):
                fcm.FcmProvider(credentials)

    @override_settings(PUSH_PROVIDER="fcm", FCM_SERVICE_ACCOUNT_JSON="")
    def test_the_port_reports_fcm_without_credentials_as_off(self):
        from shared.push import get_provider, push_available

        with self.assertRaises(PushUnavailable):
            get_provider()
        self.assertIs(push_available(), False)
