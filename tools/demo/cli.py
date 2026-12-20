"""python -m tools.demo [--db NAME] [--port N] COMMAND ...

Development only. Every command first checks that it runs against a local
DEBUG demo database (tools.demo.safety) and refuses otherwise.
"""

import argparse
import os
import sys
from pathlib import Path

from .safety import DemoOptions, DemoRefused, check_target, demo_environment

REPO = Path(__file__).resolve().parents[2]


def parser():
    p = argparse.ArgumentParser(prog="python -m tools.demo", description=__doc__)
    p.add_argument("--db", default="fth_demo", help="demo database (fth_demo*)")
    p.add_argument("--port", type=int, default=8000, help="website port")
    p.add_argument(
        "--host",
        action="append",
        default=[],
        help="another name the website answers to, e.g. a LAN address for a "
        "phone (repeatable; FTH_DEMO_HOSTS adds more)",
    )
    p.add_argument("--road-port", type=int, default=8765)
    p.add_argument("--storage-port", type=int, default=5050)
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("serve", help="start the stand-ins and the website")
    sub.add_parser("stand-ins", help="start only the road and photo stand-ins")
    sub.add_parser("reset", help="drop, rebuild and seed the demo database")
    sub.add_parser("states", help="create Orders in every state")
    skip = sub.add_parser("skip-ahead", help="pretend HOURS passed for an Order")
    skip.add_argument("order", type=int)
    skip.add_argument("hours", type=int)
    screens = sub.add_parser("screens", help="screenshot every portal page")
    screens.add_argument("out", type=Path)
    screens.add_argument("portals", nargs="*", help="buyer farmer mover staff")
    flows = sub.add_parser("flows", help="run the 23 scripted browser flows")
    flows.add_argument("--out", type=Path, help="screenshots of failed flows")
    audit = sub.add_parser("audit", help="click every button and record results")
    audit.add_argument("out", type=Path)
    audit.add_argument("portals", nargs="*", help="buyer buyer2 farmer mover staff")
    return p


def local_env_file():
    """KEY=VALUE lines of the git-ignored .env, read as Django settings read it."""
    values = {}
    path = REPO / ".env"
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    return values


def configure(options):
    """Point this process at the demo, then refuse unless it is a local demo."""
    os.environ.update(demo_environment({**local_env_file(), **os.environ}, options))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fth_backend.settings")
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    os.chdir(REPO)
    from django.conf import settings
    from django.core.exceptions import ImproperlyConfigured

    try:
        debug, database = settings.DEBUG, settings.DATABASES["default"]
    except ImproperlyConfigured as problem:
        raise DemoRefused(problem) from problem
    check_target(debug, database)


def main(argv=None):
    args = parser().parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if getattr(args, "out", None):
        args.out = args.out.resolve()  # before configure() moves to the repo root
    options = DemoOptions(
        db=args.db,
        port=args.port,
        hosts=tuple(args.host),
        road_port=args.road_port,
        storage_port=args.storage_port,
    )
    try:
        configure(options)
    except DemoRefused as refused:
        sys.exit(f"Refused: {refused}")

    if args.command in ("serve", "stand-ins"):
        from . import serve

        run = serve.serve if args.command == "serve" else serve.stand_ins
        return run(options)
    if args.command == "reset":
        from . import reset

        return reset.reset(options)
    if args.command == "states":
        from . import orders

        return orders.make_states(options)
    if args.command == "skip-ahead":
        from . import skip_ahead

        return skip_ahead.skip_ahead(args.order, args.hours)
    if args.command == "screens":
        from . import screens

        return screens.run(options, args.out, args.portals)
    if args.command == "flows":
        from . import flows

        return flows.run(options, args.out)
    if args.command == "audit":
        from . import audit

        return audit.run(options, args.out, args.portals)
