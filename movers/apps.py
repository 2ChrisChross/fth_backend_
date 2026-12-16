from django.apps import AppConfig


class MoversConfig(AppConfig):
    name = "movers"
    # The app label is part of the database's identity: Django's migration
    # history, content types, permissions and the logistics_* table names all
    # use it. The Python package was renamed (ticket 06); the label was not.
    label = "logistics"
    verbose_name = "Movers"
