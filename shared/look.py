"""The shared look's page frame (UI refresh ticket 05).

A portal describes its menu once, as a ``Frame``, and its pages extend
``shared/frame.html`` with that frame in the context as ``frame``. The frame
template draws the sidebar on a computer and, on a phone, a top bar plus at
most five bottom tabs, with "More" holding the rest. How to use it is in
docs/ARCHITECTURE.md §14 "The shared look".
"""

from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

ICON_DIR = Path(__file__).resolve().parent / "static" / "shared" / "icons"
PORTALS = ("farmer", "buyer", "mover", "staff")
MAX_TABS = 5


@lru_cache(maxsize=1)
def icon_names():
    """Names of the Lucide icons stored in the repo."""
    return frozenset(path.stem for path in ICON_DIR.glob("*.svg"))


@dataclass(frozen=True)
class MenuItem:
    """One menu entry.

    ``key`` names the page (a hash portal's view, e.g. "orders"); ``href``
    defaults to ``#<key>``. ``icon`` is a Lucide name from
    shared/static/shared/icons. ``badge`` is the data attribute a portal
    script fills with a count (e.g. "data-unread"). ``phone_tab`` says
    whether the item is a bottom tab on a phone; it matters only when the
    menu has more than five items, and then at most four may be tabs.

    A server-rendered portal may also give ``group``, the heading the item
    sits under in the sidebar and More (items of a group must be next to
    each other), and ``count``, a queue size it already knows: drawn in the
    item's badge, and left empty (so hidden) when 0.
    """

    key: str
    label: str
    icon: str
    href: str = ""
    badge: str = ""
    phone_tab: bool = True
    group: str = ""
    count: int | None = None

    @property
    def has_badge(self):
        return bool(self.badge) or self.count is not None

    @property
    def url(self):
        return self.href or f"#{self.key}"


@dataclass(frozen=True)
class Frame:
    """A portal's frame: its accent (``portal``), its label and its menu."""

    portal: str
    label: str
    items: tuple = field(default_factory=tuple)
    active: str = ""

    def __post_init__(self):
        object.__setattr__(self, "items", tuple(self.items))
        if self.portal not in PORTALS:
            raise ValueError(f"portal must be one of {PORTALS}, not {self.portal!r}")
        known = icon_names()
        for item in self.items:
            if item.icon not in known:
                raise ValueError(f"{item.key}: no icon {item.icon!r} in {ICON_DIR}")
        if len(self.items) > MAX_TABS and len(self._tab_items()) > MAX_TABS - 1:
            raise ValueError(
                f"{self.portal}: a menu of {len(self.items)} items may mark "
                f"at most {MAX_TABS - 1} as phone tabs; the rest go under More"
            )

    def _tab_items(self):
        return tuple(item for item in self.items if item.phone_tab)

    @property
    def tabs(self):
        """The bottom tabs on a phone (without "More")."""
        return self.items if len(self.items) <= MAX_TABS else self._tab_items()

    @property
    def more(self):
        """The items under "More" on a phone."""
        tabs = self.tabs
        return tuple(item for item in self.items if item not in tabs)

    @property
    def active_in_more(self):
        """Whether the current page is one of the items under "More"."""
        return any(item.key == self.active for item in self.more)

    @property
    def bell(self):
        """The Notifications item when it sits under More on a phone: the
        top bar then shows it as a bell with the unread count (ticket 18)."""
        return next((item for item in self.more if item.key == "notifications"), None)

    @property
    def home_url(self):
        return self.items[0].url if self.items else "#"

    def at(self, key):
        """The same frame with ``key`` as the current page (server-rendered pages)."""
        return replace(self, active=key)
