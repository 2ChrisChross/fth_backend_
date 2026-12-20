"""The printable code letter (capstone ticket 45, ADR 0001).

When Staff issue a Verification Code, the dashboard offers it as a one-page
PDF letter to print on Letter ("short bond", 8.5 x 11 in) paper, fold in three
and mail in a #10 window envelope, so the window shows the recipient's name
and address. The letter is built here from plain values only: no database,
no settings, no storage. The PDF is made on demand and never kept.
"""

from dataclasses import dataclass
from io import BytesIO
from zoneinfo import ZoneInfo

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import letter as LETTER
from reportlab.lib.units import inch
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .verification_codes import normalize_code

MANILA = ZoneInfo("Asia/Manila")
PAGE_WIDTH, PAGE_HEIGHT = LETTER
MARGIN = 0.8 * inch
BODY = 12  # points; clear-print guidance asks for 12 pt or more
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN

# Where the name and address go so that a standard #10 window envelope
# (4 1/8 x 9 1/2 in; window 4 1/2 x 1 1/8 in, 7/8 in from the left and 1/2 in
# from the bottom) shows them when the letter is folded in three with its top
# third facing out. In points from the page's top-left corner, kept inside
# the window with room for the folded letter to shift in the envelope.
ADDRESS_WINDOW = {
    "left": 0.8 * inch,
    "top": 2.1 * inch,
    "width": 3.5 * inch,
    "height": 0.9 * inch,
}
# The two tri-fold lines, from the top of the page.
FOLD_LINES = (PAGE_HEIGHT / 3, PAGE_HEIGHT * 2 / 3)

GREEN = HexColor("#287c39")
GREEN_DARK = HexColor("#1f5c2c")
GREEN_SOFT = HexColor("#eef7ea")
GREEN_LINE = HexColor("#cfe6c6")
INK = HexColor("#1d2620")
MUTED = HexColor("#454f48")
RULE = HexColor("#d5ddd6")

# Codes come from shared/verification_codes.py CODE_ALPHABET, which leaves
# these out so they cannot be misread.
ALPHABET_NOTE = "The code never uses the letters O or I, or the numbers 0 or 1."

ROLE_LABELS = {
    "farmer": "Farmer",
    "buyer": "Buyer",
    "mover_manager": "Mover Manager",
}
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


@dataclass(frozen=True)
class CodeLetter:
    """What one letter says. ``role`` is ``farmer``, ``buyer`` or
    ``mover_manager``; ``purpose`` is ``verification`` or ``recovery`` (a
    Farmer's only); ``sms_only`` marks a Farmer who verifies by text. The
    times are aware datetimes; the letter prints them as Manila dates."""

    role: str
    purpose: str
    sms_only: bool
    name: str
    address_lines: tuple
    code: str
    request_id: int
    issued_at: object
    expires_at: object
    contact_phone: str = ""
    contact_email: str = ""
    contact_address: str = ""

    @property
    def is_recovery(self):
        return self.purpose == "recovery"

    @property
    def role_label(self):
        return ROLE_LABELS[self.role]


def format_code(code):
    """The code as printed: upper case, in two groups of four."""
    code = normalize_code(code)
    if len(code) == 8:
        return f"{code[:4]}-{code[4:]}"
    return code


def manila_date(value):
    day = value.astimezone(MANILA)
    return f"{MONTHS[day.month - 1]} {day.day}, {day.year}"


def title(letter):
    if letter.is_recovery:
        return "Your account recovery code"
    return "Your Farm to Home Verification Code"


def introduction(letter):
    if letter.is_recovery:
        return (
            "You asked us to help you back into your Farm to Home Farmer "
            "Account. Our team has checked your request. With the code below "
            "you can sign in once and set a new password."
        )
    return (
        f"Our team has checked your documents. Enter the code below to verify "
        f"your {letter.role_label} Account. The code proves that this letter "
        f"reached your address."
    )


def instructions(letter):
    """The steps for using the code, in the words the portals and texts use.
    A step that is the text to send is returned as ``VERIFY <code>``."""
    code = format_code(letter.code)
    if letter.is_recovery:
        return (
            "Open the Farm to Home app and choose to recover your Account "
            "(for a forgotten password).",
            "Enter the mobile number you registered with and the code above.",
            "Set a new password straight away. The code works only once.",
        )
    if letter.sms_only:
        return (
            "From the mobile number you registered with, text this to the "
            "number Farm to Home texts you from:",
            f"VERIFY {code}",
            "You get a text back saying whether it worked. Then you can use "
            "Farm to Home by text.",
        )
    return (
        "Open Farm to Home (the app or the website) and go to Sign in.",
        "Choose \u201cTrouble signing in?\u201d, then \u201cI have a "
        "Verification Code\u201d.",
        "Enter the mobile number you registered with and the code above. "
        "Capitals, spaces and the dash do not matter.",
    )


def safety_lines(letter):
    applied = (
        "If you did not ask to recover your Account, contact us straight away."
        if letter.is_recovery
        else "If you did not apply to Farm to Home, contact us."
    )
    return (
        "Never share this code. It proves this letter reached this address.",
        "Farm to Home never asks for it by phone, text or message.",
        applied,
        f"After {manila_date(letter.expires_at)}, it no longer works: ask for "
        f"a new code.",
    )


def contact_lines(letter):
    """Only the contact details that are set; nothing is made up."""
    lines = []
    if letter.contact_phone:
        lines.append(f"Phone {letter.contact_phone}")
    if letter.contact_email:
        lines.append(f"Email {letter.contact_email}")
    if letter.contact_address:
        lines.append(letter.contact_address)
    return lines


def build_code_letter(letter):
    """Return the letter as PDF bytes (one Letter page)."""
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=LETTER, pageCompression=1)
    canvas.setTitle("Farm to Home code letter")
    canvas.setAuthor("Farm to Home")
    canvas.setCreator("Farm to Home Staff dashboard")
    _Page(canvas, letter).draw()
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()


class _Page:
    """Draws the letter. Positions are measured from the top of the page.
    Body text is 12 pt or more, black on white (clear-print guidance)."""

    def __init__(self, canvas, letter):
        self.c = canvas
        self.letter = letter

    def y(self, top):
        return PAGE_HEIGHT - top

    def text(self, x, baseline, value, font="Helvetica", size=BODY, color=INK):
        self.c.setFont(font, size)
        self.c.setFillColor(color)
        self.c.drawString(x, self.y(baseline), value)

    def label(self, x, baseline, value, color=MUTED, centred=False, right=False):
        self.c.setFont("Helvetica-Bold", 8.5)
        self.c.setFillColor(color)
        draw = (
            self.c.drawCentredString
            if centred
            else self.c.drawRightString
            if right
            else self.c.drawString
        )
        draw(x, self.y(baseline), value, charSpace=1)

    def paragraph(self, x, top, value, width, size=BODY, color=INK):
        """Draw wrapped text from ``top``; return the top of the next line."""
        lead = size * 1.35
        for line in simpleSplit(value, "Helvetica", size, width):
            self.text(x, top + size, line, "Helvetica", size, color)
            top += lead
        return top

    def draw(self):
        self.fold_marks()
        self.letterhead()
        self.recipient()
        self.reference()
        top = self.opening(FOLD_LINES[0] + 0.25 * inch)
        top = self.code_box(top + 0.14 * inch)
        self.guidance(top + 0.28 * inch)
        self.footer()

    def fold_marks(self):
        self.c.setStrokeColor(MUTED)
        self.c.setLineWidth(0.5)
        for top in FOLD_LINES:
            y = self.y(top)
            self.c.line(0.15 * inch, y, 0.4 * inch, y)
            self.c.line(PAGE_WIDTH - 0.4 * inch, y, PAGE_WIDTH - 0.15 * inch, y)

    def leaf(self, x, top, size):
        """The Farm to Home mark: a leaf of two curves, with its veins."""
        c = self.c
        c.saveState()
        c.translate(x + size / 2, self.y(top + size / 2))
        c.rotate(-40)
        half = size * 0.6
        path = c.beginPath()
        path.moveTo(0, -half)
        path.curveTo(half * 0.8, -half * 0.5, half * 0.8, half * 0.5, 0, half)
        path.curveTo(-half * 0.8, half * 0.5, -half * 0.8, -half * 0.5, 0, -half)
        path.close()
        c.setFillColor(GREEN)
        c.drawPath(path, stroke=0, fill=1)
        c.setStrokeColor(white)
        c.setLineCap(1)
        c.setLineWidth(size * 0.055)
        c.line(0, -half * 0.85, 0, half * 0.7)
        c.setLineWidth(size * 0.04)
        for step in (-0.35, 0.05):
            c.line(0, half * step, half * 0.32, half * (step + 0.3))
            c.line(0, half * step, -half * 0.32, half * (step + 0.3))
        c.restoreState()

    def letterhead(self):
        top = 0.5 * inch
        self.leaf(MARGIN - 0.04 * inch, top - 0.05 * inch, 0.46 * inch)
        self.text(
            MARGIN + 0.5 * inch,
            top + 0.3 * inch,
            "Farm to Home",
            "Helvetica-Bold",
            22,
            GREEN,
        )
        kind = "ACCOUNT RECOVERY" if self.letter.is_recovery else "VERIFICATION"
        self.label(PAGE_WIDTH - MARGIN, top + 0.28 * inch, kind, right=True)
        rule = top + 0.55 * inch
        self.c.setStrokeColor(GREEN)
        self.c.setLineWidth(1.5)
        self.c.line(MARGIN, self.y(rule), PAGE_WIDTH - MARGIN, self.y(rule))

    def recipient(self):
        box = ADDRESS_WINDOW
        lines = [("Helvetica-Bold", self.letter.name)]
        lines += [("Helvetica", line) for line in self.letter.address_lines if line]
        top = box["top"]
        for font, value in lines:
            size = BODY
            while size > 9 and stringWidth(value, font, size) > box["width"]:
                size -= 0.5
            for part in simpleSplit(value, font, size, box["width"]) or [""]:
                self.text(box["left"], top + size, part, font, size)
                top += size * 1.22

    def reference(self):
        x = PAGE_WIDTH - MARGIN - 2.15 * inch
        top = ADDRESS_WINDOW["top"] - 0.05 * inch
        for name, value in (
            ("DATE ISSUED", manila_date(self.letter.issued_at)),
            ("REFERENCE", f"Code Request #{self.letter.request_id}"),
            ("ACCOUNT", self.letter.role_label),
        ):
            self.label(x, top + 8.5, name)
            self.text(x, top + 23, value)
            top += 0.38 * inch

    def opening(self, top):
        self.text(MARGIN, top + 18, title(self.letter), "Helvetica-Bold", 18)
        top += 0.42 * inch
        self.text(MARGIN, top + BODY, f"Dear {self.letter.name},")
        top += 0.3 * inch
        return self.paragraph(MARGIN, top, introduction(self.letter), CONTENT_WIDTH)

    def code_box(self, top):
        c = self.c
        height = 1.15 * inch
        c.setFillColor(GREEN_SOFT)
        c.setStrokeColor(GREEN_LINE)
        c.setLineWidth(1)
        c.roundRect(
            MARGIN, self.y(top + height), CONTENT_WIDTH, height, 8, stroke=1, fill=1
        )
        split = MARGIN + CONTENT_WIDTH * 0.62
        c.line(
            split, self.y(top + 0.2 * inch), split, self.y(top + height - 0.2 * inch)
        )
        centre = (MARGIN + split) / 2
        right = (split + MARGIN + CONTENT_WIDTH) / 2
        name = "YOUR RECOVERY CODE" if self.letter.is_recovery else "YOUR CODE"
        self.label(centre, top + 0.3 * inch, name, GREEN_DARK, centred=True)
        c.setFont("Courier-Bold", 38)
        c.setFillColor(INK)
        c.drawCentredString(
            centre,
            self.y(top + 0.86 * inch),
            format_code(self.letter.code),
            charSpace=2,
        )
        self.label(right, top + 0.3 * inch, "VALID UNTIL", GREEN_DARK, centred=True)
        c.setFont("Helvetica-Bold", 14)
        c.setFillColor(INK)
        c.drawCentredString(
            right, self.y(top + 0.64 * inch), manila_date(self.letter.expires_at)
        )
        c.setFont("Helvetica", 11)
        c.drawCentredString(right, self.y(top + 0.87 * inch), "Philippine time")
        top += height + 0.27 * inch
        self.text(MARGIN, top, ALPHABET_NOTE)
        return top

    def guidance(self, top):
        indent = 0.3 * inch
        self.text(MARGIN, top + 14, "How to use your code", "Helvetica-Bold", 14)
        top += 0.32 * inch
        number = 0
        for step in instructions(self.letter):
            if step.startswith("VERIFY "):
                self.text(MARGIN + indent, top + 16, step, "Courier-Bold", 18)
                top += 0.36 * inch
                continue
            number += 1
            self.text(MARGIN, top + BODY, f"{number}.", "Helvetica-Bold", BODY, GREEN)
            top = 3 + self.paragraph(MARGIN + indent, top, step, CONTENT_WIDTH - indent)
        top += 0.14 * inch
        self.text(MARGIN, top + 14, "Keep it safe", "Helvetica-Bold", 14)
        top += 0.32 * inch
        for line in safety_lines(self.letter):
            self.c.setFillColor(GREEN)
            self.c.circle(MARGIN + 4, self.y(top + 8), 2.2, stroke=0, fill=1)
            top = 3 + self.paragraph(MARGIN + indent, top, line, CONTENT_WIDTH - indent)

    def footer(self):
        top = PAGE_HEIGHT - 0.95 * inch
        self.c.setStrokeColor(RULE)
        self.c.setLineWidth(0.6)
        self.c.line(MARGIN, self.y(top), PAGE_WIDTH - MARGIN, self.y(top))
        contacts = contact_lines(self.letter)
        lead = "Questions? Contact Farm to Home" if contacts else "Farm to Home"
        size = 11
        for part in simpleSplit(
            "  \u00b7  ".join([lead, *contacts]), "Helvetica", size, CONTENT_WIDTH
        ):
            top += size * 1.4
            self.text(MARGIN, top, part, "Helvetica", size, MUTED)
        top += size * 1.35
        self.text(
            MARGIN,
            top,
            f"Code Request #{self.letter.request_id}  \u00b7  Keep this letter "
            f"until your Account is ready.",
            "Helvetica",
            10,
            MUTED,
        )
