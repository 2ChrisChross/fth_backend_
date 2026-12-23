"""A deleted Account leaves every Staff count and list of Farmers, Buyers
and Movers alike (soft deletes ticket 02). An Account is deleted by
``USERS.deleted_at`` (soft deletes ticket 01) and every row is kept; a
Business or Mover removed on its own row (``date_time_deleted``) leaves them
too, as a removed Mover already did. A Business or Mover with no Account on
record stays, as before."""

from decimal import Decimal

from django.utils import timezone

from businesses.models import BulkBuyer
from dashboard.test_accounts_pages import StaffPageTestCase, account
from movers.models import Mover, Vehicle


class DeletedAccountsLeaveStaffCountsTests(StaffPageTestCase):
    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.farmer = account("Kept", "Farmer", "Farmer", verified=1)
        self.gone_farmer = account("Gone", "Farmer", "Farmer", verified=1)
        self.buyer = BulkBuyer.objects.create(
            user=account("Kept", "Buyer", "Bulk_Buyer", verified=1),
            business_name="Kept Business",
        )
        self.gone_buyer = BulkBuyer.objects.create(
            user=account("Gone", "Buyer", "Bulk_Buyer", verified=1),
            business_name="Gone Business",
        )
        self.removed_business = BulkBuyer.objects.create(
            user=account("Removed", "Buyer", "Bulk_Buyer", verified=1),
            business_name="Removed Business",
            date_time_deleted=now,
        )
        self.ownerless_business = BulkBuyer.objects.create(
            business_name="Ownerless Business"
        )
        self.mover = Mover.objects.create(
            user=account("Kept", "Manager", "Mover_Manager", verified=1),
            mover_name="Kept Movers",
        )
        self.gone_mover = Mover.objects.create(
            user=account("Gone", "Manager", "Mover_Manager", verified=1),
            mover_name="Gone Movers",
        )
        self.ownerless_mover = Mover.objects.create(mover_name="Ownerless Movers")
        for number, mover in enumerate(
            (self.mover, self.gone_mover, self.ownerless_mover)
        ):
            Vehicle.objects.create(
                user=mover.user,
                mover=mover,
                plate_number=f"DEL {number}",
                max_weight_capacity_kg=Decimal("1000"),
            )
        for user in (self.gone_farmer, self.gone_buyer.user, self.gone_mover.user):
            user.deleted_at = now
            user.save(update_fields=["deleted_at"])

    def listed(self, url):
        return {row["id"] for row in self.client.get(url).context["rows"]}

    def cards(self):
        page = self.client.get("/dashboard/reports/")
        return {card["key"]: card for card in page.context["cards"]}

    def test_the_farmers_list_and_count_leave_out_deleted_accounts(self):
        self.assertEqual(self.listed("/dashboard/farmers/"), {self.farmer.pk})
        card = self.cards()["farmers"]
        self.assertEqual(card["total"], 1)
        self.assertEqual([part["count"] for part in card["parts"]], [1])

    def test_the_buyers_list_and_count_leave_out_deleted_accounts(self):
        kept = {self.buyer.pk, self.ownerless_business.pk}
        self.assertEqual(self.listed("/dashboard/businesses/"), kept)
        card = self.cards()["businesses"]
        self.assertEqual(card["total"], 2)
        # The ownerless Business counts as Pending, as before.
        self.assertEqual(sum(part["count"] for part in card["parts"]), 2)
        verified = self.client.get(
            "/dashboard/businesses/", {"status_filter": "verified"}
        )
        self.assertEqual(
            {row["id"] for row in verified.context["rows"]}, {self.buyer.pk}
        )

    def test_the_movers_list_and_counts_leave_out_deleted_accounts(self):
        kept = {self.mover.pk, self.ownerless_mover.pk}
        self.assertEqual(self.listed("/dashboard/movers/"), kept)
        cards = self.cards()
        self.assertEqual(cards["movers"]["total"], 2)
        # The Vehicles of the Movers listed, no others.
        self.assertEqual(cards["vehicles"]["total"], 2)

    def test_a_search_finds_no_deleted_account(self):
        for url, query in (
            ("/dashboard/farmers/", "Gone"),
            ("/dashboard/businesses/", "Gone"),
            ("/dashboard/movers/", "Gone"),
            ("/dashboard/movers/", "DEL 1"),
        ):
            with self.subTest(url=url, query=query):
                page = self.client.get(url, {"q": query})
                self.assertEqual(page.context["rows"], [])
