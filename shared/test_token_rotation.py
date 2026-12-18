"""A refresh token works once: refreshing retires it (ops-safety ticket 02).

Every role's refresh goes through FarmerRefreshToken's own revocation
(farmers/tokens.py), not simplejwt's blacklist app, which is not installed.
"""

import os
from unittest import skipUnless

from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from shared.models import User
from shared.registration import resolve_enum_order_id

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
PASSWORD = "RotateMe!4821"
ROLES = (
    ("farmers", "Farmer"),
    ("businesses", "Bulk_Buyer"),
    ("movers", "Mover_Manager"),
)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RefreshTokenRotationTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    def setUp(self):
        cache.clear()

    def test_the_old_refresh_token_is_refused_after_a_refresh(self):
        for portal, role in ROLES:
            with self.subTest(portal=portal):
                User.objects.create(
                    username=f"rotating_{portal}",
                    password_hash=make_password(PASSWORD),
                    role=resolve_enum_order_id("role", role),
                    is_verified=1,
                )
                client = APIClient()
                login = client.post(
                    f"/api/{portal}/login/",
                    {"username": f"rotating_{portal}", "password": PASSWORD},
                    format="json",
                )
                self.assertEqual(login.status_code, 200, login.data)
                old = login.data["refresh"]
                url = f"/api/{portal}/token/refresh/"

                rotated = client.post(url, {"refresh": old}, format="json")
                self.assertEqual(rotated.status_code, 200, rotated.data)
                self.assertNotEqual(rotated.data["refresh"], old)

                again = client.post(url, {"refresh": old}, format="json")
                self.assertEqual(again.status_code, 401, again.data)
                # The new one still works.
                newer = client.post(
                    url, {"refresh": rotated.data["refresh"]}, format="json"
                )
                self.assertEqual(newer.status_code, 200, newer.data)
