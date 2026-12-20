"""The Crop names page (capstone ticket 17): Staff keep the other names
Farmers may text for each crop type, such as "kamatis" for Tomato."""

import json
import os
from unittest import skipUnless

from django.test import TestCase

from dashboard.test_needs_attention import staff_user
from farmers.models import CropAlias, CropType
from farmers.test_crop_types import without_seeded_crop_types
from shared.models import AuditLog

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
URL = "/dashboard/crop-names/"
PERMISSION = "farmers.manage_crop_aliases"


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class CropNamesPageTests(TestCase):
    databases = {"default"} if RUN_DATABASE_TESTS else set()

    @classmethod
    def setUpTestData(cls):
        # The page lists every alias; leave out the seeded ones (ticket 44).
        without_seeded_crop_types()
        cls.tomato = CropType.objects.create(crop_name="Alias tomato")
        cls.onion = CropType.objects.create(crop_name="Alias onion")

    def setUp(self):
        self.staff = staff_user("crop_names_staff", PERMISSION)
        self.client.force_login(self.staff)

    def test_only_staff_with_the_permission_open_it(self):
        self.client.force_login(staff_user("no_crop_names"))
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 302)

    def test_staff_add_a_name_and_it_is_audited(self):
        response = self.client.post(
            URL, {"crop_type": self.tomato.pk, "alias": "  Kamatis "}
        )
        self.assertEqual(response.status_code, 302)
        alias = CropAlias.objects.get()
        self.assertEqual((alias.alias, alias.crop_type), ("kamatis", self.tomato))
        page = self.client.get(URL)
        self.assertContains(page, "kamatis")
        self.assertContains(page, 'data-menu-key="crop_names" aria-current="page"')
        entry = AuditLog.objects.get(action_type="CROP_ALIAS_ADDED")
        self.assertEqual(entry.staff_user, self.staff)
        self.assertEqual(json.loads(entry.new_values)["alias"], "kamatis")

    def test_a_name_already_used_is_refused(self):
        CropAlias.objects.create(alias="sibuyas", crop_type=self.onion)
        for name in ("Sibuyas", "alias onion", ""):
            with self.subTest(name=name):
                response = self.client.post(
                    URL, {"crop_type": self.tomato.pk, "alias": name}, follow=True
                )
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'role="alert"')
        self.assertEqual(CropAlias.objects.count(), 1)

    def test_staff_remove_a_name(self):
        alias = CropAlias.objects.create(alias="kamatis", crop_type=self.tomato)
        self.client.post(URL, {"delete": alias.pk})
        self.assertFalse(CropAlias.objects.exists())
        self.assertTrue(AuditLog.objects.filter(action_type="CROP_ALIAS_REMOVED"))
