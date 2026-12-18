import logging

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse

logger = logging.getLogger(__name__)


def index(request):
    """Health check (Render polls it): one trivial query and one cache read,
    so it fails when the database or the cache table (fth_cache) does. Open to
    anyone, so the response never says why; the log does."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        cache.get("health-check")
    except Exception:
        logger.exception("Health check failed")
        return JsonResponse({"message": "FTH API is unavailable."}, status=503)
    return JsonResponse({"message": "FTH API is running."})
