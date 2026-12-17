"""How every Staff Accounts list is searched and filtered (UI refresh
ticket 15): a search box, status chips and a sort are always visible; the
other filters sit behind "Filters". ``list_toolbar`` builds what
``dashboard/_list_toolbar.html`` draws, so the lists all work the same way.
"""

from dataclasses import dataclass, field

# A Verified Account's status, as every list and Reports show it.
VERIFIED_LABELS = {1: "Verified", 2: "Rejected"}
VERIFIED_TONES = {1: "tone-done", 2: "tone-danger"}


def verified_label(value):
    return VERIFIED_LABELS.get(value, "Pending")


def verified_tone(value):
    return VERIFIED_TONES.get(value, "tone-wait")


# A Vehicle's condition (current_health_status); a blank one is Pending.
VEHICLE_CONDITIONS = (
    ("pending", 0, "Pending"),
    ("healthy", 1, "Healthy"),
    ("maintenance", 2, "Maintenance"),
    ("disabled", 3, "Disabled"),
)
CONDITION_TONES = {0: "tone-wait", 1: "tone-done", 2: "tone-wait", 3: "tone-danger"}


def condition_label(value):
    return {number: label for _key, number, label in VEHICLE_CONDITIONS}.get(
        int(value or 0), "Pending"
    )


@dataclass
class Chip:
    label: str
    url: str
    active: bool


@dataclass
class Toolbar:
    """What the list toolbar draws: see dashboard/_list_toolbar.html."""

    search_label: str
    query: str
    status_param: str
    status: str
    chips: list
    sort_options: list = field(default_factory=list)
    sort: str = ""
    filter_form: object = None
    clear_url: str = ""
    hidden: list = field(default_factory=list)

    @property
    def active_filters(self):
        """How many of the fields behind "Filters" are in use."""
        form = self.filter_form
        if form is None or not form.is_bound:
            return 0
        return sum(
            1 for name in form.fields if form.data.get(name) not in (None, "", "all")
        )


def chips(request, param, options, current):
    """Links that keep the other filters and set ``param`` to each option
    (value, label); the current one is marked active."""
    chips = []
    for value, label in options:
        params = request.GET.copy()
        params.pop("page", None)
        params[param] = value
        chips.append(Chip(label, f"?{params.urlencode()}", value == current))
    return chips


def list_toolbar(
    request,
    *,
    search_label,
    status_param,
    status,
    status_options,
    sort_options=(),
    sort="",
    filter_form=None,
    hidden=(),
):
    """The toolbar of one list. ``hidden`` names request parameters the
    search form must keep (besides the status)."""
    kept = [(name, request.GET.get(name)) for name in hidden if request.GET.get(name)]
    return Toolbar(
        search_label=search_label,
        query=(request.GET.get("q") or "").strip(),
        status_param=status_param,
        status=status,
        chips=chips(request, status_param, status_options, status),
        sort_options=list(sort_options),
        sort=sort,
        filter_form=filter_form,
        clear_url=request.path,
        hidden=kept,
    )
