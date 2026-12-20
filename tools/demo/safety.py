"""What the demo tools run against, and the check that it is a local demo."""

from dataclasses import dataclass

LOCAL_HOSTS = ("", "localhost", "127.0.0.1", "::1")
DEMO_DATABASE_PREFIX = "fth_demo"


class DemoRefused(Exception):
    """The settings point at something other than a local DEBUG demo database."""


@dataclass(frozen=True)
class DemoOptions:
    db: str = "fth_demo"
    port: int = 8000
    hosts: tuple = ()  # other names the website answers to, e.g. a LAN address
    road_port: int = 8765  # road-distance stand-in, shared by every demo
    storage_port: int = 5050  # photo storage emulator, shared by every demo

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.port}"

    @property
    def bucket(self):
        return self.db.replace("_", "-")


def check_target(debug, database):
    """Raise DemoRefused unless DEBUG is on and `database` is a local demo one."""
    if not debug:
        raise DemoRefused("DEBUG is off: the demo tools only run with DEBUG on.")
    host = database.get("HOST") or ""
    if host not in LOCAL_HOSTS:
        raise DemoRefused(
            f"The database host is {host!r}: the demo tools only use a database "
            "on this computer."
        )
    name = database.get("NAME") or ""
    if not name.startswith(DEMO_DATABASE_PREFIX):
        raise DemoRefused(
            f"The database is {name!r}: the demo tools only use a demo database "
            f"(a name starting {DEMO_DATABASE_PREFIX!r}), never your own."
        )


def demo_environment(base, options):
    """The environment for Django in the demo: `base` plus the demo settings.

    DEBUG is turned on only if `base` does not set it, so a machine that turns
    DEBUG off (production) stays off and check_target refuses it.
    """
    hosts = ["localhost", "127.0.0.1", *options.hosts]
    hosts += base.get("FTH_DEMO_HOSTS", "").split()
    return {
        **base,
        "DEBUG": base.get("DEBUG") or "true",
        "DATABASE_URL": "",
        "POSTGRES_DB": options.db,
        "ALLOWED_HOSTS": " ".join(hosts),
        "CSRF_TRUSTED_ORIGINS": " ".join(f"http://{h}:{options.port}" for h in hosts),
        "PAYMENTS_GATEWAY": "fake",
        "OPENROUTESERVICE_API_KEY": "demo",
        "OPENROUTESERVICE_URL": f"http://127.0.0.1:{options.road_port}/",
        "OPENROUTESERVICE_MATRIX_URL": f"http://127.0.0.1:{options.road_port}/matrix",
        # Only the local stand-in: the demo never asks a real routing server.
        "ROUTING_PROVIDERS": "openrouteservice",
        # The emulator accepts any credentials; these are not secrets.
        "R2_ACCOUNT_ID": "demo",
        "R2_ACCESS_KEY_ID": "demo",
        "R2_SECRET_ACCESS_KEY": "demo",
        "R2_BUCKET_NAME": options.bucket,
        "R2_ENDPOINT_URL": f"http://127.0.0.1:{options.storage_port}",
        # Generous limits: the browser check signs in many times an hour.
        "THROTTLE_LOGIN_IP": "1000/hour",
        "THROTTLE_LOGIN_ACCOUNT": "1000/hour",
        "THROTTLE_ARRIVAL_PHOTO": "1000/hour",
    }
