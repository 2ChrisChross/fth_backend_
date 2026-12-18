"""Create demo Orders through the API, up to any stage."""

import datetime
import uuid

from django.utils import timezone

from .api import Api
from .skip_ahead import skip_ahead_in_thread

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 996


def make_order(api, stage, buyer="demo_buyer", pickup=False, days=2):
    """Create an Order up to `stage` and return its id.

    Stages: proposed | accepted | chosen | picked_up | arrived. A Buyer Pickup
    (`pickup=True`) only has proposed | accepted | picked_up.
    """
    b = api.login("businesses", buyer)
    farmer = api.login("farmers", "demo_farmer")
    mover = api.login("movers", "demo_mover")
    body = {
        "listing_id": 1,
        "quantity_kg": "20.00",
        "agreed_price_per_kg": "40.00",
        "idempotency_key": str(uuid.uuid4()),
    }
    if pickup:
        body["delivery_choice"] = "buyer_pickup"
    s, d = api.call("POST", "/api/businesses/v3/orders/", b, body)
    assert s == 201, d
    oid = d["order_id"]

    def post(path, token, payload=None, expected=200):
        status, data = api.call("POST", path, token, payload)
        assert status == expected, (path, status, data)
        return data

    if stage != "proposed":
        date = (timezone.localdate() + datetime.timedelta(days=days)).isoformat()
        post(f"/api/farmers/v3/orders/{oid}/accept/", farmer, {"pickup_date": date})
    if pickup:
        if stage == "picked_up":
            post(f"/api/farmers/v3/orders/{oid}/picked-up/", farmer, {})
        return oid
    if stage in ("chosen", "picked_up", "arrived"):
        post(f"/api/movers/open-deliveries/{oid}/choose/", mover, expected=201)
    if stage in ("picked_up", "arrived"):
        for pair in (1, 2, 3):
            trip = {"driver_id": pair, "vehicle_id": pair, "order_ids": [oid]}
            s, d = api.call("POST", "/api/movers/v3/trips/", mover, trip)
            if s == 201:
                break
        assert s == 201, d
        post(f"/api/movers/v3/deliveries/{oid}/picked-up/", mover, {})
    if stage == "arrived":
        slot = post(
            f"/api/movers/v3/deliveries/{oid}/photo-slot/",
            mover,
            {"content_type": "image/jpeg", "size": len(JPEG)},
        )
        headers = slot.get("upload_headers") or {"Content-Type": "image/jpeg"}
        api.call("PUT", slot["upload_url"], raw=JPEG, headers=headers)
        photo = {"photo": slot["upload_token"]}
        post(f"/api/movers/v3/deliveries/{oid}/arrived/", mover, photo)
    return oid


def make_states(options):
    """Orders in every state, for trying out (or auditing) every button."""
    api = Api(options.origin)
    for label, args in (
        ("proposed", dict(stage="proposed")),
        ("accepted", dict(stage="accepted")),
        ("chosen", dict(stage="chosen")),
        ("picked_up", dict(stage="picked_up")),
        ("arrived", dict(stage="arrived")),
        ("arrived", dict(stage="arrived")),
        ("accepted, Buyer Pickup", dict(stage="accepted", pickup=True)),
        ("picked_up, Buyer Pickup", dict(stage="picked_up", pickup=True)),
        ("accepted, Pickup Date tomorrow", dict(stage="accepted", days=1)),
    ):
        print(f"{label} -> Order #{make_order(api, **args)}")
    unchosen = make_order(api, "accepted", "demo_buyer2")
    skip_ahead_in_thread(unchosen, 49)
    print(f"unchosen, Buyer offered a choice -> Order #{unchosen}")
    unpaid = make_order(api, "arrived", "demo_buyer2")
    skip_ahead_in_thread(unpaid, 25)
    print(f"unpaid past 24 hours -> Order #{unpaid}")
