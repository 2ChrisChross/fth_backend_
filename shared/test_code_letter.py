"""The printable code letter (capstone ticket 45): one Letter page that Staff
print, tri-fold and mail in a #10 window envelope. Built from plain values,
with no database, so these tests need none."""

import base64
import re
import zlib
from datetime import UTC, datetime

from django.test import SimpleTestCase

from shared.code_letter import CodeLetter, build_code_letter

ISSUED = datetime(2026, 12, 20, 2, 0, tzinfo=UTC)
# 16:30 UTC is 00:30 the next day in Manila: the letter says January 4.
EXPIRES = datetime(2027, 1, 3, 16, 30, tzinfo=UTC)


def letter(**overrides):
    values = {
        "role": "buyer",
        "purpose": "verification",
        "sms_only": False,
        "name": "Maria Clara Santos",
        "address_lines": (
            "12 Mabini Street",
            "Barangay San Jose, Baler",
            "Aurora 3200",
        ),
        "code": "ABCD2345",
        "request_id": 42,
        "issued_at": ISSUED,
        "expires_at": EXPIRES,
    }
    values.update(overrides)
    return CodeLetter(**values)


def _unescape(raw):
    out = bytearray()
    index = 0
    while index < len(raw):
        char = raw[index]
        if char != 0x5C:
            out.append(char)
            index += 1
            continue
        index += 1
        escaped = raw[index : index + 1]
        if escaped.isdigit():
            digits = re.match(rb"[0-7]{1,3}", raw[index:]).group()
            out.append(int(digits, 8))
            index += len(digits)
        else:
            out += {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(escaped, escaped)
            index += 1
    return out.decode("cp1252")


def pdf_text(pdf):
    """The words on every page, in drawing order, read from the content streams
    without ReportLab (zlib, and ASCII85 when a stream uses it)."""
    words = []
    for match in re.finditer(rb"<<(.*?)>>\s*stream\r?\n(.*?)endstream", pdf, re.S):
        header, data = match.groups()
        if b"/Subtype /Image" in header or b"/FontFile" in header:
            continue
        if b"ASCII85Decode" in header:
            data = base64.a85decode(b"<~" + data.strip(), adobe=True)
        if b"FlateDecode" in header:
            data = zlib.decompress(data)
        for string in re.finditer(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", data, re.S):
            words.append(_unescape(string.group(1)))
    return re.sub(r"\s+", " ", " ".join(words)).strip()


class CodeLetterPdfTests(SimpleTestCase):
    def test_one_letter_page_with_the_code_name_address_and_expiry(self):
        pdf = build_code_letter(letter())
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertEqual(len(re.findall(rb"/Type /Page\b", pdf)), 1)
        # Letter, "short bond": 8.5 x 11 in.
        self.assertRegex(pdf, rb"/MediaBox \[\s*0 0 612 792\s*\]")
        text = pdf_text(pdf)
        for expected in (
            "Farm to Home",
            "Maria Clara Santos",
            "12 Mabini Street",
            "Barangay San Jose, Baler",
            "Aurora 3200",
            "ABCD-2345",
            "Your Farm to Home Verification Code",
            "January 4, 2027",
            "December 20, 2026",
            "Code Request #42",
            "Buyer",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_app_users_are_told_where_to_enter_the_code(self):
        for role, label in (
            ("farmer", "Farmer"),
            ("buyer", "Buyer"),
            ("mover_manager", "Mover Manager"),
        ):
            with self.subTest(role=role):
                text = pdf_text(build_code_letter(letter(role=role)))
                self.assertIn(f"verify your {label} Account", text)
                self.assertIn("Trouble signing in?", text)
                self.assertIn("I have a Verification Code", text)
                self.assertIn("mobile number you registered with", text)
                self.assertNotIn("VERIFY ABCD-2345", text)

    def test_an_sms_only_farmer_is_told_to_text_verify_and_the_code(self):
        text = pdf_text(build_code_letter(letter(role="farmer", sms_only=True)))
        self.assertIn("VERIFY ABCD-2345", text)
        self.assertNotIn("Trouble signing in?", text)

    def test_a_farmer_recovery_letter_explains_recovery(self):
        for sms_only in (False, True):
            with self.subTest(sms_only=sms_only):
                text = pdf_text(
                    build_code_letter(
                        letter(role="farmer", purpose="recovery", sms_only=sms_only)
                    )
                )
                self.assertIn("Your account recovery code", text)
                self.assertNotIn("Your Farm to Home Verification Code", text)
                self.assertIn("recover your Account", text)
                self.assertIn("set a new password", text.lower())
                self.assertNotIn("VERIFY ABCD-2345", text)

    def test_safety_lines(self):
        text = pdf_text(build_code_letter(letter()))
        self.assertIn("Never share this code", text)
        self.assertIn("never asks for it by phone, text or message", text)
        self.assertIn("If you did not apply to Farm to Home, contact us.", text)
        self.assertIn("After January 4, 2027, it no longer works", text)

    def test_the_code_is_printed_for_easy_reading(self):
        text = pdf_text(build_code_letter(letter(code="abcd 2345")))
        self.assertIn("ABCD-2345", text)
        self.assertIn(
            "The code never uses the letters O or I, or the numbers 0 or 1.", text
        )

    def test_contact_lines_appear_only_when_set(self):
        text = pdf_text(build_code_letter(letter()))
        self.assertNotIn("Phone", text)
        self.assertNotIn("Email", text)
        self.assertNotIn("Questions?", text)
        text = pdf_text(
            build_code_letter(
                letter(
                    contact_phone="0917 555 0142",
                    contact_email="help@example.org",
                    contact_address="2/F Agri Hub, Cabanatuan City",
                )
            )
        )
        self.assertIn("Phone 0917 555 0142", text)
        self.assertIn("Email help@example.org", text)
        self.assertIn("2/F Agri Hub, Cabanatuan City", text)
        text = pdf_text(build_code_letter(letter(contact_email="help@example.org")))
        self.assertIn("Email help@example.org", text)
        self.assertNotIn("Phone", text)

    def test_names_and_addresses_with_spanish_letters_print(self):
        text = pdf_text(
            build_code_letter(
                letter(name="Rosario Mañalac", address_lines=("Dasmariñas St.",))
            )
        )
        self.assertIn("Rosario Mañalac", text)
        self.assertIn("Dasmariñas St.", text)
