"""Start the demo: road-distance stand-in, photo storage emulator, website.

The stand-ins run inside this process and stop with it. If another demo already
runs them on the same ports, this one uses them; they then stop with that demo.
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


class RoadDistance(BaseHTTPRequestHandler):
    """Stands in for OpenRouteService directions: the straight-line distance
    times 1.3, as {"routes": [{"summary": {"distance": metres}}]}."""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        a, b = body["coordinates"]
        metres = round(km(a, b) * 1.3 * 1000, 1)
        data = json.dumps({"routes": [{"summary": {"distance": metres}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def start_stand_ins(options):
    """Start whichever stand-in is not already running; return a stop function."""
    stops = []
    if listening(options.road_port):
        print(f"Road-distance stand-in already on :{options.road_port}")
    else:
        road = ThreadingHTTPServer(("127.0.0.1", options.road_port), RoadDistance)
        threading.Thread(target=road.serve_forever, daemon=True).start()
        stops.append(road.shutdown)
        print(f"Road-distance stand-in on :{options.road_port}")
    if listening(options.storage_port):
        print(f"Photo storage emulator already on :{options.storage_port}")
    else:
        from moto.server import ThreadedMotoServer

        storage = ThreadedMotoServer(ip_address="127.0.0.1", port=options.storage_port)
        storage.start()
        stops.append(storage.stop)
        print(f"Photo storage emulator on :{options.storage_port}")
    create_bucket(options)

    def stop():
        for s in stops:
            s()

    return stop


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
    if options.bucket not in existing:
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
    stop = start_stand_ins(options)
    print("Stand-ins running. Press Ctrl+C to stop.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        stop()


def serve(options):
    stop = start_stand_ins(options)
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
        stop()
