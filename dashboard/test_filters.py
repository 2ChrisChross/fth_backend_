from datetime import datetime
from datetime import timezone as datetime_timezone
from decimal import Decimal
from html import unescape
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from businesses.models import BulkBuyer
from farmers.models import Crop, CropType, Farm, FarmerCodeRequest
from movers.models import Vehicle
from shared.models import (
    AccountCodeRequest,
    Address,
    AuditLog,
    Barangay,
    Municipality,
    PhoneNumber,
    Province,
    User,
)


class DashboardFilterTests(TestCase):
    def setUp(self):
        staff = get_user_model().objects.create_user(
            username="filter_staff", password="unused", is_staff=True
        )
        self.client.force_login(staff)
        self.farmer = User.objects.create(
            first_name="Filtered", last_name="Farmer", role=1, is_verified=1
        )
        self.address = Address.objects.create(
            province="Pampanga", municipality_city="Arayat", barangay="San Juan"
        )
        self.other_address = Address.objects.create(
            province="Bulacan", municipality_city="Malolos", barangay="San Juan"
        )
        self.rice = CropType.objects.create(crop_name="Rice")
        self.farm = Farm.objects.create(
            user=self.farmer, address=self.address, farm_size_hectares=2
        )
        Crop.objects.create(farm=self.farm, crop_type=self.rice)
        self.created = datetime(2024, 5, 10, 12, tzinfo=datetime_timezone.utc)
        AuditLog.objects.create(
            target_table="USERS",
            target_id=self.farmer.pk,
            action_type="CREATE",
            created_at=self.created,
        )

    def test_farmer_filters_match_one_active_farm_and_combine_with_dates_status(self):
        another = Farm.objects.create(
            user=self.farmer, address=self.other_address, farm_size_hectares=12
        )
        Crop.objects.create(farm=another, crop_type=self.rice)
        url = reverse("farmers:dashboard")
        params = {
            "province": "Pampanga",
            "municipality": "Arayat",
            "crop": str(self.rice.pk),
            "farm_size": "1_to_10",
            "status_filter": "verified",
            "date_from": "2024-05-10",
            "date_to": "2024-05-10",
        }
        response = self.client.get(url, params)
        self.assertEqual(
            [row["id"] for row in response.context["rows"]], [self.farmer.pk]
        )
        self.assertContains(response, '<option value="Pampanga" selected>')
        params["farm_size"] = "10_plus"
        self.assertEqual(self.client.get(url, params).context["rows"], [])
        self.farm.deleted_at = timezone.now()
        self.farm.save(update_fields=["deleted_at"])
        params["farm_size"] = "1_to_10"
        self.assertEqual(self.client.get(url, params).context["rows"], [])

    def test_farm_detail_filters_active_crop_and_location_without_duplicates(self):
        Crop.objects.create(farm=self.farm, crop_type=self.rice)
        archived_crop = Crop.objects.create(
            farm=self.farm,
            crop_type=CropType.objects.create(crop_name="Corn"),
            deleted_at=timezone.now(),
        )
        url = reverse("farmers:detail", args=[self.farmer.pk])
        response = self.client.get(
            url,
            {
                "view": "farms",
                "province": "Pampanga",
                "crop": str(self.rice.pk),
                "farm_size": "1_to_10",
            },
        )
        self.assertEqual(
            [farm.pk for farm in response.context["farms"]], [self.farm.pk]
        )
        response = self.client.get(
            url, {"view": "farms", "crop": str(archived_crop.crop_type_id)}
        )
        self.assertEqual(response.context["farms"], [])
        self.assertIsNotNone(archived_crop.deleted_at)

    def test_locality_seed_and_dependent_choices_include_legacy_addresses(self):
        self.assertEqual(Province.objects.count(), 7)
        self.assertEqual(Municipality.objects.count(), 130)
        self.assertEqual(Barangay.objects.count(), 3105)
        Address.objects.create(
            province="Legacy Province",
            municipality_city="Old Town",
            barangay="Old Ward",
        )
        url = reverse("businesses:dashboard")
        response = self.client.get(
            url, {"province": "Legacy Province", "municipality": "Old Town"}
        )
        self.assertEqual(response.status_code, 200)
        fields = response.context["filter_form"].fields
        self.assertIn(
            ("Legacy Province", "Legacy Province"), fields["province"].choices
        )
        self.assertIn(("Old Town", "Old Town"), fields["municipality"].choices)
        self.assertIn(("Old Ward", "Old Ward"), fields["barangay"].choices)
        self.assertNotIn(("Arayat", "Arayat"), fields["municipality"].choices)

        response = self.client.get(url, {"province": "Pampanga"})
        self.assertContains(response, "City of Angeles (independent city)")
        self.assertNotIn(
            ("Old Town", "Old Town"),
            response.context["filter_form"].fields["municipality"].choices,
        )
        self.assertEqual(
            self.client.get(
                url, {"province": "Pampanga", "municipality": "Old Town"}
            ).status_code,
            400,
        )

    def test_location_choices_match_exact_values_and_legacy_combinations(self):
        address = Address.objects.create(
            province="legacy province",
            municipality_city="Old Town",
            barangay="old ward",
        )
        Address.objects.create(
            province="Legacy Province",
            municipality_city="Old Town",
            barangay="Old Ward",
        )
        buyer = BulkBuyer.objects.create(business_name="Legacy", address=address)
        BulkBuyer.objects.create(
            business_name="Similar",
            address=Address.objects.create(
                province="Legacy Province",
                municipality_city="Old Town",
                barangay="Old Ward Extension",
            ),
        )
        response = self.client.get(
            reverse("businesses:dashboard"),
            {
                "province": "Legacy Province",
                "municipality": "Old Town",
                "barangay": "Old Ward",
            },
        )
        self.assertEqual([row["id"] for row in response.context["rows"]], [buyer.pk])
        self.assertEqual(
            self.client.get(
                reverse("businesses:dashboard"),
                {
                    "province": "Legacy Province",
                    "municipality": "Old Town",
                    "barangay": "Not a barangay",
                },
            ).status_code,
            400,
        )

    def test_crop_choices_use_database_ids_and_keep_duplicate_names_separate(self):
        other_rice = CropType.objects.create(crop_name="Rice")
        url = reverse("farmers:dashboard")
        response = self.client.get(url)
        choices = response.context["filter_form"].fields["crop"].choices
        self.assertIn((str(self.rice.pk), f"Rice (#{self.rice.pk})"), choices)
        self.assertIn((str(other_rice.pk), f"Rice (#{other_rice.pk})"), choices)
        self.assertEqual(
            self.client.get(url, {"crop": str(other_rice.pk)}).context["rows"], []
        )
        self.assertEqual(
            [
                row["id"]
                for row in self.client.get(url, {"crop": str(self.rice.pk)}).context[
                    "rows"
                ]
            ],
            [self.farmer.pk],
        )
        self.assertEqual(self.client.get(url, {"crop": "not-a-crop"}).status_code, 400)

    def test_farm_pagination_preserves_location_and_crop(self):
        Farm.objects.bulk_create(
            [Farm(user=self.farmer, address=self.address) for _ in range(20)]
        )
        response = self.client.get(
            reverse("farmers:detail", args=[self.farmer.pk]),
            {
                "view": "farms",
                "province": "Pampanga",
                "farm_status": "active",
            },
        )
        self.assertEqual(response.context["page_obj"].paginator.count, 21)
        self.assertIn(
            "province=Pampanga&amp;farm_status=active&amp;page=2",
            response.content.decode(),
        )

    def test_buyers_and_vehicles_combine_filters_and_keep_them_after_status_action(
        self,
    ):
        buyer = BulkBuyer.objects.create(
            business_name="Buyer",
            address=self.address,
            date_time_created=self.created,
        )
        BulkBuyer.objects.create(
            business_name="Other",
            address=self.other_address,
            date_time_created=self.created,
        )
        buyer_url = reverse("businesses:dashboard")
        query = "?province=Pampanga&date_from=2024-05-10&status_filter=pending&page=1"
        response = self.client.get(buyer_url + query)
        self.assertEqual([row["id"] for row in response.context["rows"]], [buyer.pk])
        # A Business has no status of its own: it is Verified with its Account.
        response = self.client.post(
            buyer_url + query,
            {"section": "businesses", "target_id": buyer.pk, "stage": "1"},
        )
        self.assertEqual(response.status_code, 403)
        vehicle = Vehicle.objects.create(
            plate_number="MATCH",
            body_type=1,
            is_refrigerated=1,
            max_weight_capacity_kg=1000,
        )
        Vehicle.objects.create(
            plate_number="OTHER",
            body_type=1,
            is_refrigerated=0,
            max_weight_capacity_kg=1000,
        )
        AuditLog.objects.create(
            target_table="VEHICLES",
            target_id=vehicle.pk,
            action_type="CREATE",
            created_at=self.created,
        )
        response = self.client.get(
            reverse("movers:dashboard"),
            {
                "body_type": "1",
                "refrigerated": "1",
                "min_capacity": "1000",
                "max_capacity": "1000",
                "date_to": "2024-05-10",
            },
        )
        self.assertEqual([row["id"] for row in response.context["rows"]], [vehicle.pk])

    def test_optional_column_values_appear_for_each_record_type(self):
        PhoneNumber.objects.create(user=self.farmer, mobile_number="09123456789")
        farmer = self.client.get(reverse("farmers:dashboard"))
        self.assertContains(farmer, 'data-column="phone" hidden>09123456789')
        self.assertContains(farmer, 'data-column="farm_size" hidden>2.00')
        self.assertContains(
            farmer, 'data-column="location" hidden>San Juan, Arayat, Pampanga'
        )

        Vehicle.objects.create(
            plate_number="CAPACITY",
            # Capacities must be positive (vehicle_weight_capacity_positive).
            max_weight_capacity_kg=Decimal("0.50"),
            max_volume_capacity_m3=5,
            is_refrigerated=1,
        )
        movers = self.client.get(reverse("movers:dashboard"))
        self.assertContains(movers, 'data-column="weight" hidden>0.50')
        self.assertContains(movers, 'data-column="volume" hidden>5.00')
        self.assertContains(movers, 'data-column="refrigerated" hidden>Yes')

        BulkBuyer.objects.create(business_name="Buyer", address=self.address)
        buyers = self.client.get(reverse("businesses:dashboard"))
        self.assertContains(
            buyers, 'data-column="address" hidden>San Juan, Arayat, Pampanga'
        )

    def test_audit_filters_and_pagination_preserve_query(self):
        for _ in range(2):
            AuditLog.objects.create(
                action_type="UPDATE_STATUS",
                target_table="BULK_BUYERS",
                created_at=self.created,
            )
        with patch("dashboard.views.DASHBOARD_PAGE_SIZE", 1):
            response = self.client.get(
                reverse("dashboard_audit_logs"),
                {
                    "action_type": "update",
                    "target_type": "buyers",
                    "date_from": "2024-05-10",
                    "date_to": "2024-05-10",
                },
            )
        self.assertEqual(response.context["page_obj"].paginator.count, 2)
        self.assertContains(response, "action_type=update")
        self.assertContains(response, "target_type=buyers")
        self.assertContains(response, "page=2")

    def test_invalid_ranges_and_choices_are_visible(self):
        for route, params in (
            ("farmers:dashboard", {"date_from": "2024-06-01", "date_to": "2024-05-01"}),
            ("movers:dashboard", {"min_capacity": "10", "max_capacity": "5"}),
            ("movers:dashboard", {"body_type": "not-a-type"}),
        ):
            with self.subTest(route=route, params=params):
                response = self.client.get(reverse(route), params)
                self.assertEqual(response.status_code, 400)
                self.assertContains(
                    response, "Correct the filter errors", status_code=400
                )

    def test_pending_includes_unknown_status_and_rejected_labels_are_correct(self):
        unknown = User.objects.create(first_name="Unknown", role=1, is_verified=None)
        rejected = User.objects.create(first_name="Rejected", role=1, is_verified=2)
        buyer = BulkBuyer.objects.create(
            business_name="Unknown buyer",
            user=User.objects.create(first_name="Unknown owner", is_verified=None),
        )
        rejected_buyer = BulkBuyer.objects.create(
            business_name="Rejected buyer",
            user=User.objects.create(first_name="Rejected owner", is_verified=2),
        )
        vehicle = Vehicle.objects.create(
            plate_number="UNKNOWN", current_health_status=None
        )
        for route, expected in (
            ("farmers:dashboard", unknown.pk),
            ("businesses:dashboard", buyer.pk),
            ("movers:dashboard", vehicle.pk),
        ):
            response = self.client.get(reverse(route), {"status_filter": "pending"})
            self.assertIn(expected, [row["id"] for row in response.context["rows"]])
        for route, expected in (
            ("farmers:dashboard", rejected.pk),
            ("businesses:dashboard", rejected_buyer.pk),
        ):
            response = self.client.get(reverse(route), {"status_filter": "rejected"})
            self.assertEqual(
                [(row["id"], row["status_label"]) for row in response.context["rows"]],
                [(expected, "Rejected")],
            )

    def test_verification_purpose_dates_and_action_return_preserve_filters(self):
        recovery = FarmerCodeRequest.objects.create(
            user=self.farmer, purpose=FarmerCodeRequest.Purpose.RECOVERY
        )
        buyer = AccountCodeRequest.objects.create(user=self.farmer, kind="businesses")
        url = reverse("dashboard_verification_requests")
        today = timezone.localdate().isoformat()
        params = {"purpose": "recovery", "date_from": today, "date_to": today}
        response = self.client.get(url, params)
        self.assertEqual(
            [item.pk for item in response.context["code_requests"]], [recovery.pk]
        )
        self.assertContains(response, "purpose=recovery")
        query = "?queue=unified&purpose=recovery&date_from=" + today + "&page=1"
        response = self.client.post(
            reverse("dashboard_code_requests") + query,
            {"request_id": recovery.pk, "action": "approve"},
        )
        self.assertEqual(
            parse_qs(urlsplit(response.url).query)["purpose"], ["recovery"]
        )
        response = self.client.get(url, {"purpose": "verification"})
        self.assertEqual(
            [(item.queue_kind, item.pk) for item in response.context["code_requests"]],
            [("businesses", buyer.pk)],
        )
        self.assertEqual(self.client.get(url, {"purpose": "invalid"}).status_code, 400)

    def test_verification_pagination_and_form_action_preserve_filters(self):
        for _ in range(2):
            # Approved, so the queue offers Issue code on each row.
            FarmerCodeRequest.objects.create(
                user=self.farmer,
                purpose=FarmerCodeRequest.Purpose.RECOVERY,
                status=FarmerCodeRequest.Status.APPROVED,
            )
        today = timezone.localdate().isoformat()
        with patch("dashboard.verification_views.DASHBOARD_PAGE_SIZE", 1):
            response = self.client.get(
                reverse("dashboard_verification_requests"),
                {
                    "type": "farmers",
                    "status": "approved",
                    "purpose": "recovery",
                    "date_from": today,
                },
            )
        html = unescape(response.content.decode())
        self.assertEqual(response.context["page_obj"].paginator.count, 2)
        query = f"status=approved&purpose=recovery&date_from={today}"
        self.assertIn(f"{query}&page=2", html)
        self.assertIn(f"{query}&page=1&queue=unified", html)
        self.assertIn(reverse("dashboard_code_requests") + "?", html)
