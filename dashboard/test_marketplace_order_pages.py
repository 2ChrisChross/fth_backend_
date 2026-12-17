"""The portal screens for v3 Orders, and the Staff pages to browse every
Order and open one."""

import os
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from businesses.test_cancellation import PAGE, MoneyTestBase
from shared.models import AuditLog, User

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"
LIST = "/dashboard/marketplace-orders/all/"


def detail(order_id):
    return f"/dashboard/marketplace-orders/{order_id}/"


class PortalPagesTests(TestCase):
    databases = set()

    def test_buyer_portal_proposes_and_follows_v3_orders(self):
        page = self.client.get(reverse("buyer_web_dashboard"))
        self.assertContains(page, "shared/orders_v3.js")
        self.assertContains(page, 'id="order-quote"')
        self.assertContains(page, 'name="agreed_price_per_kg"')
        self.assertContains(page, 'value="buyer_pickup"')
        self.assertContains(page, 'id="report-dialog"')
        self.assertContains(page, 'id="unchosen-dialog"')
        # The unchosen choice sends the API's words (ticket 45).
        self.assertContains(page, 'name="choice" value="cancel"')

    def test_farmer_portal_has_orders_and_payouts(self):
        page = self.client.get(reverse("farmer_web_dashboard"))
        self.assertContains(page, 'data-panel="orders"')
        self.assertContains(page, 'id="accept-dialog"')
        self.assertContains(page, 'id="home-payouts"')
        self.assertContains(page, "farmers/orders_web.js")


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class MarketplaceOrderPagesTests(MoneyTestBase):
    def test_staff_find_an_order_and_see_everything_about_it(self):
        order_id = self.chosen_order()
        page = self.page.get(LIST)
        self.assertContains(page, f'href="{detail(order_id)}"')
        self.assertContains(self.page.get(LIST, {"q": str(order_id)}), f"#{order_id}")
        self.assertNotContains(
            self.page.get(LIST, {"status": "completed"}), f'href="{detail(order_id)}"'
        )
        self.assertContains(
            self.page.get(LIST, {"q": self.buyer.username, "status": "active"}),
            f'href="{detail(order_id)}"',
        )

        page = self.page.get(detail(order_id))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, self.haul.mover_name)
        # Nothing is paid before arrival (ticket 40).
        self.assertContains(page, "No Payments.")
        self.assertContains(page, "No Payouts.")
        self.assertContains(page, "Record Mover no-show")
        self.assertContains(page, "Cancel Order")
        self.assertNotContains(page, "Settle the reported problem")
        self.assertEqual(self.page.get(detail(999999)).status_code, 404)

    def test_actions_on_the_detail_page_come_back_to_it(self):
        order_id = self.accepted_order()
        with self.captureOnCommitCallbacks(execute=True):
            response = self.page.post(
                detail(order_id),
                {
                    "action": "cancel",
                    "order_id": order_id,
                    "requested_by": "buyer",
                    "note": "Changed plans",
                },
            )
        self.assertRedirects(response, detail(order_id), fetch_redirect_response=False)
        self.assertEqual(self.terms(order_id).status, "cancelled")
        page = self.page.get(detail(order_id))
        self.assertContains(page, "Changed plans")
        self.assertContains(page, "No Staff action is open")

    def test_people_on_an_order_are_named_and_found_by_name(self):
        # "By" and "chosen by" name the Account, linked (code review P4).
        User.objects.filter(pk=self.buyer.pk).update(
            first_name="Ana", last_name="Santos"
        )
        User.objects.filter(pk=self.haul.user_id).update(
            first_name="Juan", last_name="Bautista"
        )
        order_id = self.chosen_order()
        page = self.page.get(detail(order_id))
        mover_page = reverse("movers:detail", args=[self.haul.pk])
        self.assertContains(page, f'<a href="{mover_page}">Juan Bautista</a>')
        self.assertContains(page, ">Ana Santos</a>")
        self.assertNotContains(page, f"({self.buyer.username})")
        self.assertNotContains(page, f"by {self.haul.user.username}")
        # All Orders finds an Order by a person's name, the Business or the Mover.
        for query in ("Santos", "Ana", "V3 Buyer", "Haul Co"):
            with self.subTest(query=query):
                self.assertContains(
                    self.page.get(LIST, {"q": query}), f'href="{detail(order_id)}"'
                )
        self.assertNotContains(
            self.page.get(LIST, {"q": "Nobody here"}), f'href="{detail(order_id)}"'
        )

    def test_the_order_page_acts_only_on_its_own_order(self):
        # A hidden order_id naming another Order is refused (code review P8).
        shown, other = self.accepted_order(), self.accepted_order()
        cancel = {"action": "cancel", "requested_by": "buyer", "note": "By phone"}
        with self.captureOnCommitCallbacks(execute=True):
            response = self.page.post(detail(shown), {**cancel, "order_id": other})
        self.assertRedirects(response, detail(shown), fetch_redirect_response=False)
        self.assertEqual(self.terms(other).status, "accepted")
        self.assertEqual(self.terms(shown).status, "accepted")
        self.assertContains(
            self.page.get(detail(shown)), "This page acts only on its own Order"
        )
        # Without one, the page acts on the Order it shows.
        with self.captureOnCommitCallbacks(execute=True):
            self.page.post(detail(shown), cancel)
        self.assertEqual(self.terms(shown).status, "cancelled")
        self.assertEqual(self.terms(other).status, "accepted")

    def test_the_orders_list_takes_only_the_actions_it_offers(self):
        # Cancel, no-show, settle and Close as Unpaid are on the Order's own
        # page only (code review P8); the list sorts out flagged Payments.
        order_id = self.accepted_order()
        for data in (
            {"action": "cancel", "requested_by": "buyer", "note": "By phone"},
            {"action": "no_show", "note": "Never came"},
            {"action": "close_unpaid", "note": "Never paid"},
            {"action": "settle", "amount": "0", "farmer_shortfall": "0"},
        ):
            with self.subTest(action=data["action"]):
                with self.captureOnCommitCallbacks(execute=True):
                    self.page.post(PAGE, {"order_id": order_id, **data})
                self.assertEqual(self.terms(order_id).status, "accepted")
        self.assertContains(
            self.page.get(PAGE), "Open the Order to do that", status_code=200
        )

    def test_the_pages_need_the_manage_orders_permission(self):
        # Staff in a group without businesses.manage_orders are refused.
        clerk = get_user_model().objects.create_user(
            username="orders_clerk", password="LocalStaff!482", is_staff=True
        )
        clerk.groups.add(Group.objects.create(name="Order-less clerks"))
        client = Client()
        client.force_login(clerk)
        self.assertNotEqual(client.get(LIST).status_code, 200)
        self.assertNotEqual(client.get(detail(1)).status_code, 200)
        # Nor can they act on an Order from either page.
        order_id = self.accepted_order()
        actions = (
            {"action": "cancel", "requested_by": "buyer", "note": "By phone"},
            {"action": "no_show", "note": "Never came"},
            {"action": "payment_sorted", "payment_id": 1, "note": "Sorted"},
        )
        for page in (PAGE, detail(order_id)):
            for data in actions:
                with self.subTest(page=page, action=data["action"]):
                    with self.captureOnCommitCallbacks(execute=True):
                        client.post(page, {"order_id": order_id, **data})
        self.assertEqual(self.terms(order_id).status, "accepted")
        self.assertFalse(
            AuditLog.objects.filter(action_type="PAYMENT_SORTED_BY_STAFF").exists()
        )
