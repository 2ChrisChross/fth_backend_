"""JSON answers under /api/ are gzipped when the client asks (performance
ticket 08). Nothing else is: not HTML pages (CSRF tokens, BREACH), not
streamed or file answers, not small or already-encoded ones, and not
answers to a request that carries a session cookie."""

import gzip
import json
import os
from unittest import skipUnless

from django.http import (
    FileResponse,
    HttpResponse,
    JsonResponse,
    StreamingHttpResponse,
)
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from shared.middleware import ApiGZipMiddleware
from shared.models import Notification, User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"

BIG = {"results": [{"id": n, "title": f"Notification {n}"} for n in range(200)]}


def vary(response):
    return [v.strip().lower() for v in response.get("Vary", "").split(",") if v]


class ApiGZipMiddlewareTests(SimpleTestCase):
    def answer(self, response, path="/api/farmers/notifications/", **headers):
        request = RequestFactory().get(path, **headers)
        return ApiGZipMiddleware(lambda request: response)(request)

    def big_json(self):
        return JsonResponse(BIG)

    def test_a_big_api_json_answer_is_gzipped_when_asked(self):
        original = self.big_json().content
        response = self.answer(self.big_json(), HTTP_ACCEPT_ENCODING="gzip, deflate")
        self.assertEqual(response["Content-Encoding"], "gzip")
        self.assertIn("accept-encoding", vary(response))
        self.assertEqual(response["Content-Length"], str(len(response.content)))
        self.assertLess(len(response.content), len(original) / 5)
        self.assertEqual(gzip.decompress(response.content), original)
        self.assertEqual(json.loads(gzip.decompress(response.content)), BIG)

    def test_without_accept_encoding_gzip_the_body_is_untouched(self):
        original = self.big_json().content
        for header in (None, "", "identity", "deflate, br", "gzip;q=0", "gzip; q=0.0"):
            with self.subTest(header=header):
                extra = {} if header is None else {"HTTP_ACCEPT_ENCODING": header}
                response = self.answer(self.big_json(), **extra)
                self.assertFalse(response.has_header("Content-Encoding"))
                self.assertEqual(response.content, original)
                # The answer depends on the header, so caches must know.
                self.assertIn("accept-encoding", vary(response))

    def test_any_way_of_asking_for_gzip_counts(self):
        for header in ("gzip", "GZIP", "br;q=1.0, gzip;q=0.8, *;q=0.1", "gzip;q=1"):
            with self.subTest(header=header):
                response = self.answer(self.big_json(), HTTP_ACCEPT_ENCODING=header)
                self.assertEqual(response["Content-Encoding"], "gzip")

    def test_a_small_answer_is_not_worth_compressing(self):
        response = self.answer(JsonResponse({"unread": 3}), HTTP_ACCEPT_ENCODING="gzip")
        self.assertFalse(response.has_header("Content-Encoding"))
        self.assertEqual(json.loads(response.content), {"unread": 3})

    def test_html_is_never_compressed_even_under_api(self):
        page = "<html><input name=csrfmiddlewaretoken value=secret>" + "x" * 5000
        for path in ("/api/farmers/notifications/", "/users/frontend_access/x/"):
            with self.subTest(path=path):
                response = self.answer(
                    HttpResponse(page), path=path, HTTP_ACCEPT_ENCODING="gzip"
                )
                self.assertFalse(response.has_header("Content-Encoding"))
                self.assertEqual(response.content.decode(), page)

    def test_json_outside_api_is_not_compressed(self):
        for path in ("/", "/dashboard/data.json", "/apix/"):
            with self.subTest(path=path):
                response = self.answer(
                    self.big_json(), path=path, HTTP_ACCEPT_ENCODING="gzip"
                )
                self.assertFalse(response.has_header("Content-Encoding"))

    def test_streamed_and_file_answers_are_untouched(self):
        streamed = StreamingHttpResponse(
            iter([b"[", b"1" * 5000, b"]"]), content_type="application/json"
        )
        response = self.answer(streamed, HTTP_ACCEPT_ENCODING="gzip")
        self.assertFalse(response.has_header("Content-Encoding"))
        self.assertEqual(
            b"".join(response.streaming_content), b"[" + b"1" * 5000 + b"]"
        )

        from io import BytesIO

        file = FileResponse(BytesIO(b"{}" * 5000), content_type="application/json")
        response = self.answer(file, HTTP_ACCEPT_ENCODING="gzip")
        self.assertFalse(response.has_header("Content-Encoding"))

    def test_an_answer_already_encoded_is_left_alone(self):
        already = HttpResponse(
            gzip.compress(b"{}" * 5000), content_type="application/json"
        )
        already["Content-Encoding"] = "gzip"
        body = already.content
        response = self.answer(already, HTTP_ACCEPT_ENCODING="gzip")
        self.assertEqual(response.content, body)
        self.assertEqual(response["Content-Encoding"], "gzip")
        self.assertEqual(gzip.decompress(response.content), b"{}" * 5000)

    def test_a_request_with_a_session_cookie_gets_no_compression(self):
        # Staff routes under /api/ use the session; a cross-site page could
        # make the browser send it (BREACH needs that). Bearer tokens can't be.
        response = self.answer(
            self.big_json(), HTTP_ACCEPT_ENCODING="gzip", HTTP_COOKIE="sessionid=abc"
        )
        self.assertFalse(response.has_header("Content-Encoding"))
        response = self.answer(
            self.big_json(), HTTP_ACCEPT_ENCODING="gzip", HTTP_COOKIE="csrftoken=abc"
        )
        self.assertEqual(response["Content-Encoding"], "gzip")

    def test_a_strong_etag_becomes_weak(self):
        tagged = self.big_json()
        tagged["ETag"] = '"abc"'
        response = self.answer(tagged, HTTP_ACCEPT_ENCODING="gzip")
        self.assertEqual(response["ETag"], 'W/"abc"')

    @override_settings(API_GZIP=False)
    def test_api_gzip_off_turns_it_all_off(self):
        response = self.answer(self.big_json(), HTTP_ACCEPT_ENCODING="gzip")
        self.assertFalse(response.has_header("Content-Encoding"))
        self.assertNotIn("accept-encoding", vary(response))

    def test_it_is_installed_near_the_top_of_the_stack(self):
        from django.conf import settings

        middleware = settings.MIDDLEWARE
        self.assertEqual(middleware[0], "django.middleware.security.SecurityMiddleware")
        self.assertEqual(middleware[1], "shared.middleware.ApiGZipMiddleware")
        self.assertNotIn("django.middleware.gzip.GZipMiddleware", middleware)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ApiGZipThroughTheStackTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        cls.farmer = User.objects.create(
            username="gzip_farmer",
            role=resolve_enum_order_id("role", "Farmer"),
            is_verified=1,
        )
        Notification.objects.bulk_create(
            Notification(user=cls.farmer, kind="order.proposed", title=f"N {n}")
            for n in range(60)
        )

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_the_same_answer_after_decompression(self):
        client = self.client_for(self.farmer)
        plain = client.get("/api/farmers/notifications/")
        zipped = client.get("/api/farmers/notifications/", HTTP_ACCEPT_ENCODING="gzip")
        self.assertEqual(plain.status_code, 200)
        self.assertEqual(zipped.status_code, 200)
        self.assertFalse(plain.has_header("Content-Encoding"))
        self.assertEqual(zipped["Content-Encoding"], "gzip")
        self.assertIn("accept-encoding", vary(zipped))
        self.assertEqual(gzip.decompress(zipped.content), plain.content)
        self.assertEqual(len(json.loads(plain.content)), 60)

    def test_the_deprecated_logistics_prefix_keeps_its_headers(self):
        client = APIClient()
        response = client.get(
            "/api/logistics/notifications/", HTTP_ACCEPT_ENCODING="gzip"
        )
        self.assertEqual(response["Deprecation"], "true")

    def test_portal_and_staff_pages_are_not_compressed(self):
        for path in (
            "/users/frontend_access/farmers/dashboard/",
            "/users/frontend_access/businesses/dashboard/",
            "/dashboard/login/",
        ):
            with self.subTest(path=path):
                response = self.client.get(path, HTTP_ACCEPT_ENCODING="gzip")
                self.assertFalse(response.has_header("Content-Encoding"))

    def test_the_payment_webhook_and_sms_inbound_answer_as_before(self):
        # Requests to us from Xendit and the SMS provider: their answers are
        # tiny, so they stay plain whatever the caller sends.
        for path in ("/api/payments/xendit/webhook/", "/api/sms/inbound/"):
            with self.subTest(path=path):
                plain = self.client.post(path, {}, content_type="application/json")
                asked = self.client.post(
                    path,
                    {},
                    content_type="application/json",
                    HTTP_ACCEPT_ENCODING="gzip",
                )
                self.assertEqual(asked.status_code, plain.status_code)
                self.assertEqual(asked.content, plain.content)
                self.assertFalse(asked.has_header("Content-Encoding"))
