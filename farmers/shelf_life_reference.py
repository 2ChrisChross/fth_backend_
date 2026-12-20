"""Suggested shelf life for Staff, with its source (capstone ticket 24).

Staff type each Crop Type's shelf life in days; the Crop types page shows,
beside it, what published trials found. This table is kept in the code: no
external service is called and nothing is filled in for Staff.

Each figure is a number a primary source reports, in our own words (never
text copied from the paper), with the conditions it was measured in, the
citation, the URL and the day someone checked it against the source. The
research behind it is ``.scratch/capstone-scope/shelf-life-sources.md``.

- A **room-temperature** figure (no cold chain, as Farm to Home's Farmers
  sell) gives the suggestion: a range in whole days, rounded down so it never
  promises more than was measured. The low end is the safer choice.
- A **cold-storage** figure is only shown, labelled as such, when no
  room-temperature figure was found. It is never suggested: produce kept
  without cooling lasts far shorter.

Adding a row (developers): only from a source you opened yourself, with a
figure you read in it. Give the page or table, the conditions, the URL and
the day you checked. Leave out figures you could not read or only saw quoted
elsewhere. Crop types are matched by name and by Crop Alias, case ignored,
so list the usual English and Filipino names.
"""

from dataclasses import dataclass
from datetime import date

ROOM = "room"
COLD = "cold"
CHECKED = date(2026, 12, 20)

ACEDO_1997 = (
    "Acedo, A.L. Jr. (1997). Improving quality and shelf life of vegetables "
    "and fruits by evaporative cooling storage. Transactions of the National "
    "Academy of Science and Technology (Philippines) 19: 97–108"
)
ACEDO_1997_URL = (
    "https://transactions.nast.ph/wp-content/uploads/2026/03/"
    "TNP-1997-19_12_Improving-Quality-and-Shelf-Life-of-Vegetables-and-Fruits.pdf"
)
ACEDO_2009 = (
    "Acedo, A.L. Jr., Hang, Linh, Hanh and Thuy (2009). Conference abstract on "
    "storing kangkong and Chinese mustard. Southeast Asia Symposium on Quality "
    "and Safety of Fresh and Fresh-Cut Produce, Bangkok"
)
ACEDO_2009_URL = "https://phtnet.agri.cmu.ac.th/research/download/pdf/mg857.pdf"
ACIAR_2019 = (
    "ACIAR (2019). Improved postharvest management of fruit and vegetables in "
    "the Southern Philippines and Australia. Final report FR2019-114, project "
    "HORT/2012/098"
)
ACIAR_2019_URL = (
    "https://www.aciar.gov.au/sites/default/files/project-page-docs/"
    "final_report_hort-2012-098.pdf"
)
HANDBOOK_66 = (
    "Gross, K.C., Wang, C.Y. and Saltveit, M. (eds.) (2016). The Commercial "
    "Storage of Fruits, Vegetables, and Florist and Nursery Stocks. USDA "
    "Agriculture Handbook 66"
)
HANDBOOK_66_URL = "https://ageconsearch.umn.edu/record/348552/files/ah66rev.pdf"
MCGREGOR_1989 = (
    "McGregor, B.M. (1989). Tropical Products Transport Handbook, USDA "
    "Agriculture Handbook 668; table as reproduced in Kitinoja, L. and Kader, "
    "A.A., Small-Scale Postharvest Handling Practices, 4th ed., UC Davis"
)
MCGREGOR_1989_URL = "https://www.fao.org/4/ae075e/ae075e15.htm"


@dataclass(frozen=True)
class Figure:
    """One figure from one source. ``low_days`` and ``high_days`` are set
    for a room-temperature figure only: the whole days it supports."""

    kind: str
    figure: str
    temperature: str
    conditions: str
    source: str
    url: str
    low_days: int | None = None
    high_days: int | None = None
    checked: date = CHECKED


@dataclass(frozen=True)
class Reference:
    names: tuple[str, ...]
    figures: tuple[Figure, ...]


TABLE = (
    Reference(
        names=("pechay", "petsay", "pechay tagalog"),
        figures=(
            Figure(
                kind=ROOM,
                figure="2.3 days",
                low_days=2,
                high_days=2,
                temperature="29.1 °C, 78% RH",
                conditions=(
                    "25-day-old crowns kept in open air in Leyte until "
                    "wilting, then yellowing, ended their marketability"
                ),
                source=f"{ACEDO_1997}, Table 3",
                url=ACEDO_1997_URL,
            ),
        ),
    ),
    Reference(
        names=("kangkong", "water spinach", "water convolvulus"),
        figures=(
            Figure(
                kind=ROOM,
                figure="1 day in open air; 3 days in sealed plastic bags",
                low_days=1,
                high_days=3,
                temperature="22–27 °C",
                conditions=(
                    "Trial in Vietnam; the bags were non-perforated polyethylene (LDPE)"
                ),
                source=ACEDO_2009,
                url=ACEDO_2009_URL,
            ),
        ),
    ),
    Reference(
        names=("eggplant", "talong", "aubergine"),
        figures=(
            Figure(
                kind=ROOM,
                figure="5 days",
                low_days=5,
                high_days=5,
                temperature="room temperature (not stated)",
                conditions="Untreated fruit in a Southern Philippines trial",
                source=f"{ACIAR_2019}, p. 48",
                url=ACIAR_2019_URL,
            ),
        ),
    ),
    Reference(
        names=("mango", "carabao mango", "mangga"),
        figures=(
            Figure(
                kind=ROOM,
                figure="10.3 days",
                low_days=10,
                high_days=10,
                temperature="29.1 °C, 78% RH",
                conditions=(
                    "Fruit picked mature-green, about 114 days after flower "
                    "induction; the days include about 9 of ripening. The "
                    "paper does not name the variety"
                ),
                source=f"{ACEDO_1997}, Table 3",
                url=ACEDO_1997_URL,
            ),
            Figure(
                kind=ROOM,
                figure="Decay from 5–6 days",
                low_days=5,
                high_days=6,
                temperature="room temperature (not stated)",
                conditions="Carabao mangoes ripened with carbide, kept in baskets",
                source=f"{ACIAR_2019}, p. 43",
                url=ACIAR_2019_URL,
            ),
        ),
    ),
    Reference(
        names=("banana", "saba", "saba banana"),
        figures=(
            Figure(
                kind=ROOM,
                figure="10.3 days",
                low_days=10,
                high_days=10,
                temperature="29.1 °C, 78% RH",
                conditions=(
                    "Mature Saba bananas; the days include about 9 of "
                    "ripening. The paper gives mango and banana the same "
                    "figures, which may be a printing error"
                ),
                source=f"{ACEDO_1997}, Tables 2 and 3",
                url=ACEDO_1997_URL,
            ),
        ),
    ),
    Reference(
        names=("garlic", "bawang"),
        figures=(
            Figure(
                kind=ROOM,
                figure="1 to 2 months",
                low_days=30,
                high_days=60,
                temperature="20–30 °C, under 75% RH",
                conditions="Cured, dry bulbs",
                source=f"{HANDBOOK_66}, Garlic (citing Hardenburg et al. 1986)",
                url=HANDBOOK_66_URL,
            ),
        ),
    ),
    # Only cold-storage figures were found for these.
    Reference(
        names=("tomato", "kamatis"),
        figures=(
            Figure(
                kind=COLD,
                figure="1–3 weeks",
                temperature="18–22 °C",
                conditions="Fruit picked mature-green",
                source=MCGREGOR_1989,
                url=MCGREGOR_1989_URL,
            ),
            Figure(
                kind=COLD,
                figure="4–7 days",
                temperature="13–15 °C",
                conditions="Fruit picked firm-ripe",
                source=MCGREGOR_1989,
                url=MCGREGOR_1989_URL,
            ),
        ),
    ),
    Reference(
        names=("okra",),
        figures=(
            Figure(
                kind=COLD,
                figure="7–14 days",
                temperature="7–10 °C, over 90% RH",
                conditions="Pods",
                source=f"{HANDBOOK_66}, Okra",
                url=HANDBOOK_66_URL,
            ),
        ),
    ),
    Reference(
        names=("calamansi", "kalamansi", "calamondin"),
        figures=(
            Figure(
                kind=COLD,
                figure="2 weeks",
                temperature="9–10 °C, 90% RH",
                conditions="Calamondin fruit",
                source=MCGREGOR_1989,
                url=MCGREGOR_1989_URL,
            ),
        ),
    ),
    Reference(
        names=("onion", "sibuyas"),
        figures=(
            Figure(
                kind=COLD,
                figure="6–9 months",
                temperature="0 °C, 65–75% RH",
                conditions="Pungent dry bulb onions",
                source=f"{HANDBOOK_66}, Onion",
                url=HANDBOOK_66_URL,
            ),
        ),
    ),
    Reference(
        names=("bitter gourd", "bitter melon", "ampalaya"),
        figures=(
            Figure(
                kind=COLD,
                figure="2–3 weeks",
                temperature="12–13 °C",
                conditions="Bitter melon fruit",
                source=MCGREGOR_1989,
                url=MCGREGOR_1989_URL,
            ),
        ),
    ),
    Reference(
        names=("string bean", "long bean", "yardlong bean", "sitaw", "sitao"),
        figures=(
            Figure(
                kind=COLD,
                figure="8–12 days",
                temperature="5–7.5 °C",
                conditions=("Snap beans; the handbook says long beans are similar"),
                source=f"{HANDBOOK_66}, Bean",
                url=HANDBOOK_66_URL,
            ),
        ),
    ),
    Reference(
        names=("squash", "kalabasa", "calabaza", "pumpkin"),
        figures=(
            Figure(
                kind=COLD,
                figure="2–3 months",
                temperature="10–13 °C",
                conditions="Pumpkins and winter squash",
                source=f"{HANDBOOK_66}, Pumpkin and Winter Squash",
                url=HANDBOOK_66_URL,
            ),
        ),
    ),
    Reference(
        names=("ginger", "luya"),
        figures=(
            Figure(
                kind=COLD,
                figure="60–90 days",
                temperature="12–14 °C",
                conditions="Mature rhizomes",
                source=f"{HANDBOOK_66}, Ginger",
                url=HANDBOOK_66_URL,
            ),
        ),
    ),
)


def normal(name):
    return " ".join((name or "").split()).casefold()


BY_NAME = {normal(name): reference for reference in TABLE for name in reference.names}


def reference_for(names):
    """The row for the first of ``names`` (a crop type's own name, then its
    Crop Aliases) that the table knows, case ignored, or None."""
    return next(
        (BY_NAME[normal(name)] for name in names if normal(name) in BY_NAME), None
    )


@dataclass(frozen=True)
class Suggestion:
    """What the Crop types page shows for one crop type. ``low_days`` and
    ``high_days`` are None when only cold-storage figures were found: then
    nothing is suggested."""

    low_days: int | None
    high_days: int | None
    room: tuple[Figure, ...]
    cold: tuple[Figure, ...]


def suggestion_for(names):
    """The suggestion for a crop type known by ``names``, or None when the
    table has no figure for it."""
    reference = reference_for(names)
    if reference is None:
        return None
    room = tuple(item for item in reference.figures if item.kind == ROOM)
    cold = tuple(item for item in reference.figures if item.kind == COLD)
    if not room:
        return Suggestion(None, None, (), cold)
    return Suggestion(
        min(item.low_days for item in room),
        max(item.high_days for item in room),
        room,
        cold,
    )


def crop_type_suggestion(crop_type):
    """The suggestion for a CropType, matched by its name and its Crop
    Aliases (prefetch ``aliases`` for a list)."""
    names = [crop_type.crop_name, *(alias.alias for alias in crop_type.aliases.all())]
    return suggestion_for(names)
