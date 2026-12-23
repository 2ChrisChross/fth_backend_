"""Request/response middleware shared by every app."""

from django.conf import settings
from django.utils.cache import patch_vary_headers
from django.utils.text import compress_string

API_PREFIX = "/api/"
LOGISTICS_PREFIX = "/api/logistics/"
MOVERS_PREFIX = "/api/movers/"


def accepts_gzip(header):
    """Whether an Accept-Encoding header asks for gzip by name with q > 0."""
    for part in header.split(","):
        coding, _, parameters = part.partition(";")
        if coding.strip().lower() != "gzip":
            continue
        quality = 1.0
        for parameter in parameters.split(";"):
            name, _, value = parameter.partition("=")
            if name.strip().lower() == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0
        return quality > 0
    return False


class ApiGZipMiddleware:
    """Gzip JSON answers under /api/ for clients that ask (performance
    ticket 08).

    Only a whole (not streamed) ``application/json`` answer of at least
    ``min_length`` bytes, not already encoded, to a request that sends
    ``Accept-Encoding: gzip`` and no session cookie. HTML pages are never
    compressed: they carry CSRF tokens, and compressing a secret next to
    text a cross-site page can choose is what BREACH reads. The app's API
    calls use Bearer tokens, which another site cannot make a browser send;
    the few session-authenticated Staff routes under /api/ stay plain.
    As Django's GZipMiddleware does, each gzip header gets up to 100 random
    bytes, and the result is kept only when it is shorter. ``API_GZIP`` off
    turns it all off.
    """

    min_length = 1024
    max_random_bytes = 100

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not self.eligible(request, response):
            return response
        # The answer now depends on the header, so caches must know.
        patch_vary_headers(response, ("Accept-Encoding",))
        if settings.SESSION_COOKIE_NAME in request.COOKIES:
            return response
        if not accepts_gzip(request.META.get("HTTP_ACCEPT_ENCODING", "")):
            return response
        compressed = compress_string(
            response.content, max_random_bytes=self.max_random_bytes
        )
        if len(compressed) >= len(response.content):
            return response
        response.content = compressed
        response.headers["Content-Length"] = str(len(compressed))
        etag = response.get("ETag")
        if etag and etag.startswith('"'):
            response.headers["ETag"] = "W/" + etag
        response.headers["Content-Encoding"] = "gzip"
        return response

    def eligible(self, request, response):
        if not settings.API_GZIP or not request.path_info.startswith(API_PREFIX):
            return False
        if response.streaming or response.has_header("Content-Encoding"):
            return False
        content_type = response.get("Content-Type", "").partition(";")[0]
        if content_type.strip().lower() != "application/json":
            return False
        return len(response.content) >= self.min_length


class DeprecatedLogisticsApiMiddleware:
    """Mark /api/logistics/ responses as deprecated in favour of /api/movers/.

    The two prefixes serve the same views (ticket 04). Clients see a
    ``Deprecation`` header and a ``Link`` to the same path under /api/movers/.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(LOGISTICS_PREFIX):
            successor = MOVERS_PREFIX + request.path[len(LOGISTICS_PREFIX) :]
            response["Deprecation"] = "true"
            response["Link"] = f'<{successor}>; rel="successor-version"'
        return response
