"""Map assets, tiles and pin lookups shared by the simulator and farmer web pages.

These helpers perform no access checks; callers decide who may use them.
"""

import json
import re
import sqlite3
import zipfile
from contextlib import closing

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse

from .region3 import locate_point, parse_coordinates

MAP_ASSETS = {
    "maplibre-gl.js": "application/javascript",
    "maplibre-gl.css": "text/css",
}


def map_asset_response(asset):
    if asset not in MAP_ASSETS:
        raise Http404
    path = settings.BASE_DIR / "node_modules" / "maplibre-gl" / "dist" / asset
    if not path.is_file():
        return JsonResponse(
            {"detail": "Map assets missing. Run npm install."}, status=503
        )
    return HttpResponse(path.read_bytes(), content_type=MAP_ASSETS[asset])


def map_glyph_response(fontstack, glyph_range):
    if fontstack != "Open Sans Regular":
        raise Http404
    match = re.fullmatch(r"([0-9]+)-([0-9]+)\.pbf", glyph_range)
    if (
        not match
        or int(match[1]) % 256
        or int(match[2]) != int(match[1]) + 255
        or int(match[1]) > 65280
    ):
        raise Http404
    path = (
        settings.BASE_DIR
        / "dashboard"
        / "static"
        / "dashboard"
        / "region3_font_glyphs.zip"
    )
    try:
        with zipfile.ZipFile(path) as archive:
            data = archive.read(glyph_range)
    except OSError, zipfile.BadZipFile, KeyError:
        return JsonResponse(
            {"detail": "Local map fonts are missing or invalid."}, status=503
        )
    return HttpResponse(data, content_type="application/x-protobuf")


def map_tile_response(zoom, x, y):
    if zoom > 14 or x >= 2**zoom or y >= 2**zoom:
        raise Http404
    path = settings.BASE_DIR / "local_map_data" / "philippines.mbtiles"
    if not path.is_file():
        return JsonResponse(
            {"detail": "Local map data missing. See README for setup."}, status=503
        )
    try:
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            row = db.execute(
                "SELECT tile_data FROM tiles "
                "WHERE zoom_level=? AND tile_column=? AND tile_row=?",
                (zoom, x, 2**zoom - 1 - y),
            ).fetchone()
    except sqlite3.Error:
        return JsonResponse({"detail": "Local map data cannot be read."}, status=503)
    if not row:
        return HttpResponse(status=204)
    response = HttpResponse(row[0], content_type="application/x-protobuf")
    response["Content-Encoding"] = "gzip"
    return response


def map_lookup_response(request):
    try:
        payload = json.loads(request.body)
        if not isinstance(payload, dict):
            raise ValueError
        latitude, longitude = parse_coordinates(
            payload.get("latitude"), payload.get("longitude")
        )
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
        return JsonResponse(
            {"detail": "Provide valid latitude and longitude."}, status=400
        )
    return JsonResponse(locate_point(latitude, longitude))
