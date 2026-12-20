from datetime import UTC, date, datetime, timedelta
from unittest import mock

from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from farmers import photos_v2, r2

ADDRESS = {
    "street": "Rizal St",
    "barangay": "Poblacion",
    "municipality_city": "Baler",
    "province": "Aurora",
    "postal_code": "3200",
    "gps_coordinates": "15.7, 121.5",
}


class ImageSlotTests(SimpleTestCase):
    def slot(self, content_type="image/webp", size=100, user_id=7):
        client = mock.Mock()
        client.generate_presigned_url.return_value = "https://r2.example/put"
        with (
            mock.patch.object(r2, "get_client", return_value=client),
            mock.patch.object(r2, "bucket_name", return_value="b"),
        ):
            return r2.create_image_slot("stage_photo", user_id, content_type, size)

    def test_token_names_purpose_and_owner(self):
        payload = r2.read_upload_token(self.slot()["upload_token"])
        self.assertEqual(payload["doc_type"], "stage_photo")
        self.assertEqual(payload["user_id"], 7)
        self.assertTrue(payload["key"].endswith(".webp"))

    def test_images_only_and_five_megabyte_limit(self):
        with self.assertRaises(r2.UploadError):
            self.slot(content_type="application/pdf")
        with self.assertRaises(r2.UploadError):
            self.slot(size=r2.MAX_IMAGE_BYTES + 1)

    def test_webp_signature_is_checked(self):
        self.assertTrue(r2._matches_type("image/webp", b"RIFF\0\0\0\0WEBPVP8 "))
        self.assertFalse(r2._matches_type("image/webp", b"RIFF\0\0\0\0WAVEfmt "))


class ClaimImageTests(SimpleTestCase):
    def claim(self, payload):
        user = mock.Mock(pk=7)
        with (
            mock.patch.object(r2, "read_upload_token", return_value=payload),
            mock.patch.object(r2, "verify_upload"),
            mock.patch.object(r2, "copy_object") as copy,
            mock.patch.object(photos_v2, "_discard") as discard,
        ):
            result = photos_v2.claim_image(user, "t", "farm_photo", "farms/1")
        return result, copy, discard

    def payload(self, **changes):
        base = {
            "key": "pending/a.png",
            "doc_type": "farm_photo",
            "content_type": "image/png",
            "size": 10,
            "user_id": 7,
        }
        return {**base, **changes}

    def test_moves_a_verified_upload_to_a_permanent_key(self):
        (key, _), copy, discard = self.claim(self.payload())
        self.assertTrue(key.startswith("farmers/7/farms/1/"))
        copy.assert_called_once_with("pending/a.png", key)
        discard.assert_called_once_with("pending/a.png")

    def test_rejects_another_farmers_or_purpose_token(self):
        for changes in ({"user_id": 8}, {"doc_type": "crop_photo"}, {"user_id": None}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValidationError):
                    self.claim(self.payload(**changes))


class StagePhotoInputTests(SimpleTestCase):
    def test_rejects_future_date_and_unknown_stage(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        serializer = photos_v2.StagePhotoInput(
            data={"upload_token": "t", "stage": "mining", "taken_on": tomorrow}
        )
        self.assertFalse(serializer.is_valid())
        self.assertEqual(set(serializer.errors), {"stage", "taken_on"})

    def test_today_in_manila_is_not_the_future_before_8_am(self):
        # 04:00 on 18 December in Manila is still 17 December in UTC.
        early = datetime(2026, 12, 17, 20, 0, tzinfo=UTC)

        def valid(taken_on):
            serializer = photos_v2.StagePhotoInput(
                data={"upload_token": "t", "stage": "growing", "taken_on": taken_on}
            )
            return serializer.is_valid()

        with mock.patch("django.utils.timezone.now", return_value=early):
            self.assertTrue(valid(date(2026, 12, 18)))
            self.assertFalse(valid(date(2026, 12, 19)))


class FarmCreateInputTests(SimpleTestCase):
    def validate(self, **changes):
        data = {**ADDRESS, "farm_size": "2", "farm_size_unit": "hectare", **changes}
        with mock.patch.object(photos_v2, "check_address", return_value=None):
            serializer = photos_v2.FarmCreateV2Input(data=data)
            serializer.is_valid()
        return serializer

    def test_house_number_is_optional_and_joined_to_the_street(self):
        self.assertEqual(
            self.validate().validated_data["address"]["street_address"], "Rizal St"
        )
        joined = self.validate(house_number="12").validated_data["address"]
        self.assertEqual(joined["street_address"], "12 Rizal St")

    def test_the_street_may_be_left_out(self):
        # Capstone ticket 46: missing, blank or only spaces.
        missing = {k: v for k, v in ADDRESS.items() if k != "street"}
        for data, house, expected in (
            (missing, None, ""),
            ({**ADDRESS, "street": ""}, "", ""),
            ({**ADDRESS, "street": "   "}, " ", ""),
            ({**ADDRESS, "street": ""}, "12", "12"),
        ):
            with self.subTest(street=data.get("street"), house=house):
                fields = {**data, "farm_size": "2"}
                if house is not None:
                    fields["house_number"] = house
                with mock.patch.object(photos_v2, "check_address", return_value=None):
                    serializer = photos_v2.FarmCreateV2Input(data=fields)
                    self.assertTrue(serializer.is_valid(), serializer.errors)
                address = serializer.validated_data["address"]
                self.assertEqual(address["street_address"], expected)

    def test_size_is_converted_and_limited(self):
        converted = self.validate(farm_size="10000", farm_size_unit="square_meter")
        self.assertEqual(str(converted.validated_data["hectares"]), "1.00")
        for size in ("0.05", "1001"):
            with self.subTest(size=size):
                self.assertIn("farm_size", self.validate(farm_size=size).errors)

    def test_address_problems_are_reported(self):
        with mock.patch.object(photos_v2, "check_address", return_value="bad pin"):
            serializer = photos_v2.FarmCreateV2Input(data={**ADDRESS, "farm_size": "2"})
            self.assertFalse(serializer.is_valid())
        self.assertIn("address", serializer.errors)
