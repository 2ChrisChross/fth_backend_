"""Helpers for the 8-character Verification Codes that Staff mail on paper."""

import re

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
# Room for a code typed with spaces or dashes, e.g. "abcd-efgh" or "AB CD EF GH".
CODE_INPUT_MAX_LENGTH = 32

_SEPARATORS = re.compile(r"[\s\-]+")


def normalize_code(code):
    """Return the code as printed: separators removed, letters upper-cased.

    Codes are printed in upper case from an alphabet with no lower-case letters,
    so this only undoes typing differences. Use it for hashed codes only; codes
    from before the review workflow are compared exactly as stored.
    """
    return _SEPARATORS.sub("", str(code or "")).upper()
