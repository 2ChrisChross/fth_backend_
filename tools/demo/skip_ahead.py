"""Pretend HOURS have passed for one Order: move its clocks back, then run the
scheduled deadline job."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO


def skip_ahead(order_id, hours, quiet=False):
    import django

    django.setup()
    from django.core.management import call_command
    from django.db import connection, models, transaction

    from businesses.models import OrderStatusChange, OrderTerms
    from movers.models import Delivery
    from payments.models import Payment

    shift = timedelta(hours=hours)

    def rewind(queryset):
        model = queryset.model
        for row in queryset:
            changed = {}
            for field in model._meta.concrete_fields:
                value = getattr(row, field.attname)
                if value is None:
                    continue
                if isinstance(field, models.DateTimeField):
                    changed[field.attname] = value - shift
                elif isinstance(field, models.DateField):
                    changed[field.attname] = value - timedelta(days=hours // 24)
            if changed:
                model.objects.filter(pk=row.pk).update(**changed)

    with transaction.atomic():
        rewind(OrderTerms.objects.filter(order_id=order_id))
        rewind(Delivery.objects.filter(order_id=order_id))
        rewind(Payment.objects.filter(order_id=order_id))
        rewind(OrderStatusChange.objects.filter(order_id=order_id))
    out = StringIO()
    call_command("process_order_deadlines", stdout=out)
    connection.close()
    if not quiet:
        print(f"Order #{order_id}: {hours} hours have passed.")
        print(out.getvalue())


def skip_ahead_in_thread(order_id, hours):
    """skip_ahead from code that drives a browser: Playwright's event loop makes
    Django refuse database work on the thread that runs it."""
    with ThreadPoolExecutor(1) as pool:
        pool.submit(skip_ahead, order_id, hours, True).result()
