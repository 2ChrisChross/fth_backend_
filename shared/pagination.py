"""Opt-in limit/offset pagination for list endpoints.

Without ``?limit=`` a list endpoint returns the same plain JSON array it always
has, so existing mobile builds keep working. With ``?limit=N`` (1 to 100) and
optional ``?offset=M`` it returns an envelope:

    {"count": 123, "limit": 20, "offset": 40,
     "next": "<url or null>", "previous": "<url or null>", "results": [...]}

New clients should always send ``limit``.
"""

from django.db.models import QuerySet
from rest_framework.response import Response
from rest_framework.utils.urls import remove_query_param, replace_query_param

MAX_LIMIT = 100


def _parse(request):
    errors = {}
    try:
        limit = int(request.query_params["limit"])
        if not 1 <= limit <= MAX_LIMIT:
            raise ValueError
    except ValueError:
        errors["limit"] = f"Must be a whole number from 1 to {MAX_LIMIT}."
        limit = None
    try:
        offset = int(request.query_params.get("offset", 0))
        if offset < 0:
            raise ValueError
    except ValueError:
        errors["offset"] = "Must be a whole number of 0 or more."
        offset = None
    return limit, offset, errors


def paginated_response(request, items, render):
    """Respond with ``render(items)``, paginated when the client sends ``limit``.

    ``items`` is a QuerySet (counted and sliced in the database) or a list.
    ``render`` turns a list of items into a list of JSON-ready dicts.
    """
    if "limit" not in request.query_params:
        return Response(render(list(items)))
    limit, offset, errors = _parse(request)
    if errors:
        return Response(errors, status=400)
    count = items.count() if isinstance(items, QuerySet) else len(items)
    page = list(items[offset : offset + limit])
    url = request.build_absolute_uri()
    next_url = (
        replace_query_param(url, "offset", offset + limit)
        if offset + limit < count
        else None
    )
    if offset <= 0:
        previous_url = None
    elif offset - limit <= 0:
        previous_url = remove_query_param(url, "offset")
    else:
        previous_url = replace_query_param(url, "offset", offset - limit)
    return Response(
        {
            "count": count,
            "limit": limit,
            "offset": offset,
            "next": next_url,
            "previous": previous_url,
            "results": render(page),
        }
    )
