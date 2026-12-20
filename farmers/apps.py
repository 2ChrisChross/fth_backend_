from django.apps import AppConfig


class FarmersConfig(AppConfig):
    name = "farmers"

    def ready(self):
        from businesses.order_signals import delivery_opened

        delivery_opened.connect(
            suggest_shared_pickup_later, dispatch_uid="farmers_shared_pickup"
        )


def suggest_shared_pickup_later(**kwargs):
    """A new Open Delivery may have nearby Farms shipping the same way: nudge
    its Farmer, and theirs, towards Shared pickup (capstone ticket 28)."""
    from .shared_pickup import suggest_after_commit

    suggest_after_commit(**kwargs)
