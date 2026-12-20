"""What the Buyer web portal's public pages need besides their templates."""

from dashboard.region3 import geography
from shared.account_pages import NATIONAL_ID, Document

# The documents a Buyer sends (businesses/registration_v2.py DOCUMENT_TYPES),
# as the registration page and the "send your documents again" form explain
# them.
BUYER_DOCUMENTS = (
    Document("national_id", "Valid ID", *NATIONAL_ID),
    Document(
        "birth_certificate",
        "Birth certificate",
        "Your PSA birth certificate.",
        "Confirms your full name and date of birth.",
    ),
    Document(
        "business_permit",
        "Business permit",
        "The mayor's or business permit, or the DTI or SEC registration, of your "
        "business.",
        "Shows your business is registered.",
    ),
    Document(
        "business_utility_bill",
        "Business utility bill",
        "A recent electricity or water bill for the business address.",
        "Shows your business is at the address you gave.",
    ),
)


def region3_places():
    """Each Region III province and its towns and cities, in the catalogue's
    spelling, for the Marketplace's place filters (capstone ticket 06). A
    template calls it when it renders."""
    provinces, _ = geography()
    return [
        {"name": item["name"], "towns": sorted(city["name"] for city in item["cities"])}
        for item in provinces
    ]
