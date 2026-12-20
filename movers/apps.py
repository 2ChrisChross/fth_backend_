from django.apps import AppConfig


class MoversConfig(AppConfig):
    name = "movers"
    # The app label is part of the database's identity: Django's migration
    # history, content types, permissions and the logistics_* table names all
    # use it. The Python package was renamed (ticket 06); the label was not.
    label = "logistics"
    verbose_name = "Movers"

    def ready(self):
        from businesses.order_signals import delivery_opened

        delivery_opened.connect(
            announce_ready_loads_later, dispatch_uid="movers_ready_loads"
        )


def announce_ready_loads_later(**kwargs):
    """A new Open Delivery may complete a Ready Load (capstone ticket 11).
    Imported here, not at the top: the movers app loads before the Order
    flow it reacts to."""
    from .ready_loads import announce_after_commit

    announce_after_commit()
