"""Soft deletes ticket 01 (the owner's rule, 2026-12-24: nothing a person
gave us is ever erased). Deleting an expense line or a crop growth photo
marks it deleted and keeps it; replacing or removing a crop's or a Farm's
main photo keeps the old file and records it as a Past Photo. Every answer
the app gets is the one it got before."""

import os
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model

from businesses.test_orders_v3 import OrderFlowTestBase
from farmers import photos_v2, r2, sms_commands
from farmers.models import CropStagePhoto, Farm, ListingOperatingExpense, PastPhoto

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


def view_url(key):
    return f"https://r2.test/{key}"


class StorageTestBase(OrderFlowTestBase):
    """Photo links are made up from the key, and any erase of a stored file
    is recorded on ``self.erase`` (it must never be called)."""

    def setUp(self):
        super().setUp()
        for name, fake in (
            ("presigned_view_url", view_url),
            ("delete_object", Mock()),
        ):
            patcher = patch.object(r2, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.erase = r2.delete_object


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ExpenseSoftDeleteTests(OrderFlowTestBase):
    def setUp(self):
        super().setUp()
        self.url = f"/api/farmers/listings/{self.listing.pk}/expenses/"
        self.pricing = f"/api/farmers/listings/{self.listing.pk}/pricing/"

    def add(self, tag, amount):
        response = self.farmer_api.post(
            self.url, {"tag": tag, "amount": amount}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["expense_id"]

    def test_deleting_an_expense_answers_204_and_keeps_it_stored(self):
        expense_id = self.add("Fertilizer", "50.00")
        response = self.farmer_api.delete(f"{self.url}{expense_id}/")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        expense = ListingOperatingExpense.objects.get(pk=expense_id)
        self.assertIsNotNone(expense.deleted_at)
        self.assertEqual((expense.tag, expense.amount), ("Fertilizer", Decimal("50")))

    def test_a_deleted_expense_leaves_the_list_and_the_pricing_total(self):
        kept = self.add("Seed", "100.00")
        gone = self.add("Fertilizer", "50.00")
        self.farmer_api.delete(f"{self.url}{gone}/")
        listed = self.farmer_api.get(self.url)
        self.assertEqual([item["expense_id"] for item in listed.data], [kept])
        self.assertEqual(
            self.farmer_api.get(self.pricing).data["total_expenses"], "100.00"
        )

    def test_with_every_expense_deleted_there_are_no_expenses(self):
        gone = self.add("Fertilizer", "50.00")
        self.farmer_api.delete(f"{self.url}{gone}/")
        pricing = self.farmer_api.get(self.pricing).data
        self.assertIsNone(pricing["total_expenses"])
        self.assertEqual(pricing["unavailable_reason"], "no_expenses")

    def test_a_deleted_expense_answers_404_as_if_it_were_gone(self):
        gone = self.add("Fertilizer", "50.00")
        detail = f"{self.url}{gone}/"
        self.farmer_api.delete(detail)
        self.assertEqual(self.farmer_api.delete(detail).status_code, 404)
        changed = self.farmer_api.patch(detail, {"amount": "1"}, format="json")
        self.assertEqual(changed.status_code, 404)
        self.assertEqual(
            ListingOperatingExpense.objects.get(pk=gone).amount, Decimal("50")
        )

    def test_the_exp_text_total_leaves_deleted_expenses_out(self):
        self.add("Seed", "100.00")
        gone = self.add("Fertilizer", "50.00")
        self.farmer_api.delete(f"{self.url}{gone}/")
        reply = sms_commands.do_exp(
            SimpleNamespace(user=self.farmer),
            {"listing": self.listing.pk, "amount": "20", "note": "Diesel"},
        )
        self.assertEqual(reply.values["total"], sms_commands.money(Decimal("120")))


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class StagePhotoSoftDeleteTests(StorageTestBase):
    def setUp(self):
        super().setUp()
        self.kept = self.photo("kept")
        self.gone = self.photo("gone")
        self.detail = (
            f"/api/farmers/v2/crops/{self.crop.pk}/stage-photos/{self.gone.pk}/"
        )

    def photo(self, name, stage="growing"):
        return CropStagePhoto.objects.create(
            crop=self.crop,
            stage=stage,
            taken_on=date(2026, 12, 1),
            storage_key=f"farmers/{self.farmer.pk}/crops/{name}.webp",
            content_type="image/webp",
            file_size=10,
        )

    def test_deleting_answers_204_and_keeps_the_row_and_the_file(self):
        response = self.farmer_api.delete(self.detail)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.gone.refresh_from_db()
        self.assertIsNotNone(self.gone.deleted_at)
        self.assertTrue(self.gone.storage_key.endswith("gone.webp"))
        self.erase.assert_not_called()

    def test_a_deleted_photo_answers_404_like_one_never_there(self):
        self.farmer_api.delete(self.detail)
        again = self.farmer_api.delete(self.detail)
        self.assertEqual(again.status_code, 404)
        self.assertEqual(again.data, {"detail": "Photo not found for this crop."})

    def test_a_deleted_photo_leaves_the_farmers_list(self):
        self.farmer_api.delete(self.detail)
        listed = self.farmer_api.get(
            f"/api/farmers/v2/crops/{self.crop.pk}/stage-photos/"
        )
        self.assertEqual([item["photo_id"] for item in listed.data], [self.kept.pk])

    def test_buyers_no_longer_see_a_deleted_photo(self):
        self.farmer_api.delete(self.detail)
        for url in (
            "/api/businesses/listings/",
            "/api/businesses/v3/listings/",
            f"/api/businesses/farmers/{self.farmer.pk}/",
        ):
            with self.subTest(url=url):
                data = self.buyer_api.get(url).data
                items = data["listings"] if "listings" in data else data
                item = next(i for i in items if i["listing_id"] == self.listing.pk)
                self.assertEqual(
                    [photo["photo_url"] for photo in item["stage_photos"]],
                    [view_url(self.kept.storage_key)],
                )

    def test_a_deleted_photo_leaves_room_under_the_per_stage_limit(self):
        for number in range(photos_v2.MAX_STAGE_PHOTOS - 2):
            self.photo(f"more-{number}")
        self.assertEqual(self.crop.stage_photos.count(), photos_v2.MAX_STAGE_PHOTOS)
        self.farmer_api.delete(self.detail)
        claimed = (
            f"farmers/{self.farmer.pk}/crops/new.webp",
            {"content_type": "image/webp", "size": 10},
        )
        with patch.object(photos_v2, "claim_image", return_value=claimed):
            response = self.farmer_api.post(
                f"/api/farmers/v2/crops/{self.crop.pk}/stage-photos/",
                {"upload_token": "t", "stage": "growing", "taken_on": "2026-12-02"},
                format="json",
            )
        self.assertEqual(response.status_code, 201, response.data)

    def test_staff_pages_no_longer_show_a_deleted_photo(self):
        staff = get_user_model().objects.create_superuser(
            username="soft_delete_staff", password="LocalStaff!482"
        )
        self.client.force_login(staff)
        self.farmer_api.delete(self.detail)
        page = self.client.get(
            f"/dashboard/farmers/{self.farmer.pk}/", {"view": "farms"}
        ).content.decode()
        self.assertIn(f"/dashboard/farmer-photos/stage/{self.kept.pk}/", page)
        self.assertNotIn(f"/dashboard/farmer-photos/stage/{self.gone.pk}/", page)
        opened = self.client.get(f"/dashboard/farmer-photos/stage/{self.gone.pk}/")
        self.assertEqual(opened.status_code, 404)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class PastPhotoTests(StorageTestBase):
    NEW_KEY = "farmers/new.webp"

    def setUp(self):
        super().setUp()
        self.farm = Farm.objects.get(pk=self.crop.farm_id)
        self.crop.image_storage_key = "farmers/old-crop.webp"
        self.crop.save(update_fields=["image_storage_key"])
        self.farm.photo_storage_key = "farmers/old-farm.webp"
        self.farm.save(update_fields=["photo_storage_key"])
        claim = patch.object(photos_v2, "claim_image", return_value=(self.NEW_KEY, {}))
        claim.start()
        self.addCleanup(claim.stop)

    def routes(self):
        return (
            ("crop", f"/api/farmers/v2/crops/{self.crop.pk}/photo/", self.crop),
            ("farm", f"/api/farmers/v2/farms/{self.farm.pk}/photo/", self.farm),
        )

    def assert_kept(self, kind, thing, key, reason):
        past = PastPhoto.objects.get()
        self.assertEqual(past.owner_id, self.farmer.pk)
        self.assertEqual(past.storage_key, key)
        self.assertEqual(past.reason, reason)
        self.assertIsNotNone(past.ended_at)
        self.assertEqual(past.crop_id, thing.pk if kind == "crop" else None)
        self.assertEqual(past.farm_id, thing.pk if kind == "farm" else None)
        self.erase.assert_not_called()

    def test_replacing_a_main_photo_keeps_the_old_one(self):
        for kind, url, thing in self.routes():
            with self.subTest(kind=kind):
                old_key = f"farmers/old-{kind}.webp"
                response = self.farmer_api.put(
                    url, {"upload_token": "t"}, format="json"
                )
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(response.data, {"photo_url": view_url(self.NEW_KEY)})
                self.assert_kept(kind, thing, old_key, PastPhoto.Reason.REPLACED)
                PastPhoto.objects.all().delete()

    def test_removing_a_main_photo_keeps_it(self):
        for kind, url, thing in self.routes():
            with self.subTest(kind=kind):
                old_key = f"farmers/old-{kind}.webp"
                response = self.farmer_api.delete(url)
                self.assertEqual(response.status_code, 204)
                self.assertEqual(response.content, b"")
                thing.refresh_from_db()
                current = (
                    thing.image_storage_key
                    if kind == "crop"
                    else thing.photo_storage_key
                )
                self.assertIsNone(current)
                self.assert_kept(kind, thing, old_key, PastPhoto.Reason.REMOVED)
                PastPhoto.objects.all().delete()

    def test_with_no_photo_before_nothing_is_recorded(self):
        for kind, url, _thing in self.routes():
            with self.subTest(kind=kind):
                self.assertEqual(self.farmer_api.delete(url).status_code, 204)
                PastPhoto.objects.all().delete()
                self.assertEqual(self.farmer_api.delete(url).status_code, 204)
                self.assertFalse(PastPhoto.objects.exists())
                put = self.farmer_api.put(url, {"upload_token": "t"}, format="json")
                self.assertEqual(put.status_code, 200)
                self.assertFalse(PastPhoto.objects.exists())
