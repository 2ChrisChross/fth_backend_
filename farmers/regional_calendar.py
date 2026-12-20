"""The regional crop calendar (capstone ticket 08).

Staff keep, per crop type, the seasons it is typically planted, harvested and
available in Central Luzon (a crop type may have several, by area). Farmers
read them while planning a Listing's own calendar, and Buyers see the season
of a Preorder Listing's harvest. Informational only: never a guarantee of
yield (paper Chapter II, production risk). A month range may run across the
new year (November to February).
"""

from .models import RegionalSeason

MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
DISCLAIMER = (
    "Typical seasons in Central Luzon, for planning only: not a guarantee of yield."
)


def months_between(first, last):
    """The month numbers from ``first`` to ``last``, across the new year."""
    months, month = [first], first
    while month != last:
        month = month % 12 + 1
        months.append(month)
    return months


def span(first, last):
    """'from January to April', or 'in July' for one month."""
    if first == last:
        return f"in {MONTHS[first - 1]}"
    return f"from {MONTHS[first - 1]} to {MONTHS[last - 1]}"


def months_data(first, last):
    if first is None or last is None:
        return None
    return {"from_month": first, "to_month": last}


def available_months(season):
    """The availability months, or the harvest months when none are set."""
    if season.available_from_month and season.available_to_month:
        return season.available_from_month, season.available_to_month
    return season.harvest_from_month, season.harvest_to_month


def summary(season, crop_name):
    """'Tomato is usually planted in Pampanga from October to November and
    harvested from January to April.'"""
    name = crop_name or "This crop"
    harvest = span(season.harvest_from_month, season.harvest_to_month)
    if season.planting_from_month and season.planting_to_month:
        planting = span(season.planting_from_month, season.planting_to_month)
        return (
            f"{name} is usually planted in {season.area} {planting} and "
            f"harvested {harvest}."
        )
    return f"{name} is usually harvested in {season.area} {harvest}."


def availability(season):
    """'Usually available from January to May (Pampanga).'"""
    return f"Usually available {span(*available_months(season))} ({season.area})."


def season_data(season, crop_name):
    first, last = available_months(season)
    return {
        "season_id": season.pk,
        "area": season.area,
        "planting": months_data(season.planting_from_month, season.planting_to_month),
        "harvest": months_data(season.harvest_from_month, season.harvest_to_month),
        "available": months_data(first, last),
        "note": season.note,
        "source": season.source,
        "summary": summary(season, crop_name),
        "availability": availability(season),
    }


def seasons_of(crop_type_id):
    return RegionalSeason.objects.filter(crop_type_id=crop_type_id).order_by(
        "harvest_from_month", "area", "season_id"
    )


def calendar_data(crop_type):
    return {
        "crop_type_id": crop_type.pk,
        "crop_name": crop_type.crop_name,
        "disclaimer": DISCLAIMER,
        "seasons": [
            season_data(season, crop_type.crop_name)
            for season in seasons_of(crop_type.pk)
        ],
    }


def season_for_harvest(crop_type, harvest_start):
    """A Preorder's season: the first whose harvest or availability months
    include the month its harvest starts, or None."""
    if crop_type is None or harvest_start is None:
        return None
    for season in seasons_of(crop_type.pk):
        harvest = months_between(season.harvest_from_month, season.harvest_to_month)
        available = months_between(*available_months(season))
        if harvest_start.month in harvest or harvest_start.month in available:
            return season_data(season, crop_type.crop_name)
    return None
