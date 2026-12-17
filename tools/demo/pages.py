"""The portals of the website, as the browser tools see them."""

from dataclasses import dataclass

PASSWORD = "DemoPass123!"  # every demo account; the demo database only
STAFF_LOGIN = "/dashboard/login/"
STAFF_USER = "demo_staff"


@dataclass(frozen=True)
class Portal:
    login: str
    dashboard: str
    user: str
    panels: tuple  # the #hash panels of the dashboard
    public: tuple  # (name, url) pages shown before signing in

    @property
    def api(self):
        """The name of the portal's API section, e.g. "businesses"."""
        return self.login.split("/")[3]


def _portal(section, user, panels):
    base = f"/users/frontend_access/{section}/"
    return Portal(
        login=base + "login/",
        dashboard=base + "dashboard/",
        user=user,
        panels=tuple(panels),
        public=(("login", base + "login/"), ("register", base)),
    )


PORTALS = {
    "buyer": _portal(
        "businesses",
        "demo_buyer",
        ["home", "marketplace", "orders", "messages", "notifications", "profile"],
    ),
    "farmer": _portal(
        "farmers",
        "demo_farmer",
        ["home", "farms", "orders", "messages", "notifications", "profile"],
    ),
    "mover": _portal(
        "movers",
        "demo_mover",
        [
            "home",
            "open",
            "orders",
            "deliveries",
            "trips",
            "vehicles",
            "drivers",
            "messages",
            "notifications",
            "profile",
        ],
    ),
}
