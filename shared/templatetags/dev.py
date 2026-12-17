"""Development-only material (UI refresh ticket 07).

``{% load dev %}{% dev_mode as dev %}{% if dev %}…{% endif %}`` shows test-only
material (the example conversation; registration's testing note and PREVIEW)
only while the site runs with DEBUG on.
It reads settings.DEBUG itself, so it needs no context processor and works on
every page, whatever INTERNAL_IPS says.
"""

from django import template
from django.conf import settings

register = template.Library()


@register.simple_tag
def dev_mode():
    return bool(settings.DEBUG)
