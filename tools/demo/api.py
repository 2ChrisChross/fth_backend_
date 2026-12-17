"""Calls to the demo website's JSON API, as the mobile apps make them."""

import json
import urllib.error
import urllib.request

from .pages import PASSWORD


class Api:
    def __init__(self, origin):
        self.origin = origin

    def call(self, method, path, token=None, body=None, raw=None, headers=None):
        """Return (status, JSON or text). `path` may also be a full URL."""
        h = {"Content-Type": "application/json", **(headers or {})}
        if token:
            h["Authorization"] = f"Bearer {token}"
        if raw is not None:
            data = raw
        else:
            data = json.dumps(body).encode() if body is not None else None
        url = path if path.startswith("http") else self.origin + path
        request = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(request) as response:
                text = response.read().decode()
                is_json = text and text[0] in "[{"
                return response.status, (json.loads(text) if is_json else text)
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()[:500]

    def login(self, section, user):
        """An access token for `user` in API `section` (e.g. "businesses")."""
        status, data = self.call(
            "POST",
            f"/api/{section}/login/",
            body={"username": user, "password": PASSWORD},
        )
        assert status == 200, (section, status, data)
        return data["access"]

    def order(self, order_id, buyer="demo_buyer"):
        token = self.login("businesses", buyer)
        return self.call("GET", f"/api/businesses/v3/orders/{order_id}/", token)[1]
