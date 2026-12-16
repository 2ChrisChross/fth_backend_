"""Request/response middleware shared by every app."""

LOGISTICS_PREFIX = "/api/logistics/"
MOVERS_PREFIX = "/api/movers/"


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
