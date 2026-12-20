"""Template tags of the shared look (UI refresh ticket 05).

``{% load look %}``, then:

- ``{% icon_sprite %}`` once per page (the frame does it): every stored Lucide
  icon as an inline ``<symbol>``, so templates and scripts can draw icons
  without loading anything from another site;
- ``{% icon "name" %}`` or ``{% icon "name" label="Paid" %}``: one icon. An
  unlabelled icon is hidden from screen readers; a labelled one is read out;
- ``{% contact_help %}``: "Contact Farm to Home" with the contact settings
  (capstone ticket 47); the frame puts it at the end of every portal page.
"""

import re
from functools import lru_cache

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from shared.look import ICON_DIR, icon_names

register = template.Library()

_INNER = re.compile(r"<svg[^>]*>(.*)</svg>", re.S)


@lru_cache(maxsize=1)
def _sprite():
    symbols = []
    for path in sorted(ICON_DIR.glob("*.svg")):
        inner = _INNER.search(path.read_text(encoding="utf-8")).group(1)
        inner = re.sub(r"\s+", " ", inner).strip()
        symbols.append(
            f'<symbol id="fth-i-{path.stem}" viewBox="0 0 24 24">{inner}</symbol>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" hidden aria-hidden="true" '
        f'style="display:none">{"".join(symbols)}</svg>'
    )


@register.inclusion_tag("shared/_contact.html")
def contact_help():
    from shared.account_pages import account_page_context

    return account_page_context()


@register.simple_tag
def icon_sprite():
    # Safe: built only from the SVG files stored in the repo.
    return mark_safe(_sprite())


@register.simple_tag
def icon(name, label="", extra_class=""):
    if name not in icon_names():
        raise template.TemplateSyntaxError(f"No icon {name!r} in {ICON_DIR}")
    cls = f"fth-icon {extra_class}".strip()
    if label:
        return format_html(
            '<svg class="{}" role="img" aria-label="{}" focusable="false">'
            '<use href="#fth-i-{}"></use></svg>',
            cls,
            label,
            name,
        )
    return format_html(
        '<svg class="{}" aria-hidden="true" focusable="false">'
        '<use href="#fth-i-{}"></use></svg>',
        cls,
        name,
    )
