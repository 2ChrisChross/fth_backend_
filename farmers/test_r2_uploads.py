from unittest import mock

from django.test import SimpleTestCase

from farmers import r2


class UploadSlotTests(SimpleTestCase):
    def slot(self, content_type="image/png", size=100):
        client = mock.Mock()
        client.generate_presigned_url.return_value = "https://r2.example/put"
        with (
            mock.patch.object(r2, "get_client", return_value=client),
            mock.patch.object(r2, "bucket_name", return_value="b"),
        ):
            return r2.create_upload_slot("Valid_ID", content_type, size)

    def test_token_round_trip(self):
        slot = self.slot()
        payload = r2.read_upload_token(slot["upload_token"])
        self.assertTrue(payload["key"].startswith("pending/"))
        self.assertEqual(payload["size"], 100)
        self.assertEqual(slot["upload_headers"], {"Content-Type": "image/png"})

    def test_rejects_bad_type_and_size(self):
        with self.assertRaises(r2.UploadError):
            self.slot(content_type="text/html")
        with self.assertRaises(r2.UploadError):
            self.slot(size=r2.MAX_UPLOAD_BYTES + 1)

    def test_rejects_tampered_token(self):
        with self.assertRaises(r2.UploadError):
            r2.read_upload_token(self.slot()["upload_token"] + "x")

    def test_verify_rejects_wrong_magic_bytes(self):
        client = mock.Mock()
        client.head_object.return_value = {
            "ContentLength": 5,
            "ContentType": "image/png",
        }
        client.get_object.return_value = {"Body": mock.Mock(read=lambda: b"not png")}
        payload = {"key": "pending/x.png", "content_type": "image/png", "size": 5}
        with (
            mock.patch.object(r2, "get_client", return_value=client),
            mock.patch.object(r2, "bucket_name", return_value="b"),
        ):
            with self.assertRaises(r2.UploadError):
                r2.verify_upload(payload)
