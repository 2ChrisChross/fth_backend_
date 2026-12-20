"""The encrypted copy of an issued Verification Code (capstone ticket 45):
Staff who issue codes can see a code again while it works, so a copy is kept
encrypted with CODE_ENCRYPTION_KEY. Without the key nothing is kept."""

from cryptography.fernet import Fernet
from django.test import SimpleTestCase, override_settings

from shared import code_vault

KEY = Fernet.generate_key().decode()
OTHER_KEY = Fernet.generate_key().decode()


@override_settings(CODE_ENCRYPTION_KEY=KEY)
class CodeVaultTests(SimpleTestCase):
    def test_a_code_is_kept_encrypted_and_read_back_for_its_account(self):
        copy = code_vault.encrypt_code("ABCD2345", user_id=7)
        self.assertTrue(copy)
        self.assertNotIn("ABCD2345", copy)
        self.assertNotIn("ABCD-2345", copy)
        self.assertEqual(code_vault.decrypt_code(copy, user_id=7), "ABCD2345")

    def test_a_copy_does_not_open_for_another_account(self):
        copy = code_vault.encrypt_code("ABCD2345", user_id=7)
        self.assertIsNone(code_vault.decrypt_code(copy, user_id=8))

    def test_a_copy_made_with_another_key_or_tampered_does_not_open(self):
        with override_settings(CODE_ENCRYPTION_KEY=OTHER_KEY):
            copy = code_vault.encrypt_code("ABCD2345", user_id=7)
        self.assertIsNone(code_vault.decrypt_code(copy, user_id=7))
        self.assertIsNone(code_vault.decrypt_code("not a token", user_id=7))
        self.assertIsNone(code_vault.decrypt_code(None, user_id=7))

    def test_without_a_key_nothing_is_kept(self):
        for key in ("", "not-a-fernet-key"):
            with self.subTest(key=key), override_settings(CODE_ENCRYPTION_KEY=key):
                self.assertFalse(code_vault.enabled())
                self.assertIsNone(code_vault.encrypt_code("ABCD2345", user_id=7))
        self.assertTrue(code_vault.enabled())
