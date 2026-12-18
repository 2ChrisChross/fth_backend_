"""The Staff Orders and Money pages on the Staff look (UI refresh ticket 14):
Orders, All Orders, one Order, Payouts, Payout numbers and the Rate Card.

They check what Staff see: which forms and links a page offers, what a
confirmation says, and that the help stays short."""

import os
import re
from decimal import Decimal
from html.parser import HTMLParser
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from businesses.models import BulkBuyer, OrderTerms, RateCardBand
from businesses.test_cancellation import PAGE, MoneyTestBase
from payments.models import Payment, Payout
from shared.models import AccountCodeRequest, PayoutNumberChange, PhoneNumber, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"


def detail(order_id):
    return f"/dashboard/marketplace-orders/{order_id}/"


class Forms(HTMLParser):
    """The POST forms of a page: each one's fields (name -> value, as the
    browser would send them without changes) and its submit buttons."""

    def __init__(self, page):
        super().__init__()
        self.forms = []
        self.feed(page.content.decode())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form" and attrs.get("method") == "post":
            self.forms.append({"fields": {}, "buttons": []})
        elif not self.forms or self.forms[-1].get("done"):
            return
        elif tag == "input" and attrs.get("name") and attrs.get("type") != "checkbox":
            self.forms[-1]["fields"][attrs["name"]] = attrs.get("value", "")
        elif tag == "button":
            self.forms[-1]["buttons"].append(attrs)

    def handle_endtag(self, tag):
        if tag == "form" and self.forms:
            self.forms[-1]["done"] = True

    def with_button(self, text_in_confirm):
        """The form whose submit button's confirmation title contains text."""
        for form in self.forms:
            for button in form["buttons"]:
                if text_in_confirm in (button.get("data-confirm") or ""):
                    return form["fields"], button
        raise AssertionError(f"No form whose button asks {text_in_confirm!r}")


def named(user, first, last, phone):
    User.objects.filter(pk=user.pk).update(first_name=first, last_name=last)
    PhoneNumber.objects.create(user=user, mobile_number=phone)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class StaffPageTestBase(MoneyTestBase):
    """A Buyer and a Farmer with names and phone numbers, each linked to their
    own Account page."""

    def setUp(self):
        super().setUp()
        named(self.buyer, "Ana", "Reyes", "+639170000001")
        named(self.farmer, "Ben", "Cruz", "+639170000002")
        self.buyer_request = AccountCodeRequest.objects.create(
            user=self.buyer, kind="businesses", status="completed"
        )
        business = BulkBuyer.objects.get(user=self.buyer)
        self.buyer_page = f"/dashboard/businesses/{business.pk}/"
        self.mover_page = f"/dashboard/movers/{self.haul.pk}/"
        self.farmer_page = f"/dashboard/farmers/{self.farmer.pk}/"

    def reported_problem(self):
        order_id = self.chosen_order()
        self.plan([order_id])
        self.mover_step(order_id, "picked-up")
        self.arrive(order_id)
        self.buyer_api.post(
            f"/api/businesses/v3/orders/{order_id}/report-problem/",
            {"kind": "short", "note": "3 kg missing"},
            format="json",
        )
        return order_id


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class OrdersPageTests(StaffPageTestBase):
    def test_people_show_by_name_linked_to_their_account(self):
        order_id = self.reported_problem()
        for url in (PAGE, f"{PAGE}all/", detail(order_id)):
            with self.subTest(page=url):
                page = self.page.get(url)
                self.assertContains(page, f'<a href="{self.buyer_page}">Ana Reyes</a>')
                self.assertContains(page, f'<a href="{self.farmer_page}">Ben Cruz</a>')
                self.assertNotContains(page, ">v3_buyer<")
                self.assertNotContains(page, "/dashboard/account-code-requests/")
        self.assertContains(self.page.get(PAGE), f'href="{detail(order_id)}"')
        # The Order's page gives their phone numbers to call.
        page = self.page.get(detail(order_id))
        self.assertContains(page, '<a href="tel:+639170000001">0917 000 0001</a>')
        self.assertNotContains(page, ">+639170000001<")
        self.assertContains(page, self.haul.mover_name)

    def test_buyers_and_movers_link_to_their_account_pages(self):
        AccountCodeRequest.objects.filter(user=self.buyer).delete()
        named(self.haul.user, "Juan", "Bautista", "+639170000003")
        order_id = self.chosen_order()
        page = self.page.get(detail(order_id))
        self.assertContains(page, f'<a href="{self.buyer_page}">Ana Reyes</a>')
        self.assertContains(
            page, f'<a href="{self.mover_page}">{self.haul.mover_name}</a>'
        )

    def test_history_uses_the_portals_words_and_leaves_an_empty_note_blank(self):
        # Ticket 18: "Picked up" as in the portals, and no "-" for no note.
        order_id = self.reported_problem()
        page = self.page.get(detail(order_id)).content.decode()
        history = page[page.index("<h2>History</h2>") :]
        history = history[: history.index("</table>")]
        rows = re.findall(r"<tr><td>.*?</tr>", history, re.S)
        statuses = [re.findall(r"<td>(.*?)</td>", row, re.S)[1] for row in rows]
        self.assertIn("Picked up", statuses)
        self.assertNotIn("Picked Up", page)
        for row in rows:
            self.assertFalse(row.endswith("<td>-</td></tr>"), row)

    def test_status_colours_follow_staff_as_the_viewer(self):
        # Ticket 18, colour by viewer: for Staff an Arrived Order still waits
        # for payment (amber) and an Unpaid one blocks the Buyer (red).
        order_id = self.reported_problem()
        self.assertContains(
            self.page.get(detail(order_id)),
            '<span class="fth-badge tone-wait">Arrived</span>',
        )
        OrderTerms.objects.filter(order_id=order_id).update(status="unpaid")
        self.assertContains(
            self.page.get(detail(order_id)),
            '<span class="fth-badge tone-danger">Unpaid</span>',
        )
        self.assertContains(
            self.page.get(f"{PAGE}all/"),
            '<span class="fth-badge tone-danger">Unpaid</span>',
        )

    def test_orders_has_no_form_where_staff_type_an_order_number(self):
        page = self.page.get(PAGE)
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="order_id" type="number"')
        self.assertNotContains(page, 'value="cancel"')
        self.assertNotContains(page, 'value="no_show"')

    def test_the_orders_page_ends_or_cancels_it_under_one_red_heading(self):
        order_id = self.chosen_order()
        page = self.page.get(detail(order_id)).content.decode()
        heading = page.index("Close or cancel this Order")
        for button, why in (
            ("Record Mover no-show", "didn't come to the Farm"),
            ("Cancel Order", "No money moves"),
        ):
            with self.subTest(button=button):
                at = page.index(f">{button}</button>")
                # The explanation comes before its button, both under the heading.
                self.assertLess(heading, page.index(why, heading))
                self.assertLess(page.index(why, heading), at)
                tag = page[page.rindex("<button", 0, at) : at]
                self.assertIn("is-danger", tag)
                self.assertIn('data-confirm="', tag)
                self.assertIn(f"Order #{order_id}", tag)
        # Nobody is pre-chosen as the one who asked to cancel.
        self.assertIn('<option value="" selected disabled>Choose', page)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class PayoutNumbersPageTests(StaffPageTestBase):
    URL = "/dashboard/payout-numbers/"

    def test_approve_shows_the_number_to_call_and_asks_first(self):
        change = PayoutNumberChange.objects.create(
            user=self.farmer, old_number="+639175550000", new_number="+639181234567"
        )
        page = self.page.get(self.URL).content.decode()
        self.assertIn(f'<a href="{self.farmer_page}">Ben Cruz</a>', page)
        self.assertIn('href="tel:+639170000002"', page)
        self.assertNotIn(">+639170000002<", page)
        self.assertIn("0917 555 0000", page)  # where Payouts go now
        at = page.index(">Approve</button>")
        tag = page[page.rindex("<button", 0, at) : at]
        self.assertIn('data-confirm="Approve the new Payout number for Ben Cruz?"', tag)
        self.assertIn("0917 000 0002", tag)  # the phone to call
        self.assertIn("0918 123 4567", tag)  # where Payouts go next
        # Rejecting needs a reason, asked for in its own form.
        reject = page[page.rindex("<form", 0, page.index(">Reject</button>")) :]
        self.assertIn('name="reason"', reject[: reject.index("</form>")])
        self.assertIn("required", reject[: reject.index("</form>")])
        self.assertIn(f'value="{change.pk}"', reject[: reject.index("</form>")])


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RateCardPageTests(TestCase):
    """The Rate Card starts with ADR 0004's bands: up to 20 kg at ₱49 plus
    ₱6 per km, ..., up to 5,000 kg at ₱1,600 plus ₱36 per km."""

    databases = {"default"} if RUN_DATABASE_TESTS else set()
    URL = "/dashboard/rate-card/"

    def setUp(self):
        staff = get_user_model().objects.create_superuser(
            username="rate_staff", password="LocalStaff!482"
        )
        self.page = Client()
        self.page.force_login(staff)

    def bands(self):
        return list(
            RateCardBand.objects.order_by("max_weight_kg").values_list(
                "max_weight_kg", "base_fee", "per_km_rate"
            )
        )

    def test_each_band_shows_its_weights_and_an_example_fee(self):
        page = self.page.get(self.URL)
        self.assertContains(page, "Up to 20 kg")
        self.assertContains(page, "Over 1,000 kg, up to 5,000 kg")
        # 10 km: ₱49 + 10 x ₱6, and ₱1,600 + 10 x ₱36.
        self.assertContains(page, "₱109.00")
        self.assertContains(page, "₱1,960.00")

    def test_deleting_a_band_asks_first_and_changes_nothing_else(self):
        before = self.bands()
        fields, button = Forms(self.page.get(self.URL)).with_button(
            "Delete the band over 1,000 kg"
        )
        self.assertIn("is-danger", button["class"])
        self.page.post(self.URL, fields)
        self.assertEqual(self.bands(), before[:-1])

    def test_editing_a_band_asks_first_with_its_example_fee(self):
        small = RateCardBand.objects.get(max_weight_kg=20)
        before = self.bands()
        page = self.page.get(self.URL, {"edit": small.pk})
        fields, button = Forms(page).with_button("Save the band up to 20 kg")
        self.assertIn("₱109.00", button["data-confirm-message"])
        fields[f"band_{small.pk}_base_fee"] = "55"
        self.page.post(self.URL, fields)
        self.assertEqual(
            self.bands(),
            [(Decimal("20.00"), Decimal("55.00"), Decimal("6.00"))] + before[1:],
        )

    def test_adding_a_band_asks_first(self):
        before = self.bands()
        fields, button = Forms(self.page.get(self.URL)).with_button("Add a band")
        fields.update(
            new_max_weight_kg="8000", new_base_fee="2500", new_per_km_rate="45"
        )
        self.page.post(self.URL, fields)
        self.assertEqual(
            self.bands(),
            before + [(Decimal("8000.00"), Decimal("2500.00"), Decimal("45.00"))],
        )


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class PayoutsPageTests(StaffPageTestBase):
    URL = "/dashboard/payouts/"

    def test_retry_names_the_order_the_person_and_the_number_it_sends_to(self):
        order_id = self.paid_order()
        payout = Payout.objects.get(order_id=order_id, kind="farmer")
        Payout.objects.filter(pk=payout.pk).update(
            status="failed", failure_reason="The number refused it", amount="16000"
        )
        page = self.page.get(self.URL)
        self.assertContains(page, f'<a href="{detail(order_id)}">#{order_id}</a>')
        self.assertContains(page, f'<a href="{self.farmer_page}">Ben Cruz</a>')
        self.assertContains(page, "₱16,000.00")
        fields, button = Forms(page).with_button(f"Retry Payout #{payout.pk}")
        self.assertIn("0917 000 0002", button["data-confirm-message"])
        self.assertIn("₱16,000.00", button["data-confirm-message"])
        self.page.post(self.URL, fields)
        self.assertNotEqual(Payout.objects.get(pk=payout.pk).status, "failed")

    def test_flagged_payments_are_sorted_out_on_the_orders_page(self):
        order_id, payment = self.arrived_and_paying()
        Payment.objects.filter(pk=payment.pk).update(needs_attention=True)
        page = self.page.get(self.URL)
        self.assertContains(page, f'href="{PAGE}#flagged-payments"')
        self.assertNotContains(page, 'name="payment_id"')


class Help(HTMLParser):
    """The paragraphs Staff see in the page's main area without opening
    anything: not inside a closed <details>, a table or a form."""

    HIDDEN = {"details", "table", "form", "dialog"}

    def __init__(self, page):
        super().__init__()
        self.depth = 0
        self.inside_main = False
        self.paragraph = None
        self.paragraphs = []
        self.text = []
        self.feed(page.content.decode())
        self.text = " ".join(" ".join(self.text).split())

    def handle_starttag(self, tag, attrs):
        if tag == "main":
            self.inside_main = True
        elif tag in self.HIDDEN:
            self.depth += 1
        elif tag == "p" and self.inside_main and not self.depth:
            self.paragraph = []

    def handle_endtag(self, tag):
        if tag == "main":
            self.inside_main = False
        elif tag in self.HIDDEN:
            self.depth -= 1
        elif tag == "p" and self.paragraph is not None:
            self.paragraphs.append(" ".join("".join(self.paragraph).split()))
            self.paragraph = None

    def handle_data(self, data):
        if self.inside_main:
            self.text.append(data)
        if self.paragraph is not None:
            self.paragraph.append(data)


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class ShortHelpTests(StaffPageTestBase):
    """Each page's visible help is at most one line per section; the rules
    are under "How this works"; no developer wording."""

    def test_help_is_one_line_per_section_and_the_rest_is_tucked_away(self):
        order_id = self.reported_problem()
        pages = {
            "Orders": PAGE,
            "All Orders": f"{PAGE}all/",
            "Order": detail(order_id),
            "Payouts": "/dashboard/payouts/",
            "Payout numbers": "/dashboard/payout-numbers/",
            "Rate Card": "/dashboard/rate-card/",
        }
        for name, url in pages.items():
            with self.subTest(page=name):
                page = self.page.get(url)
                self.assertEqual(page.status_code, 200)
                help = Help(page)
                for paragraph in help.paragraphs:
                    self.assertLessEqual(len(paragraph.split()), 30, paragraph)
                for words in (
                    r"\bv3\b",
                    "Xendit",
                    "docs/adr",
                    "OpenRouteService",
                    "Marketplace Orders",
                ):
                    self.assertNotRegex(help.text, words)
                if name in ("Orders", "Payouts", "Payout numbers", "Rate Card"):
                    self.assertContains(page, '<details class="fth-how">')
