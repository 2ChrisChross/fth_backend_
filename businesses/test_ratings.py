"""Capstone ticket 37: Ratings after delivery (see GLOSSARY.md: Rating).

After an Order reaches Completed, each party rates the others within 7
Manila days: 1 to 5 stars or "No opinion", with an optional comment. A
Rating stays hidden until both people have answered each other or the 7 days
end, and can be changed until then. Averages show from 3 revealed Ratings.
Each Rating keeps what it was about, for the person rated and Staff only.
"""

import os
from datetime import datetime, time, timedelta
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from businesses.models import OrderTerms, Rating
from businesses.order_flow import mark_paid
from businesses.ratings import MANILA, rate_by, window_closes_at
from movers.models import DeliveryTrip
from movers.test_trips_v3 import TripsV3TestBase
from shared import fake_sms
from shared.models import Notification, PhoneNumber, SmsSetting

RUN_DATABASE_TESTS = os.environ.get("FTH_DATABASE_TESTS") == "1"

BUYER_API = "/api/businesses/ratings"
FARMER_API = "/api/farmers/ratings"
MOVER_API = "/api/movers/ratings"


def manila(day, hour=12):
    """A moment on a Manila day."""
    return datetime.combine(day, time(hour), tzinfo=MANILA)


class RatingWindowRuleTests(SimpleTestCase):
    """The window, in Manila days, tested directly: no database needed."""

    def test_an_order_completed_on_dec_20_can_be_rated_until_the_end_of_dec_27(self):
        completed = manila(datetime(2026, 12, 20).date(), hour=9)
        self.assertEqual(rate_by(completed), datetime(2026, 12, 27).date())
        self.assertEqual(
            window_closes_at(completed), manila(datetime(2026, 12, 28).date(), 0)
        )

    def test_late_at_night_in_manila_counts_as_that_manila_day(self):
        # 23:30 on Dec 20 in Manila is 15:30 UTC: still Dec 20 there.
        completed = manila(datetime(2026, 12, 20).date(), hour=23).replace(minute=30)
        self.assertEqual(rate_by(completed), datetime(2026, 12, 27).date())
        # 00:30 on Dec 21 in Manila is still Dec 20 in UTC.
        early = manila(datetime(2026, 12, 21).date(), hour=0).replace(minute=30)
        self.assertEqual(rate_by(early), datetime(2026, 12, 28).date())


@skipUnless(RUN_DATABASE_TESTS, "Requires a preinitialized PostgreSQL test database")
class RatingsTestBase(TripsV3TestBase):
    """Completed Orders: a Buyer Pickup, and one a Mover carried on a Trip."""

    def setUp(self):
        super().setUp()
        self.farmer_ratings = self.farmer_api
        self.buyer_ratings = self.buyer_api
        self.mover_ratings = self.haul_api

    def pay(self, order_id):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(mark_paid(order_id, f"payment-{order_id}"))
        return OrderTerms.objects.get(order_id=order_id)

    def completed_pickup(self):
        """A Buyer Pickup the Buyer collected and paid for: no Mover."""
        order_id = self.accepted_order(delivery_choice="buyer_pickup")
        response = self.farmer_api.post(f"/api/farmers/v3/orders/{order_id}/picked-up/")
        self.assertEqual(response.status_code, 200, response.data)
        self.pay(order_id)
        return order_id

    def completed_by_mover(self):
        """A Mover carried it on a Trip with Dan and the TRK 321 truck."""
        order_id = self.chosen_order()
        self.assertEqual(self.plan([order_id]).status_code, 201)
        self.assertEqual(self.mover_step(order_id, "picked-up").status_code, 200)
        self.assertEqual(self.arrive(order_id).status_code, 200)
        self.pay(order_id)
        return order_id

    def rate(self, api, base, order_id, rated, **answer):
        return api.put(f"{base}/orders/{order_id}/{rated}/", answer, format="json")

    def to_give(self, api, base):
        response = api.get(f"{base}/to-give/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def received(self, api, base):
        response = api.get(f"{base}/received/")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def later(self, **delta):
        """Run the code as if it were ``delta`` from now."""
        moment = timezone.now() + timedelta(**delta)
        patcher = patch("django.utils.timezone.now", return_value=moment)
        patcher.start()
        self.addCleanup(patcher.stop)
        return moment


class WhoRatesWhomTests(RatingsTestBase):
    def test_on_a_buyer_pickup_the_buyer_and_farmer_rate_each_other_only(self):
        order_id = self.completed_pickup()

        buyer_owes = self.to_give(self.buyer_api, BUYER_API)
        farmer_owes = self.to_give(self.farmer_api, FARMER_API)

        self.assertEqual([item["order_id"] for item in buyer_owes], [order_id])
        self.assertEqual([p["rated"] for p in buyer_owes[0]["people"]], ["farmer"])
        self.assertEqual([p["rated"] for p in farmer_owes[0]["people"]], ["buyer"])
        self.assertEqual(self.to_give(self.haul_api, MOVER_API), [])
        refused = self.rate(self.buyer_api, BUYER_API, order_id, "mover", stars=5)
        self.assertEqual(refused.status_code, 404)

    def test_when_a_mover_carried_it_everyone_rates_the_other_two(self):
        order_id = self.completed_by_mover()

        def rated(api, base):
            return sorted(p["rated"] for p in self.to_give(api, base)[0]["people"])

        self.assertEqual(rated(self.buyer_api, BUYER_API), ["farmer", "mover"])
        self.assertEqual(rated(self.farmer_api, FARMER_API), ["buyer", "mover"])
        self.assertEqual(rated(self.haul_api, MOVER_API), ["buyer", "farmer"])
        for api, base, rated_role in (
            (self.buyer_api, BUYER_API, "mover"),
            (self.farmer_api, FARMER_API, "mover"),
            (self.haul_api, MOVER_API, "buyer"),
            (self.haul_api, MOVER_API, "farmer"),
        ):
            response = self.rate(api, base, order_id, rated_role, stars=4)
            self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Rating.objects.filter(order_id=order_id).count(), 4)

    def test_people_not_on_the_order_and_orders_not_completed_are_refused(self):
        order_id = self.completed_pickup()
        rival = self.rate(self.rival_api, MOVER_API, order_id, "farmer", stars=1)
        self.assertEqual(rival.status_code, 404)
        other_buyer = self.login("businesses", self.other_buyer)
        stranger = self.rate(other_buyer, BUYER_API, order_id, "farmer", stars=1)
        self.assertEqual(stranger.status_code, 404)
        self.assertEqual(
            self.rate(
                self.buyer_api, BUYER_API, order_id, "buyer", stars=5
            ).status_code,
            404,
        )
        open_order = self.accepted_order()
        early = self.rate(self.buyer_api, BUYER_API, open_order, "farmer", stars=5)
        self.assertEqual(early.status_code, 409)
        self.assertEqual(Rating.objects.count(), 0)

    def test_an_answer_is_stars_or_no_opinion_and_a_short_comment(self):
        order_id = self.completed_pickup()

        def answer(**body):
            return self.rate(self.buyer_api, BUYER_API, order_id, "farmer", **body)

        self.assertEqual(answer().status_code, 400)
        self.assertEqual(answer(stars=0).status_code, 400)
        self.assertEqual(answer(stars=6).status_code, 400)
        self.assertEqual(answer(stars=4, no_opinion=True).status_code, 400)
        self.assertEqual(answer(no_opinion=True, comment="Hm").status_code, 400)
        self.assertEqual(answer(stars=4, comment="x" * 501).status_code, 400)
        response = answer(stars=4, comment="  Good tomatoes  ")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["stars"], 4)
        self.assertFalse(response.data["no_opinion"])
        self.assertEqual(response.data["comment"], "Good tomatoes")
        # A comment waits for Staff approval (ticket 39); its writer sees it.
        self.assertEqual(response.data["comment_state"], "pending")
        self.assertFalse(response.data["revealed"])


class AskingToRateTests(RatingsTestBase):
    def test_completing_an_order_asks_each_party_to_rate_it_by_day_7(self):
        order_id = self.completed_by_mover()
        terms = OrderTerms.objects.get(order_id=order_id)
        last_day = rate_by(terms.completed_at)

        for user in (self.buyer, self.farmer, self.haul.user):
            note = Notification.objects.get(user=user, kind="order.rate_requested")
            self.assertEqual(note.title, f"How did Order #{order_id} go?")
            self.assertEqual(note.body, f"Rate it by {last_day:%b} {last_day.day}.")
            self.assertEqual(note.data["order_id"], order_id)
            self.assertEqual(note.data["rate_by"], last_day.isoformat())

    def test_with_no_mover_only_the_buyer_and_farmer_are_asked(self):
        self.completed_pickup()
        asked = set(
            Notification.objects.filter(kind="order.rate_requested").values_list(
                "user_id", flat=True
            )
        )
        self.assertEqual(asked, {self.buyer.pk, self.farmer.pk})


class WindowTests(RatingsTestBase):
    def test_the_last_day_to_rate_is_listed_and_the_window_then_closes(self):
        order_id = self.completed_pickup()
        terms = OrderTerms.objects.get(order_id=order_id)
        listed = self.to_give(self.buyer_api, BUYER_API)[0]
        self.assertEqual(listed["rate_by"], rate_by(terms.completed_at))

        closes = window_closes_at(terms.completed_at)
        with patch(
            "django.utils.timezone.now", return_value=closes - timedelta(seconds=1)
        ):
            last_minute = self.rate(
                self.buyer_api, BUYER_API, order_id, "farmer", stars=3
            )
        self.assertEqual(last_minute.status_code, 201, last_minute.data)
        with patch("django.utils.timezone.now", return_value=closes):
            self.assertEqual(self.to_give(self.farmer_api, FARMER_API), [])
            late = self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=3)
        self.assertEqual(late.status_code, 409)


class HiddenUntilBothAnswerTests(RatingsTestBase):
    def test_a_rating_is_hidden_until_the_other_person_answers_too(self):
        order_id = self.completed_pickup()
        self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=2)
        self.assertEqual(self.received(self.farmer_api, FARMER_API), [])

        response = self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=5)
        self.assertTrue(response.data["revealed"])

        farmer_sees = self.received(self.farmer_api, FARMER_API)
        buyer_sees = self.received(self.buyer_api, BUYER_API)
        self.assertEqual(
            [(r["order_id"], r["stars"]) for r in farmer_sees], [(order_id, 2)]
        )
        self.assertEqual([r["stars"] for r in buyer_sees], [5])
        self.assertEqual(farmer_sees[0]["from"], "a Buyer")

    def test_no_opinion_counts_as_an_answer_and_reveals_the_other_rating(self):
        order_id = self.completed_pickup()
        self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=1)
        skipped = self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", no_opinion=True
        )
        self.assertEqual(skipped.status_code, 201, skipped.data)
        self.assertTrue(skipped.data["no_opinion"])
        self.assertIsNone(skipped.data["stars"])
        self.assertEqual(
            [r["stars"] for r in self.received(self.buyer_api, BUYER_API)], [1]
        )
        self.assertEqual(
            [r["no_opinion"] for r in self.received(self.farmer_api, FARMER_API)],
            [True],
        )

    def test_an_unanswered_rating_is_revealed_once_the_7_days_end(self):
        order_id = self.completed_pickup()
        self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=4)
        closes = window_closes_at(
            OrderTerms.objects.get(order_id=order_id).completed_at
        )
        with patch(
            "django.utils.timezone.now", return_value=closes - timedelta(seconds=1)
        ):
            self.assertEqual(self.received(self.farmer_api, FARMER_API), [])
        with patch("django.utils.timezone.now", return_value=closes):
            shown = self.received(self.farmer_api, FARMER_API)
        self.assertEqual([r["stars"] for r in shown], [4])
        self.assertEqual(shown[0]["revealed_at"], closes)

    def test_on_a_mover_order_each_pair_is_revealed_on_its_own(self):
        order_id = self.completed_by_mover()
        self.rate(self.buyer_api, BUYER_API, order_id, "mover", stars=3)
        self.rate(self.farmer_api, FARMER_API, order_id, "mover", stars=4)
        self.rate(self.haul_api, MOVER_API, order_id, "farmer", stars=5)
        # The Mover and the Farmer answered each other; the Buyer is still
        # waiting for the Mover's answer.
        self.assertEqual(
            [r["stars"] for r in self.received(self.haul_api, MOVER_API)], [4]
        )
        self.assertEqual(
            [r["stars"] for r in self.received(self.farmer_api, FARMER_API)], [5]
        )
        self.assertEqual(self.received(self.buyer_api, BUYER_API), [])


class ChangingARatingTests(RatingsTestBase):
    def test_a_rating_can_be_changed_until_it_is_revealed_then_it_is_fixed(self):
        order_id = self.completed_pickup()
        first = self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=2)
        changed = self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=4, comment="Fine"
        )
        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertEqual(changed.data["rating_id"], first.data["rating_id"])
        self.assertEqual(changed.data["stars"], 4)
        self.assertIsNotNone(changed.data["changed_at"])
        self.assertTrue(changed.data["can_change"])

        self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=5)
        refused = self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=1)
        self.assertEqual(refused.status_code, 409)
        also = self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=1)
        self.assertEqual(also.status_code, 409)
        self.assertEqual(Rating.objects.get(rater_role="buyer").stars, 4)

    def test_no_opinion_is_final_even_before_it_is_revealed(self):
        # Owner decision R19 (2026-12-20): skipping is final for that Order.
        order_id = self.completed_pickup()
        skipped = self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", no_opinion=True
        )
        self.assertEqual(skipped.status_code, 201, skipped.data)
        self.assertFalse(skipped.data["can_change"])
        refused = self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=1)
        self.assertEqual(refused.status_code, 409)
        rating = Rating.objects.get(rater_role="buyer")
        self.assertIsNone(rating.stars)
        self.assertIsNone(rating.revealed_at)

    def test_a_changed_comment_waits_for_staff_approval_again(self):
        order_id = self.completed_pickup()
        self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=4, comment="Good"
        )
        Rating.objects.update(comment_state=Rating.CommentState.APPROVED)
        same = self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=5, comment="Good"
        )
        self.assertEqual(same.data["comment_state"], "approved")
        rewritten = self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=5, comment="Great"
        )
        self.assertEqual(rewritten.data["comment_state"], "pending")
        removed = self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=5)
        self.assertIsNone(removed.data["comment_state"])
        self.assertEqual(removed.data["comment"], "")

    def test_the_order_view_shows_my_answers_and_what_is_left(self):
        order_id = self.completed_by_mover()
        self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=5)
        item = self.buyer_api.get(f"{BUYER_API}/orders/{order_id}/").data
        people = {person["rated"]: person for person in item["people"]}
        self.assertEqual(people["farmer"]["rating"]["stars"], 5)
        self.assertIsNone(people["mover"]["rating"])
        self.assertEqual(people["mover"]["name"], "Haul Co")
        self.assertTrue(item["open"])
        stranger = self.rival_api.get(f"{MOVER_API}/orders/{order_id}/")
        self.assertEqual(stranger.status_code, 404)

    def test_answering_everyone_takes_the_order_off_the_list_once_revealed(self):
        order_id = self.completed_pickup()
        self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=5)
        # Still changeable, so still listed.
        self.assertEqual(len(self.to_give(self.buyer_api, BUYER_API)), 1)
        self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=5)
        self.assertEqual(self.to_give(self.buyer_api, BUYER_API), [])
        self.assertEqual(self.to_give(self.farmer_api, FARMER_API), [])


class NeverMoreThanAnOpinionTests(RatingsTestBase):
    def test_a_one_star_rating_changes_no_order_strike_or_payout(self):
        from businesses.models import BuyerStrike
        from movers.models import Strike
        from payments.models import Payout

        order_id = self.completed_by_mover()
        before = OrderTerms.objects.values().get(order_id=order_id)
        payouts = list(Payout.objects.filter(order_id=order_id).values())
        for api, base, rated in (
            (self.buyer_api, BUYER_API, "farmer"),
            (self.buyer_api, BUYER_API, "mover"),
            (self.farmer_api, FARMER_API, "buyer"),
            (self.haul_api, MOVER_API, "buyer"),
        ):
            self.rate(api, base, order_id, rated, stars=1)
        self.assertEqual(OrderTerms.objects.values().get(order_id=order_id), before)
        self.assertEqual(
            list(Payout.objects.filter(order_id=order_id).values()), payouts
        )
        self.assertFalse(BuyerStrike.objects.exists())
        self.assertFalse(Strike.objects.exists())
        self.assertEqual(self.accepted_order() > 0, True)


class WhatItWasAboutTests(RatingsTestBase):
    def answer_both_ways(self, order_id, first, second):
        api_of = {
            "buyer": (self.buyer_api, BUYER_API),
            "farmer": (self.farmer_api, FARMER_API),
            "mover": (self.haul_api, MOVER_API),
        }
        self.rate(*api_of[first], order_id, second, stars=3)
        self.rate(*api_of[second], order_id, first, stars=3)

    def test_the_mover_sees_the_driver_and_vehicle_of_the_trip(self):
        self.truck.truck_model = "Isuzu Elf"
        self.truck.save(update_fields=["truck_model"])
        order_id = self.completed_by_mover()
        self.answer_both_ways(order_id, "buyer", "mover")
        trip = DeliveryTrip.objects.get(manifests__order_id=order_id)

        about = self.received(self.haul_api, MOVER_API)[0]["about"]

        self.assertEqual(
            about,
            {
                "mover": "Haul Co",
                "trip_id": trip.pk,
                "driver": "Dan",
                "vehicle": {"name": "Isuzu Elf", "plate": "TRK 321"},
            },
        )

    def test_the_farmer_sees_the_farm_crop_freshness_and_pickup_date(self):
        order_id = self.completed_by_mover()
        self.answer_both_ways(order_id, "buyer", "farmer")
        terms = OrderTerms.objects.get(order_id=order_id)

        about = self.received(self.farmer_api, FARMER_API)[0]["about"]

        self.assertEqual(about["crop"], "V3 tomato")
        self.assertEqual(about["pickup_date"], terms.pickup_date.isoformat())
        self.assertIn("farm", about)
        self.assertIn("freshness_at_pickup", about)

    def test_the_buyer_sees_the_dropoff_pickup_date_and_paying_on_time(self):
        order_id = self.completed_by_mover()
        self.answer_both_ways(order_id, "mover", "buyer")
        terms = OrderTerms.objects.get(order_id=order_id)

        about = self.received(self.buyer_api, BUYER_API)[0]["about"]

        self.assertEqual(
            about,
            {
                "dropoff": "V3 Buyer",
                "pickup_date": terms.pickup_date.isoformat(),
                "paid_on_time": True,
            },
        )

    def test_the_details_are_kept_as_they_were_when_the_rating_was_given(self):
        order_id = self.completed_by_mover()
        self.rate(self.buyer_api, BUYER_API, order_id, "mover", stars=2)
        self.driver.full_name = "Daniel Santos"
        self.driver.save(update_fields=["full_name"])
        self.rate(self.haul_api, MOVER_API, order_id, "buyer", stars=4)
        self.assertEqual(
            self.received(self.haul_api, MOVER_API)[0]["about"]["driver"], "Dan"
        )

    def test_the_writer_and_other_people_never_see_the_details(self):
        order_id = self.completed_by_mover()
        given = self.rate(self.buyer_api, BUYER_API, order_id, "mover", stars=2)
        self.assertNotIn("about", given.data)
        listed = self.buyer_api.get(f"{BUYER_API}/orders/{order_id}/").data
        self.assertNotIn("Dan", str(listed))
        self.assertNotIn("TRK 321", str(listed))


class AverageTests(RatingsTestBase):
    def rated_farmer(self, *stars):
        """The Farmer, rated by the Buyer on one Buyer Pickup per star count,
        each revealed by the Farmer's answer."""
        for count in stars:
            order_id = self.completed_pickup()
            body = {"no_opinion": True} if count is None else {"stars": count}
            self.rate(self.buyer_api, BUYER_API, order_id, "farmer", **body)
            self.rate(self.farmer_api, FARMER_API, order_id, "buyer", no_opinion=True)

    def summary(self, api, base):
        return api.get(f"{base}/summary/").data

    def test_an_average_shows_from_3_revealed_ratings_with_stars(self):
        self.rated_farmer(5, 4, None)
        mine = self.summary(self.farmer_api, FARMER_API)
        self.assertEqual((mine["average"], mine["count"]), (None, 2))
        self.assertEqual(mine["shown_from"], 3)

        self.rated_farmer(4)
        mine = self.summary(self.farmer_api, FARMER_API)
        self.assertEqual((mine["average"], mine["count"]), (Decimal("4.3"), 3))

    def test_hidden_ratings_do_not_count(self):
        for _ in range(3):
            order_id = self.completed_pickup()
            self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=1)
        self.assertEqual(self.summary(self.farmer_api, FARMER_API)["count"], 0)

    def test_a_deleted_raters_stars_stay_and_their_comment_is_from_a_former_user(self):
        self.rated_farmer(5, 5)
        order_id = self.completed_pickup()
        self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=2, comment="Late"
        )
        self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=3)
        Rating.objects.filter(comment="Late").update(comment_state="approved")
        type(self.buyer).objects.filter(pk=self.buyer.pk).update(
            deleted_at=timezone.now()
        )

        mine = self.summary(self.farmer_api, FARMER_API)

        self.assertEqual((mine["average"], mine["count"]), (Decimal("4.0"), 3))
        self.assertEqual(mine["comments"][0]["from"], "a former user")
        self.assertEqual(mine["comments"][0]["comment"], "Late")
        received = self.received(self.farmer_api, FARMER_API)
        self.assertEqual(received[0]["from"], "a former user")

    def test_comments_are_shown_to_others_only_once_approved(self):
        self.rated_farmer(5, 5)
        order_id = self.completed_pickup()
        self.rate(
            self.buyer_api, BUYER_API, order_id, "farmer", stars=4, comment="Nice"
        )
        self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=3)
        self.assertEqual(self.summary(self.farmer_api, FARMER_API)["comments"], [])
        self.assertIsNone(self.received(self.farmer_api, FARMER_API)[0]["comment"])
        listing = self.buyer_api.get("/api/businesses/v3/listings/").data[0]
        self.assertEqual(listing["farmer_rating"]["comments"], [])

        Rating.objects.filter(comment="Nice").update(comment_state="approved")
        listing = self.buyer_api.get("/api/businesses/v3/listings/").data[0]
        self.assertEqual(
            [c["comment"] for c in listing["farmer_rating"]["comments"]], ["Nice"]
        )
        self.assertEqual(listing["farmer_rating"]["comments"][0]["from"], "a Buyer")

    def test_buyers_see_the_farmers_average_on_listings_from_3(self):
        self.rated_farmer(5, 4)
        listing = self.buyer_api.get("/api/businesses/v3/listings/").data[0]
        self.assertIsNone(listing["farmer_rating"])
        self.rated_farmer(3)
        listing = self.buyer_api.get("/api/businesses/v3/listings/").data[0]
        self.assertEqual(listing["farmer_rating"]["average"], Decimal("4.0"))
        self.assertEqual(listing["farmer_rating"]["count"], 3)
        self.assertNotIn("about", str(listing["farmer_rating"]))

    def rated_buyer(self, times):
        for _ in range(times):
            order_id = self.completed_pickup()
            self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=2)
            self.rate(self.buyer_api, BUYER_API, order_id, "farmer", no_opinion=True)

    def test_farmers_see_the_buyers_average_on_proposals(self):
        self.rated_buyer(3)
        order_id = self.propose().data["order_id"]
        detail = self.farmer_api.get(f"/api/farmers/v3/orders/{order_id}/").data
        listed = self.farmer_api.get("/api/farmers/v3/orders/").data
        self.assertEqual(detail["buyer_rating"]["average"], Decimal("2.0"))
        self.assertEqual(listed[0]["buyer_rating"]["count"], 3)

    def test_movers_see_the_buyer_and_farmer_averages_on_open_deliveries(self):
        self.rated_buyer(3)
        self.accepted_order()
        open_delivery = self.haul_api.get("/api/movers/open-deliveries/").data[0]
        self.assertEqual(open_delivery["buyer_rating"]["average"], Decimal("2.0"))
        self.assertIsNone(open_delivery["farmer_rating"])

    def test_buyer_and_farmer_see_the_movers_average_on_orders_it_chose(self):
        for _ in range(3):
            order_id = self.completed_by_mover()
            self.rate(self.buyer_api, BUYER_API, order_id, "mover", stars=5)
            self.rate(self.haul_api, MOVER_API, order_id, "buyer", stars=5)
        chosen = self.chosen_order()
        buyer_view = self.buyer_api.get(f"/api/businesses/v3/orders/{chosen}/").data
        farmer_view = self.farmer_api.get(f"/api/farmers/v3/orders/{chosen}/").data
        self.assertEqual(buyer_view["mover"]["rating"]["average"], Decimal("5.0"))
        self.assertEqual(farmer_view["mover"]["rating"]["count"], 3)
        mine = self.summary(self.haul_api, MOVER_API)
        self.assertEqual((mine["average"], mine["count"]), (Decimal("5.0"), 3))


@override_settings(
    SMS_PROVIDER="fake", NOTIFICATION_CHANNELS=["shared.sms_notifications.SmsChannel"]
)
class RateRequestTextTests(RatingsTestBase):
    def test_an_sms_only_farmer_is_texted_the_last_day_to_rate(self):
        PhoneNumber.objects.create(
            user=self.farmer, mobile_number="+639171110001", is_verified=1
        )
        SmsSetting.objects.create(user=self.farmer, enabled=True, sms_only=True)
        fake_sms.clear()

        order_id = self.completed_pickup()

        last_day = rate_by(OrderTerms.objects.get(order_id=order_id).completed_at)
        texts = [
            sent.text
            for sent in fake_sms.OUTBOX
            if sent.phone == "+639171110001" and "Rate it by" in sent.text
        ]
        self.assertEqual(
            texts,
            [
                f"FTH Order {order_id}: how did 10kg V3 tomato go? Rate it by "
                f"{last_day:%m/%d}: reply RATE {order_id} 5 (1-5 stars). Ratings "
                "help everyone on Farm to Home."
            ],
        )


class StaffSeeRatingsTests(RatingsTestBase):
    def staff_client(self):
        from django.test import Client

        from dashboard.test_needs_attention import staff_user

        client = Client()
        client.force_login(
            staff_user("ratings_staff", "farmers.manage_dashboard_records")
        )
        return client

    def test_staff_see_every_rating_of_a_mover_with_its_driver_and_vehicle(self):
        from django.urls import reverse

        order_id = self.completed_by_mover()
        self.rate(
            self.buyer_api, BUYER_API, order_id, "mover", stars=2, comment="Rough ride"
        )
        self.rate(self.farmer_api, FARMER_API, order_id, "mover", stars=5)
        self.rate(self.haul_api, MOVER_API, order_id, "farmer", stars=5)

        page = self.staff_client().get(reverse("movers:detail", args=[self.haul.pk]))

        self.assertEqual(page.status_code, 200)
        html = page.content.decode()
        self.assertIn("Ratings", html)
        self.assertIn("Rough ride", html)
        self.assertIn("Waiting for Staff approval", html)
        self.assertIn("Hidden until", html)
        self.assertIn("Dan", html)
        self.assertIn("TRK 321", html)
        self.assertIn(f"Order #{order_id}", html)

    def test_staff_see_a_buyers_and_a_farmers_ratings(self):
        from django.urls import reverse

        from businesses.models import BulkBuyer

        order_id = self.completed_pickup()
        self.rate(self.buyer_api, BUYER_API, order_id, "farmer", stars=4)
        self.rate(self.farmer_api, FARMER_API, order_id, "buyer", stars=3)
        client = self.staff_client()
        business = BulkBuyer.objects.get(user=self.buyer)

        buyer_page = client.get(reverse("businesses:detail", args=[business.pk]))
        farmer_page = client.get(reverse("farmers:detail", args=[self.farmer.pk]))

        self.assertIn("3 stars", buyer_page.content.decode())
        self.assertIn("4 stars", farmer_page.content.decode())
        self.assertIn("V3 tomato", farmer_page.content.decode())
