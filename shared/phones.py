"""Philippine mobile number normalisation.

Canonical form is E.164: ``+639XXXXXXXXX``. Every write stores that form when
the input is a recognisable PH mobile number; anything else is stored trimmed,
as before.

Older rows may still hold other spellings (``09…``, ``639…``, with spaces), so
lookups match every equivalent form via :func:`phone_lookup_values` until
``manage.py normalize_phone_numbers --apply`` has rewritten them.
"""

import re

_SEPARATORS = re.compile(r"[\s().-]")


def _national_digits(value):
    """The 10 digits after +63 (``9XXXXXXXXX``), or None if not a PH mobile."""
    if not isinstance(value, str):
        return None
    cleaned = _SEPARATORS.sub("", value.strip())
    digits = cleaned[1:] if cleaned.startswith("+") else cleaned
    if not digits.isdigit():
        return None
    if digits.startswith("63") and len(digits) == 12:
        national = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        national = digits[1:]
    elif len(digits) == 10:
        national = digits
    else:
        return None
    return national if national.startswith("9") else None


def normalize_phone(value):
    """Canonical ``+639XXXXXXXXX`` for PH mobiles; other input is only trimmed."""
    national = _national_digits(value)
    if national is None:
        return value.strip() if isinstance(value, str) else value
    return f"+63{national}"


def phone_lookup_values(value):
    """All stored spellings that mean the same number, for ``__in`` lookups."""
    if not isinstance(value, str) or not value.strip():
        return []
    values = {value, value.strip()}
    national = _national_digits(value)
    if national is not None:
        values |= {f"+63{national}", f"63{national}", f"0{national}", national}
    return sorted(values)
