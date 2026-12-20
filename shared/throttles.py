"""Rate limits for public and credential-checking endpoints.

Two kinds of limit work together:

* per client IP (``*IPThrottle``): generous, because mobile networks put many
  people behind one shared address (large-scale NAT);
* per account identifier (``*AccountThrottle``): strict, keyed on the username
  or phone number in the request body, so guessing against one account is slow
  even from many addresses.

Rates come from ``REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`` in settings and are
read on every request, so ``override_settings`` works in tests. A scope with
no configured rate is not limited.

Counters live in the configured default cache. In production that is the
shared database cache, so limits hold across gunicorn workers.
"""

from django.core.cache import cache
from django.http import JsonResponse
from rest_framework.settings import api_settings
from rest_framework.throttling import BaseThrottle, SimpleRateThrottle


class ConfiguredRateThrottle(SimpleRateThrottle):
    """Read the rate from settings at request time instead of import time."""

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope)


class IPThrottle(ConfiguredRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class AccountThrottle(ConfiguredRateThrottle):
    """Keyed on a body field. Requests without the field are not limited here."""

    fields = ("username",)

    def get_cache_key(self, request, view):
        data = request.data if hasattr(request.data, "get") else {}
        for field in self.fields:
            value = data.get(field)
            if isinstance(value, str) and value.strip():
                return self.cache_format % {
                    "scope": self.scope,
                    "ident": f"{field}:{value.strip().lower()}",
                }
        return None


class UserThrottle(ConfiguredRateThrottle):
    """Keyed on the signed-in Account, for authenticated endpoints."""

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class LoginIPThrottle(IPThrottle):
    scope = "login_ip"


class LoginAccountThrottle(AccountThrottle):
    """Also used by endpoints that accept a username and password in the body."""

    scope = "login_account"


class CodeIPThrottle(IPThrottle):
    """verify-code/, recover/ and code-requests/."""

    scope = "code_ip"


class CodeAccountThrottle(AccountThrottle):
    scope = "code_account"
    fields = ("phone_number", "username")


class RefreshIPThrottle(IPThrottle):
    scope = "refresh_ip"


class RegisterIPThrottle(IPThrottle):
    """V1 registration (V2 views keep their own upload and register limits)."""

    scope = "register_ip"


class PaymentWebhookIPThrottle(IPThrottle):
    """The payment gateway's webhook. The gateway sends every callback (and its
    retries) from a few addresses, so the rate is high; it still slows anyone
    guessing the callback token."""

    scope = "payment_webhook_ip"


class ArrivalPhotoThrottle(UserThrottle):
    """photo-slot/ and arrived/ for Movers and Farmers share this limit: each
    slot is a signed upload link, and each Arrived copies a stored file."""

    scope = "arrival_photo"


class RoadMatrixThrottle(UserThrottle):
    """The Mover app's road matrix (capstone ticket 32): each new list of
    stops is a request to a free, fair-use road router (ADR 0006)."""

    scope = "road_matrix"


LOGIN_THROTTLES = [LoginIPThrottle, LoginAccountThrottle]
CODE_THROTTLES = [CodeIPThrottle, CodeAccountThrottle]
CREDENTIAL_THROTTLES = [CodeIPThrottle, LoginAccountThrottle]


def plain_view_rate_limited(request, scope):
    """Rate limit for plain Django views (outside DRF). True when over the limit."""
    rate = api_settings.DEFAULT_THROTTLE_RATES.get(scope)
    if not rate:
        return False
    limit, period = SimpleRateThrottle.parse_rate(None, rate)
    key = f"throttle_{scope}_{BaseThrottle().get_ident(request)}"
    # add() only sets the key when it is missing, so the window starts with
    # the first request; incr() then counts within that window.
    cache.add(key, 0, period)
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, period)
        count = 1
    return count > limit


def too_many_requests():
    return JsonResponse(
        {"detail": "Too many requests. Please try again later."}, status=429
    )
