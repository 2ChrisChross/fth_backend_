"""``DELETE /api/farmers/listings/{id}/`` (mobile-app asks ticket 01; GLOSSARY:
Listing, New Commitment): the Farmer deletes one of their Listings (a soft delete).
It is taken down and marked deleted, so it leaves their Listings and the
marketplace feeds; its Orders carry on as after taking it down; it is never
held up by Ratings Due. The rule itself is tested in ``test_listings.py``."""

from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from businesses.test_orders_v3 import RUN_DATABASE_TESTS, OrderFlowTestBase
from farmers.models import MarketplaceListing

LISTINGS = "/api/farmers/listings/"
NOT_FOUND = "No MarketplaceListing matches the given query."


def listing_ids(response):
    data = response.json()
    items = data["results"] if isinstance(data, dict) else data
    return [item["listing_id"] for item in items]


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class DeleteListingApiTests(OrderFlowTestBase):
    def url(self, listing=None):
        return f"{LISTINGS}{(listing or self.listing).pk}/"

    def test_delete_answers_204_and_the_listing_is_gone(self):
        self.assertIn(self.listing.pk, listing_ids(self.farmer_api.get(LISTINGS)))
        for feed in ("/api/businesses/v3/listings/", "/api/businesses/listings/"):
            self.assertIn(self.listing.pk, listing_ids(self.buyer_api.get(feed)))

        response = self.farmer_api.delete(self.url())

        self.assertEqual(response.status_code, 204, response.content)
        self.assertEqual(response.content, b"")
        self.assertNotIn(self.listing.pk, listing_ids(self.farmer_api.get(LISTINGS)))
        for feed in ("/api/businesses/v3/listings/", "/api/businesses/listings/"):
            with self.subTest(feed=feed):
                self.assertNotIn(self.listing.pk, listing_ids(self.buyer_api.get(feed)))
        quote = self.buyer_api.get(
            f"/api/businesses/v3/listings/{self.listing.pk}/quote/",
            {"quantity_kg": "5.00"},
        )
        self.assertEqual(quote.status_code, 404)
        # Nothing chooses it again: not its schedule, pricing or expenses,
        # and it cannot be put back up.
        for path in ("calendar/", "pricing/", "expenses/"):
            with self.subTest(path=path):
                self.assertEqual(
                    self.farmer_api.get(self.url() + path).status_code, 404
                )
        back = self.farmer_api.patch(self.url(), {"is_active": True}, format="json")
        self.assertEqual(back.status_code, 404)
        self.assertEqual(self.propose().status_code, 400)
        listing = MarketplaceListing.objects.get(pk=self.listing.pk)
        self.assertEqual(listing.is_active, 0)
        self.assertIsNotNone(listing.deleted_at)

    def test_its_orders_carry_on_and_still_name_it(self):
        accepted = self.propose(quantity="10.00").data["order_id"]
        self.assertEqual(self.accept(accepted).status_code, 200)
        proposed = self.propose(quantity="5.00").data["order_id"]

        self.assertEqual(self.farmer_api.delete(self.url()).status_code, 204)

        # As after taking it down: a proposed Order can still be accepted.
        self.assertEqual(self.accept(proposed).status_code, 200)
        self.assertEqual(self.stock(), Decimal("85.00"))
        for client, base in (
            (self.buyer_api, "/api/businesses/v3/orders/"),
            (self.farmer_api, "/api/farmers/v3/orders/"),
        ):
            for order_id in (accepted, proposed):
                with self.subTest(base=base, order_id=order_id):
                    response = client.get(f"{base}{order_id}/")
                    self.assertEqual(response.status_code, 200, response.data)
                    self.assertEqual(response.data["listing_id"], self.listing.pk)
                    self.assertEqual(response.data["status"], "accepted")
                    self.assertIn("V3 tomato", str(response.data))

    def test_never_held_up_while_ratings_are_due(self):
        due = patch("businesses.new_commitments.due", return_value=[{"order_id": 1}])
        due.start()
        self.addCleanup(due.stop)
        held = self.farmer_api.patch(
            self.url(), {"price_per_kg": "45.00"}, format="json"
        )
        self.assertEqual(held.status_code, 403, held.data)  # a New Commitment

        response = self.farmer_api.delete(self.url())

        self.assertEqual(response.status_code, 204, response.content)

    def test_someone_elses_listing_and_a_second_delete_are_not_found(self):
        other = self.login("farmers", self.other_farmer)

        response = other.delete(self.url())

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data, {"detail": NOT_FOUND})
        self.assertIn(self.listing.pk, listing_ids(self.farmer_api.get(LISTINGS)))

        self.assertEqual(self.farmer_api.delete(self.url()).status_code, 204)
        again = self.farmer_api.delete(self.url())
        self.assertEqual(again.status_code, 404)
        self.assertEqual(again.data, {"detail": NOT_FOUND})
        self.assertEqual(self.farmer_api.delete(f"{LISTINGS}999999/").status_code, 404)

    def test_the_same_404_as_patch(self):
        other = self.login("farmers", self.other_farmer)
        patched = other.patch(self.url(), {"title": "Mine"}, format="json")
        deleted = other.delete(self.url())
        self.assertEqual(
            (deleted.status_code, deleted.data), (patched.status_code, patched.data)
        )
