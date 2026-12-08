from unittest.mock import MagicMock, patch

from django.contrib.auth.hashers import make_password
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from farmers.profile_v2 import (
    PasswordChangeSerializer,
    PhoneChangeSerializer,
    change_password_v2,
)
from farmers.tokens import FarmerRefreshToken, token_matches_password
from shared.models import User


def fake_user(password="Current-pass-77"):
    user = MagicMock()
    user.password_hash = make_password(password)
    user.phone_numbers.order_by.return_value.first.return_value = MagicMock(
        mobile_number="+639171234567"
    )
    return user


class PasswordChangeTests(SimpleTestCase):
    def check(self, **data):
        serializer = PasswordChangeSerializer(
            data=data, context={"user": fake_user()}
        )
        serializer.is_valid()
        return serializer.errors

    def test_wrong_current_password_is_rejected(self):
        errors = self.check(current_password="nope", new_password="Fresh-pass-4242")
        self.assertIn("current_password", errors)

    def test_common_new_password_is_rejected(self):
        errors = self.check(current_password="Current-pass-77", new_password="password")
        self.assertIn("new_password", errors)

    def test_valid_change_has_no_errors(self):
        errors = self.check(
            current_password="Current-pass-77", new_password="Fresh-pass-4242"
        )
        self.assertEqual(errors, {})


class PasswordChangeViewTests(SimpleTestCase):
    @patch("farmers.tokens.FarmerRevokedRefreshToken.objects.filter")
    @patch.object(User, "save")
    def test_change_returns_tokens_for_the_new_password(self, save, filter_revoked):
        filter_revoked.return_value.exists.return_value = False
        user = User(user_id=12, role=7, is_verified=1)
        user.password_hash = make_password("Current-pass-77")
        old_tokens = FarmerRefreshToken.for_user(user)
        request = APIRequestFactory().post(
            "/api/farmers/v2/me/password/",
            {"current_password": "Current-pass-77", "new_password": "Fresh-pass-4242"},
            format="json",
        )
        force_authenticate(request, user=user)

        response = change_password_v2(request)

        self.assertEqual(response.status_code, 200)
        save.assert_called_once_with(update_fields=["password_hash"])
        self.assertFalse(token_matches_password(old_tokens, user))
        new_refresh = FarmerRefreshToken(response.data["refresh"])
        self.assertTrue(token_matches_password(new_refresh, user))
        self.assertTrue(token_matches_password(new_refresh.access_token, user))


class PhoneChangeTests(SimpleTestCase):
    def check(self, number, taken=False):
        with patch("farmers.profile_v2.PhoneNumber.objects") as manager:
            manager.filter.return_value.exclude.return_value.exists.return_value = taken
            serializer = PhoneChangeSerializer(
                data={"phone_number": number, "current_password": "Current-pass-77"},
                context={"user": fake_user()},
            )
            serializer.is_valid()
            return serializer.errors

    def test_same_number_is_rejected(self):
        self.assertIn("phone_number", self.check("+639171234567"))

    def test_number_used_by_someone_else_is_rejected(self):
        self.assertIn("phone_number", self.check("+639181234567", taken=True))

    def test_bad_format_is_rejected(self):
        self.assertIn("phone_number", self.check("abc"))

    def test_new_number_is_accepted(self):
        self.assertEqual(self.check("+639181234567"), {})
