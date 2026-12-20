"""Start the demo: road-distance stand-in, photo storage emulator, website.

The stand-ins run inside this process and stop with it. Several demos share
them: see StandIns.
"""

import json
import math
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .cli import REPO


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def km(a, b):
    (lng1, lat1), (lng2, lat2) = a, b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


# The stand-in's roads: 1.3 times the straight line, driven at 40 km/h.
ROAD_FACTOR = 1.3
ROAD_SPEED_M_PER_S = 40_000 / 3600


def road_metres(a, b):
    return round(km(a, b) * ROAD_FACTOR * 1000, 1)


def road_seconds(metres):
    return round(metres / ROAD_SPEED_M_PER_S)


class RoadDistance(BaseHTTPRequestHandler):
    """Stands in for OpenRouteService on the same made-up roads (1.3 times
    the straight line at 40 km/h): directions ({"coordinates": [a, b]}) as
    {"routes": [{"summary": {"distance", "duration"}}]}, and the matrix
    ({"locations": [...]}, capstone ticket 13) as {"durations", "distances"}."""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "locations" in body:
            points = body["locations"]
            metres = [[road_metres(a, b) for b in points] for a in points]
            answer = {
                "durations": [[road_seconds(m) for m in row] for row in metres],
                "distances": metres,
            }
        else:
            a, b = body["coordinates"]
            metres = road_metres(a, b)
            summary = {"distance": metres, "duration": road_seconds(metres)}
            answer = {"routes": [{"summary": summary}]}
        data = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class RoadServer(ThreadingHTTPServer):
    allow_reuse_address = False  # never share a port with another stand-in
    daemon_threads = True


def road_server(port):
    return RoadServer(("127.0.0.1", port), RoadDistance)


def storage_server(port):
    """The moto S3 emulator (in place of R2) as a server in this process."""
    from moto.moto_server.werkzeug_app import (
        DomainDispatcherApplication,
        MotoRequestHandler,
        create_backend_app,
    )
    from werkzeug.serving import ThreadedWSGIServer

    class StorageServer(ThreadedWSGIServer):
        allow_reuse_address = False

    class QuietHandler(MotoRequestHandler):
        def log_request(self, *args):
            pass  # the website's own log shows what matters

    app = DomainDispatcherApplication(create_backend_app)
    return StorageServer("127.0.0.1", port, app, handler=QuietHandler)


class StandIns:
    """Keeps the road-distance stand-in, the photo storage emulator and this
    demo's bucket available. A stand-in another demo runs is used as it is;
    if that demo stops, this one starts its own within a few seconds."""

    CHECK_EVERY = 3  # seconds

    def __init__(self, options):
        self.options = options
        self.servers = []
        self.stopped = threading.Event()

    def start(self):
        self.ensure(quiet=False)
        threading.Thread(target=self.watch, daemon=True).start()
        return self

    def ensure(self, quiet=True):
        for name, port, make in (
            ("Road-distance stand-in", self.options.road_port, road_server),
            ("Photo storage emulator", self.options.storage_port, storage_server),
        ):
            if listening(port):
                if not quiet:
                    print(f"{name}: using the one already on :{port}")
                continue
            try:
                server = make(port)
            except OSError:
                continue  # another demo took the port first
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.servers.append(server)
            print(f"{name} on :{port}")
        create_bucket(self.options)

    def watch(self):
        while not self.stopped.wait(self.CHECK_EVERY):
            try:
                self.ensure()
            except Exception as problem:  # keep watching; the next try may work
                print(f"Stand-ins: {problem}")

    def stop(self):
        self.stopped.set()
        for server in self.servers:
            server.shutdown()
            server.server_close()


def create_bucket(options):
    import boto3

    s3 = boto3.client(
        "s3",
        endpoint_url=f"http://127.0.0.1:{options.storage_port}",
        aws_access_key_id="demo",
        aws_secret_access_key="demo",
        region_name="us-east-1",
    )
    existing = {b["Name"] for b in s3.list_buckets().get("Buckets", [])}
    if options.bucket in existing:
        return
    s3.create_bucket(Bucket=options.bucket)
    s3.put_bucket_cors(
        Bucket=options.bucket,
        CORSConfiguration={
            "CORSRules": [
                {
                    "AllowedOrigins": ["*"],
                    "AllowedMethods": ["GET", "PUT", "HEAD"],
                    "AllowedHeaders": ["*"],
                    "ExposeHeaders": ["ETag"],
                }
            ]
        },
    )


def stand_ins(options):
    stand_ins = StandIns(options).start()
    print("Stand-ins running. Press Ctrl+C to stop.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        stand_ins.stop()


def serve(options):
    stand_ins = StandIns(options).start()
    other_hosts = [*options.hosts, *os.environ.get("FTH_DEMO_HOSTS", "").split()]
    bind = "0.0.0.0" if other_hosts else "127.0.0.1"
    print(f"Website on {options.origin} (database {options.db})")
    server = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", f"{bind}:{options.port}"], cwd=REPO
    )
    try:
        return server.wait()
    except KeyboardInterrupt:
        server.terminate()
        server.wait()
    finally:
        stand_ins.stop()
