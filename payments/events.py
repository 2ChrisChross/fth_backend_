"""Remembering gateway webhook events, so a repeat changes nothing.

Call first_time() inside the same transaction that applies the event, after
finding what it is about: if applying it fails, or it is about something we
don't know yet (a confirmation that beat our own record of the request), the
event is not remembered and the gateway's retry is processed normally.
"""

from django.db import IntegrityError, transaction

from .models import GatewayEvent


def first_time(gateway_name, event_id, event_type, payload):
    """Record the event; False if it was already recorded."""
    try:
        with transaction.atomic():
            GatewayEvent.objects.create(
                gateway=gateway_name,
                event_id=event_id,
                event_type=event_type,
                payload=payload,
            )
    except IntegrityError:
        return False
    return True
