from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken, Token
from rest_framework_simplejwt.utils import datetime_from_epoch

from .models import FarmerRevokedRefreshToken

PASSWORD_VERSION_CLAIM = "password_version"


def password_version(user):
    """A fingerprint of the stored password hash; it changes with the password."""
    # The salt keeps its original module name so tokens issued before this
    # helper moved here still validate.
    return salted_hmac(
        "shared.account_api.password", user.password_hash or ""
    ).hexdigest()


def token_matches_password(token, user):
    version = token.get(PASSWORD_VERSION_CLAIM)
    return isinstance(version, str) and constant_time_compare(
        version, password_version(user)
    )


class FarmerRefreshToken(RefreshToken):
    @classmethod
    def for_user(cls, user):
        # Every account token is bound to the current password; the claim is
        # copied into access tokens and kept when refresh tokens rotate.
        token = Token.for_user.__func__(cls, user)
        token[PASSWORD_VERSION_CLAIM] = password_version(user)
        return token

    def check_blacklist(self):
        jti = self.payload["jti"]
        if FarmerRevokedRefreshToken.objects.filter(jti=jti).exists():
            raise TokenError("Token is blacklisted")

    def verify(self):
        self.check_blacklist()
        super().verify()

    def blacklist(self):
        jti = self.payload["jti"]
        user_id = self.payload.get("user_id")
        FarmerRevokedRefreshToken.objects.filter(
            expires_at__lte=timezone.now()
        ).delete()
        user = None
        if user_id is not None:
            from shared.models import User

            user = User.objects.filter(user_id=user_id).first()
        record, _ = FarmerRevokedRefreshToken.objects.get_or_create(
            jti=jti,
            defaults={
                "user": user,
                "expires_at": datetime_from_epoch(self.payload["exp"]),
            },
        )
        return record

    def outstand(self):
        return None


def fresh_tokens(user):
    """New tokens for the device that changed the password; all others stop working."""
    refresh = FarmerRefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}
