"""Nothing a person gave us is ever erased (soft deletes ticket 01, the
owner's rule of 2026-12-24): every delete of their data is a soft delete.

The guard: every ``.delete(`` and every erase of a stored file
(``delete_object(``) in code that is not a test or a migration is listed
below, with why it may be there. A new one fails this test until it is
listed, so a hard delete of a person's data can't slip in unnoticed:
soft-delete it instead (``deleted_at``, as Listings, expense lines, crop
growth photos, Vehicles, Drivers and Accounts are), or, for a main photo,
record it as a ``PastPhoto``. A live link that must go (who is blocked now,
what is on a Trip now) is copied to a history table first, in the same
transaction (soft deletes ticket 02)."""

import re
from pathlib import Path

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parent.parent
SKIPPED_DIRS = {".venv", "venv", "node_modules", "migrations", ".git", ".claude"}

# ``farmers.listings.delete`` is the Listing module's own soft delete.
DELETE_CALL = r"(?<!listings)\.delete\("
# Calls, not the storage client's own definition.
FILE_ERASE = r"(?<!def )delete_object\("

# file: (number of ``.delete(`` calls, why they are allowed).
ALLOWED_DELETES = {
    # Staff settings tables (ticket: left alone).
    "dashboard/crop_names.py": (1, "Staff removes a Crop Alias they added"),
    "dashboard/crop_types.py": (1, "Staff deletes an unused Produce Category"),
    "dashboard/rate_card.py": (1, "Staff deletes a Rate Card band"),
    "dashboard/regional_calendar.py": (1, "Staff deletes a Regional Season"),
    "dashboard/weight_thresholds.py": (1, "Staff deletes a weight threshold"),
    # Test and demo tools.
    "farmers/mock_buyers.py": (2, "a Farmer's mock Buyer for trying the app"),
    "shared/fake_sms.py": (1, "the local fake SMS outbox"),
    "shared/management/commands/seed_farms.py": (5, "seed data only"),
    "shared/management/commands/seed_users.py": (16, "seed data only"),
    # Tokens and links that expire or are replaced, not a person's data.
    "farmers/tokens.py": (1, "revoked refresh tokens past their expiry"),
    "shared/push.py": (3, "push device tokens"),
    "shared/management/commands/run_daily_maintenance.py": (1, "expired rows"),
    # Live links only (soft deletes ticket 02): each is copied to its history
    # first, in the same transaction.
    "movers/trips.py": (
        1,
        "live link only; history kept in TRIP_MANIFEST_HISTORY "
        "(a Delivery leaving its Trip)",
    ),
    "shared/conversations.py": (
        1,
        "live link only; history kept in MESSAGE_BLOCK_HISTORY (unblocking)",
    ),
}

# file: (number of ``delete_object(`` calls, why they are allowed).
ALLOWED_FILE_ERASES = {
    "farmers/r2.py": (1, "the storage client itself"),
    "farmers/photos_v2.py": (
        1,
        "_discard: the pending copy of an upload once it is claimed, or a "
        "just-uploaded file when its request fails",
    ),
    "farmers/registration_v2.py": (1, "uploads of a registration that failed"),
    "farmers/views_v2.py": (2, "the pending copy, or an upload whose request failed"),
    # Also erases the replaced documents' files on a Buyer's or Mover's
    # reapply (their rows stay, storage_key set to NULL): kept for the owner
    # to decide against the Data Privacy Act (.scratch/private/WHILE-YOU-WERE-AWAY.md).
    "shared/account_documents.py": (
        1,
        "uploads of a registration that failed, and replaced documents on reapply",
    ),
    "shared/conversations.py": (1, "uploads of a message that failed"),
    "businesses/arrival_photos.py": (1, "an arrival photo whose request failed"),
    "farmers/mock_buyers.py": (1, "a mock Buyer's test uploads"),
    "farmers/management/commands/check_r2.py": (1, "its own test object"),
    # A privacy decision for the owner (soft deletes ticket 01: left alone).
    "farmers/management/commands/purge_rejected_documents.py": (1, "owner's call"),
    "shared/management/commands/purge_rejected_account_documents.py": (
        2,
        "owner's call",
    ),
}


def source_files():
    for path in ROOT.rglob("*.py"):
        parts = set(path.relative_to(ROOT).parts)
        if parts & SKIPPED_DIRS:
            continue
        name = path.name
        if name.startswith("test") or name == "tests.py" or "tests" in parts:
            continue
        yield path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")


def counts(pattern):
    found = {}
    for name, text in source_files():
        number = len(re.findall(pattern, text))
        if number:
            found[name] = number
    return found


class NoHardDeletesTests(SimpleTestCase):
    def test_every_delete_call_is_one_allowed(self):
        self.assertEqual(
            counts(DELETE_CALL),
            {name: number for name, (number, _why) in ALLOWED_DELETES.items()},
            "A new .delete() call: a person's data is soft-deleted, never "
            "erased (shared/test_no_hard_deletes.py says how).",
        )

    def test_every_erase_of_a_stored_file_is_one_allowed(self):
        self.assertEqual(
            counts(FILE_ERASE),
            {name: number for name, (number, _why) in ALLOWED_FILE_ERASES.items()},
            "A new erase of a stored file: keep the file (shared/"
            "test_no_hard_deletes.py says how).",
        )

    def test_the_soft_deleted_places_erase_nothing(self):
        for name in (
            "dashboard/farmer_views.py",
            "farmers/marketplace.py",
            "farmers/listings.py",
            "movers/operations.py",
        ):
            with self.subTest(file=name):
                text = (ROOT / name).read_text(encoding="utf-8")
                self.assertNotRegex(text, DELETE_CALL)
                self.assertNotRegex(text, FILE_ERASE)
