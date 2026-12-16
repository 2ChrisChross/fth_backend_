import os
import subprocess
import sys
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.core.management import call_command
from django.http import JsonResponse
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.views import APIView

from businesses import views as buyer_views
from farmers import views as farmer_views
from farmers.models import FarmerRevokedRefreshToken
from farmers.tokens import fresh_tokens
from movers import views as movers_views
from payments.my_payouts import FarmerPayoutsView, MoverPayoutsView
from shared.account_api import BuyerProfileView, MoverProfileView
from shared.models import User
from shared.payout_numbers import FarmerPayoutNumberView, MoverPayoutNumberView
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


def rates(**overrides):
    merged = {**settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], **overrides}
    return override_settings(
        REST_FRAMEWORK={**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": merged}
    )


class ThrottleTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.addCleanup(cache.clear)

    def post_many(self, url, payloads, **extra):
        return [
            self.client.post(url, payload, format="json", **extra).status_code
            for payload in payloads
        ]


class LoginThrottleTests(ThrottleTestCase):
    @rates(login_account="3/hour", login_ip="1000/hour")
    def test_farmer_login_is_limited_per_username(self):
        codes = self.post_many(
            "/api/farmers/login/", [{"username": "Alice", "password": "x"}] * 4
        )
        self.assertEqual(codes, [401, 401, 401, 429])
        # The limit is per account (case-insensitive), not global.
        other = self.client.post(
            "/api/farmers/login/", {"username": "bob", "password": "x"}, format="json"
        )
        self.assertEqual(other.status_code, 401)
        same = self.client.post(
            "/api/farmers/login/", {"username": "ALICE", "password": "x"}, format="json"
        )
        self.assertEqual(same.status_code, 429)

    @rates(login_account="1000/hour", login_ip="2/hour")
    def test_buyer_and_movers_login_are_limited_per_ip(self):
        for url in ("/api/businesses/login/", "/api/movers/login/"):
            with self.subTest(url=url):
                cache.clear()
                codes = self.post_many(
                    url,
                    [{"username": f"user{i}", "password": "x"} for i in range(3)],
                )
                self.assertEqual(codes, [401, 401, 429])

    @rates(login_ip="2/hour")
    def test_ip_limit_uses_the_address_added_by_the_proxy(self):
        # With NUM_PROXIES=1 a client cannot dodge the limit by sending its own
        # X-Forwarded-For entries: only the last (proxy-added) one counts.
        codes = [
            self.client.post(
                "/api/farmers/login/",
                {"username": f"u{i}", "password": "x"},
                format="json",
                HTTP_X_FORWARDED_FOR=f"10.0.0.{i}, 203.0.113.7",
            ).status_code
            for i in range(3)
        ]
        self.assertEqual(codes, [401, 401, 429])


class CodeThrottleTests(ThrottleTestCase):
    @rates(code_account="2/hour", code_ip="1000/hour")
    def test_verify_code_is_limited_per_phone_number(self):
        for url in (
            "/api/farmers/verify-code/",
            "/api/businesses/verify-code/",
            "/api/movers/verify-code/",
        ):
            with self.subTest(url=url):
                cache.clear()
                payload = {
                    "phone_number": "09170000000",
                    "verification_code": "AAAA2222",
                }
                codes = self.post_many(url, [payload] * 3)
                self.assertEqual(codes[-1], 429)
                self.assertNotIn(429, codes[:2])

    @rates(code_ip="2/hour", code_account="1000/hour")
    def test_recover_and_code_requests_are_limited_per_ip(self):
        for url, payload in (
            ("/api/farmers/recover/", {"phone_number": "0917", "code": "AAAA2222"}),
            ("/api/farmers/code-requests/", {"phone_number": "0917"}),
            ("/api/businesses/code-requests/", {"username": "u", "password": "p"}),
        ):
            with self.subTest(url=url):
                cache.clear()
                codes = self.post_many(url, [payload] * 3)
                self.assertEqual(codes[-1], 429)


class RegisterThrottleTests(ThrottleTestCase):
    @rates(register_ip="1/hour")
    def test_v1_registration_is_limited_per_ip(self):
        for url in (
            "/api/farmers/register/",
            "/api/businesses/register/",
            "/api/movers/register/",
        ):
            with self.subTest(url=url):
                cache.clear()
                codes = self.post_many(url, [{}, {}])
                self.assertEqual(codes, [400, 429])


class MapLookupThrottleTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @rates(map_lookup_ip="2/hour")
    @patch(
        "farmers.web_views.map_lookup_response",
        side_effect=lambda request: JsonResponse({"ok": True}),
    )
    def test_public_map_lookup_is_limited(self, lookup):
        url = "/users/frontend_access/farmers/map/lookup/"
        codes = [self.client.post(url).status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])
        self.assertEqual(lookup.call_count, 2)


class PaymentWebhookThrottleTests(SimpleTestCase):
    url = "/api/payments/xendit/webhook/"

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @rates(payment_webhook_ip="2/minute")
    @override_settings(XENDIT_CALLBACK_TOKEN="callback-secret")
    def test_webhook_is_limited_per_ip_and_still_checks_the_token(self):
        codes = [
            self.client.post(
                self.url,
                "{}",
                content_type="application/json",
                headers={"x-callback-token": "wrong"},
            ).status_code
            for _ in range(3)
        ]
        self.assertEqual(codes, [401, 401, 429])


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ArrivalPhotoThrottleTests(ThrottleTestCase):
    """photo-slot/ and arrived/ share one limit per Account of whoever carries the Order."""

    def account(self, username, role):
        user = User.objects.create(
            username=username,
            password_hash=make_password("x"),
            role=resolve_enum_order_id("role", role),
            is_verified=1,
        )
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {fresh_tokens(user)['access']}")
        return client

    @rates(arrival_photo="2/hour")
    def test_slot_and_arrived_are_limited_per_account(self):
        for role, base in (
            ("Mover_Manager", "/api/movers/v3/deliveries/999999"),
            ("Farmer", "/api/farmers/v3/orders/999999"),
        ):
            with self.subTest(role=role):
                cache.clear()
                first = self.account(f"throttle_{role}_1", role)
                second = self.account(f"throttle_{role}_2", role)
                codes = [
                    first.post(f"{base}/{step}/", {}, format="json").status_code
                    for step in ("photo-slot", "arrived", "photo-slot", "arrived")
                ]
                self.assertNotIn(429, codes[:2])
                self.assertEqual(codes[2:], [429, 429])
                # Another Account has its own limit.
                other = second.post(f"{base}/photo-slot/", {}, format="json")
                self.assertNotEqual(other.status_code, 429)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RoleViewsAuthenticateThemselvesTests(TestCase):
    """Views shared by several roles don't rely on their route for
    authentication: mounted bare, each still lets in only its own role."""

    def token(self, role):
        user = User.objects.create(
            username=f"bare_{role}",
            password_hash=make_password("x"),
            role=resolve_enum_order_id("role", role),
            is_verified=1,
        )
        return f"Bearer {fresh_tokens(user)['access']}"

    def test_each_role_view_accepts_only_its_own_role(self):
        tokens = {
            role: self.token(role) for role in ("Farmer", "Mover_Manager", "Bulk_Buyer")
        }
        for view, role, other in (
            (FarmerPayoutNumberView, "Farmer", "Mover_Manager"),
            (MoverPayoutNumberView, "Mover_Manager", "Farmer"),
            (FarmerPayoutsView, "Farmer", "Mover_Manager"),
            (MoverPayoutsView, "Mover_Manager", "Farmer"),
            (MoverProfileView, "Mover_Manager", "Bulk_Buyer"),
            (BuyerProfileView, "Bulk_Buyer", "Mover_Manager"),
        ):
            with self.subTest(view=view.__name__):
                bare = view.as_view()
                own = APIRequestFactory().get("/", HTTP_AUTHORIZATION=tokens[role])
                self.assertEqual(bare(own).status_code, 200)
                wrong = APIRequestFactory().get("/", HTTP_AUTHORIZATION=tokens[other])
                self.assertEqual(bare(wrong).status_code, 401)
                self.assertEqual(bare(APIRequestFactory().get("/")).status_code, 401)


class SecureDefaultsTests(SimpleTestCase):
    def test_public_endpoints_skip_session_and_basic_auth(self):
        for view in (
            movers_views.register,
            movers_views.verify_code,
            farmer_views.register_user,
            farmer_views.recover_farmer_account,
            farmer_views.request_farmer_code,
            farmer_views.farmer_document_requests,
            buyer_views.register,
        ):
            with self.subTest(view=view.__name__):
                self.assertEqual(view.cls.authentication_classes, [])

    def test_view_without_explicit_permissions_rejects_anonymous(self):
        class Forgotten(APIView):
            def get(self, request):
                return None

        request = APIRequestFactory().get("/")
        self.assertEqual(Forgotten.as_view()(request).status_code, 403)

    def test_missing_secret_key_fails_when_debug_is_off(self):
        env = {**os.environ, "DEBUG": "false", "SECRET_KEY": ""}
        result = subprocess.run(
            [sys.executable, "-c", "import fth_backend.settings"],
            cwd=Path(settings.BASE_DIR),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SECRET_KEY must be set", result.stderr)

    def test_debug_defaults_to_off(self):
        env = {k: v for k, v in os.environ.items() if k != "DEBUG"}
        env.update(DEBUG="", SECRET_KEY="x" * 60)
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import fth_backend.settings as s; "
                "print(s.DEBUG, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE)",
            ],
            cwd=Path(settings.BASE_DIR),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.stdout.split(), ["False", "True", "True"])


class DailyMaintenanceTests(TestCase):
    @patch("shared.management.commands.run_daily_maintenance.call_command")
    def test_deletes_only_expired_revoked_tokens(self, purge):
        now = timezone.now()
        FarmerRevokedRefreshToken.objects.create(
            jti="old", expires_at=now - timedelta(days=1)
        )
        FarmerRevokedRefreshToken.objects.create(
            jti="live", expires_at=now + timedelta(days=1)
        )
        out = StringIO()
        call_command("run_daily_maintenance", stdout=out)
        self.assertEqual(
            list(FarmerRevokedRefreshToken.objects.values_list("jti", flat=True)),
            ["live"],
        )
        self.assertEqual(
            [c.args[0] for c in purge.call_args_list],
            ["purge_rejected_documents", "purge_rejected_account_documents"],
        )

    @patch(
        "shared.management.commands.run_daily_maintenance.call_command",
        side_effect=[RuntimeError("R2 down"), None],
    )
    def test_reports_failure_after_running_every_step(self, purge):
        from django.core.management.base import CommandError

        with self.assertRaisesMessage(CommandError, "R2 down"):
            call_command("run_daily_maintenance", stdout=StringIO(), stderr=StringIO())
        self.assertEqual(purge.call_count, 2)
