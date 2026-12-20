"""The pages a person sees before they have an Account (UI refresh ticket 16):
each portal's sign-in page and its step-by-step registration.

The pages are static shells over the JSON API. The server adds only what a
template cannot know: how to contact Farm to Home. Whether this is a
development site (the testing note and PREVIEW show only then) is the
documented ``{% dev_mode %}`` gate (shared/templatetags/dev.py).
"""

import re
from typing import NamedTuple

from django.conf import settings
from django.views.generic import TemplateView

from shared.verification_codes import CODE_INPUT_MAX_LENGTH

ANY_FILE = "image/jpeg,image/png,application/pdf"
PHOTO = "image/jpeg,image/png"


class Document(NamedTuple):
    """One registration document, as its upload tile explains it."""

    doc_type: str  # the API's document type
    label: str
    counts: str  # what counts as this document
    why: str  # why Farm to Home needs it
    accept: str = ANY_FILE

    @property
    def kinds(self):
        return "JPG or PNG" if self.accept == PHOTO else "JPG, PNG or PDF"


NATIONAL_ID = (
    "A government ID with your photo: PhilSys national ID, driver's license, "
    "passport or UMID.",
    "Shows who you are.",
)


def account_page_context():
    phone = settings.CONTACT_PHONE
    return {
        "contact_phone": phone,
        "contact_phone_link": re.sub(r"[^\d+]", "", phone),
        "contact_email": settings.CONTACT_EMAIL,
        "code_max_length": CODE_INPUT_MAX_LENGTH,
    }


class AccountPage(TemplateView):
    """A sign-in or registration page: TemplateView plus account_page_context()."""

    def get_context_data(self, **kwargs):
        return {**super().get_context_data(**kwargs), **account_page_context()}
