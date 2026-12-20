"""Produce Categories (capstone ticket 25; GLOSSARY: Produce Category).

Staff keep them on the Crop types page. Only an active category takes new
Listings, is offered for a crop type and can be filtered by; a retired one
keeps its crop types and the Listings already up.
"""

from .models import ProduceCategory


def active_categories():
    return ProduceCategory.objects.filter(retired_at__isnull=True).order_by(
        "name", "slug"
    )


def active_choices():
    """(key, name) of every active category, by name: for a picker."""
    return list(active_categories().values_list("slug", "name"))


def is_active(key):
    return active_categories().filter(slug=key).exists()
