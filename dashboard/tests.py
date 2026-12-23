import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.template.loader import get_template
from django.test import Client, RequestFactory, SimpleTestCase, override_settings
from django.urls import Resolver404, resolve, reverse

from .farmer_views import (
    farmer_detail,
)
from .forms import DashboardAuthenticationForm
from .frame import staff_frame
from .permissions import has_dashboard_permission
from .services import (
    audit_log_reason,
    build_dashboard_rows,
    database_ready_for_dashboard,
    farmer_users,
)
from .views import dashboard_users, farmer_code_requests, farmer_delete
from .workflows import DashboardWorkflowValidationError, update_dashboard_status


class DashboardStaticFilesTests(SimpleTestCase):
    def test_collected_dashboard_scripts_are_served_with_debug_disabled(self):
        with (
            TemporaryDirectory() as static_root,
            override_settings(
                STATIC_ROOT=static_root, DEBUG=False, ALLOWED_HOSTS=["testserver"]
            ),
        ):
            call_command("collectstatic", interactive=False, verbosity=0)
            client = Client()
            for name in ("columns.js", "filters.js"):
                url = staticfiles_storage.url(f"dashboard/{name}")
                response = client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertIn("javascript", response["Content-Type"])
                self.assertTrue(b"".join(response.streaming_content))
                self.assertIn("max-age=", response["Cache-Control"])


class FarmerUsersScopeTests(SimpleTestCase):
    @patch("dashboard.services.User.objects.filter")
    @patch("dashboard.services.resolve_enum_order_id", return_value=1)
    def test_farmer_users_filters_by_farmer_role(self, _resolve, mock_filter):
        farmer_users()
        # A deleted Farmer is not one Staff work with (soft deletes ticket 01).
        mock_filter.assert_called_once_with(role=1, deleted_at__isnull=True)

    @patch("dashboard.services.resolve_enum_order_id", return_value=None)
    def test_farmer_users_is_empty_when_role_not_configured(self, _resolve):
        with patch("dashboard.services.User.objects.none") as mock_none:
            farmer_users()
        mock_none.assert_called_once_with()


class DashboardSidebarTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        queues = patch("dashboard.frame.queues", return_value=[])
        queues.start()
        self.addCleanup(queues.stop)

    def staff_request(self, path, data=None):
        request = self.factory.get(path, data)
        request.user = SimpleNamespace(
            is_authenticated=True,
            is_active=True,
            is_staff=True,
            is_superuser=True,
            groups=MagicMock(),
            has_perm=MagicMock(return_value=False),
        )
        return request

    @patch("dashboard.views.database_ready_for_dashboard", return_value=False)
    def test_dashboard_home_opens_reports_first_for_staff(self, mock_db):
        response = dashboard_users(self.staff_request("/dashboard/"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reports")
        self.assertContains(response, "Farmers")

    def test_farmer_optional_columns_are_hidden_by_default(self):
        rendered = get_template("dashboard/records.html").render(
            {
                "section": "farmers",
                "section_title": "Farmers",
                "sections": [],
                "rows": [
                    SimpleNamespace(
                        id=12,
                        name="Juan Dela Cruz",
                        entity=SimpleNamespace(user_id=12),
                        created_at=None,
                        status_label="Pending",
                    )
                ],
                "query": "",
                "sort_field": "last_name",
                "sort_dir": "asc",
                "status_filter": "all",
                "dashboard_url": "/dashboard/farmers/",
            }
        )

        for key in ("name", "phone", "location", "account", "created"):
            self.assertIn(f'<th data-column="{key}">', rendered)
        for key in ("farm_size",):
            self.assertIn(f'<th data-column="{key}" hidden>', rendered)
            self.assertIn(f'<td data-column="{key}" hidden>', rendered)
        self.assertNotIn("Farm size</option>", rendered)

    def test_text_filter_forms_keep_a_search_button(self):
        records = get_template("dashboard/records.html").render(
            {
                "section": "farmers",
                "section_title": "Farmers",
                "sections": [],
                "status_filter": "all",
                "sort_field": "last_name",
                "sort_dir": "asc",
                "dashboard_url": "/dashboard/farmers/",
            }
        )
        farms = get_template("dashboard/farmer_detail.html").render(
            {
                "sections": [],
                "farmer": SimpleNamespace(username="farmer", user_id=1),
                "active_view": "farms",
            }
        )
        for html in (records, farms):
            self.assertIn('type="submit">Search</button>', html)
            self.assertNotIn('type="submit">Filter</button>', html)
            self.assertNotIn('type="submit">Apply Filters</button>', html)

    def test_column_customization_is_available_for_empty_record_lists(self):
        for section in ("farmers", "movers", "businesses"):
            with self.subTest(section=section):
                rendered = get_template("dashboard/records.html").render(
                    {
                        "section": section,
                        "section_title": {"businesses": "Buyers"}.get(
                            section, section.title()
                        ),
                        "sections": [],
                        "rows": [],
                        "status_filter": "all",
                        "sort_field": "last_name",
                        "sort_dir": "asc",
                    }
                )
                self.assertIn(f'data-column-table="{section}"', rendered)
                self.assertIn("data-column-menu-button", rendered)
                self.assertIn("match your search.", rendered)

    @patch("dashboard.services.connection.introspection.table_names")
    def test_dashboard_database_readiness_uses_current_model_table_names(
        self, table_names
    ):
        table_names.return_value = [
            "USERS",
            "PHONE_NUMBERS",
            "FARMS",
            "FARMER_CODE_REQUESTS",
            "ADDRESSES",
            "ELECTRONIC_DOCUMENTS",
            "VEHICLES",
            "BULK_BUYERS",
            "AUDIT_LOGS",
        ]

        self.assertTrue(database_ready_for_dashboard())

    @patch("dashboard.farmer_views.database_ready_for_dashboard", return_value=False)
    def test_farmer_detail_view_renders_database_unavailable_state(self, mock_db):
        response = farmer_detail(self.staff_request("/dashboard/farmers/12/"), 12)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Farmer Information")
        self.assertContains(response, "farmer and farm tables are not available yet")

    @patch("dashboard.views.database_ready_for_dashboard", return_value=False)
    def test_audit_logs_link_targets_audit_section_from_each_entity_tab(self, mock_db):
        for section in ("farmers", "movers", "businesses"):
            with self.subTest(section=section):
                response = dashboard_users(
                    self.staff_request("/dashboard/"), section_override=section
                )
                self.assertContains(
                    response, 'href="/dashboard/audit-logs/" data-menu-key="audit_logs"'
                )

    @patch("dashboard.views.database_ready_for_dashboard", return_value=False)
    def test_legacy_audit_logs_url_redirects_to_its_own_route(self, mock_db):
        response = dashboard_users(
            self.staff_request("/dashboard/", {"section": "audit_logs"})
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/dashboard/audit-logs/")

    def test_anonymous_dashboard_access_redirects_to_dedicated_login(self):
        for path in (
            "/dashboard/",
            "/dashboard/reports/",
            "/dashboard/audit-logs/",
            "/dashboard/farmer-code-requests/",
            "/dashboard/farmer-code-requests/1/",
            "/dashboard/farmers/",
            "/dashboard/farmers/12/",
            "/dashboard/businesses/",
            "/dashboard/movers/",
            "/dashboard/farmers/delete/1/",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertRedirects(
                    response,
                    f"/dashboard/login/?next={path}",
                    fetch_redirect_response=False,
                )

    def test_dashboard_login_page_uses_django_authentication_form(self):
        response = self.client.get("/dashboard/login/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password"')

    def test_staff_can_show_the_password_as_in_the_other_portals(self):
        # Ticket 18: the same show-password button as the three portals.
        html = self.client.get("/dashboard/login/").content.decode()
        toggle = re.search(r"<button[^>]*data-fth-reveal[^>]*>", html)
        self.assertIsNotNone(toggle)
        self.assertIn('aria-label="Show password"', toggle.group(0))
        self.assertIn('id="id_password"', html)
        self.assertIn("shared/account.js", html)
        self.assertIn("shared/account.css", html)

    def test_the_staff_menu_shows_only_the_pages_a_role_opens(self):
        user = self.staff_request("/dashboard/").user
        user.is_superuser = False
        user.has_perm.side_effect = lambda permission: (
            permission
            in {
                "farmers.view_dashboard_reports",
                "farmers.view_dashboard_audit_logs",
            }
        )
        # No queue is counted (a SimpleTestCase refuses database queries).
        frame = staff_frame(user, "reports")
        self.assertEqual(
            [item.key for item in frame.items],
            ["home", "reports", "message_reports", "audit_logs"],
        )
        self.assertEqual({item.group for item in frame.items}, {"", "Reports"})
        self.assertEqual(frame.items[0].count, 0)

    def test_dashboard_templates_compile(self):
        for template_name in (
            "dashboard/login.html",
            "dashboard/records.html",
            "dashboard/reports.html",
            "dashboard/verification_requests.html",
            "dashboard/farmer_code_request_detail.html",
            "dashboard/farmer_detail.html",
            "dashboard/_document_requests.html",
        ):
            with self.subTest(template=template_name):
                get_template(template_name)

    def test_the_farmer_code_request_list_opens_the_one_queue(self):
        response = farmer_code_requests(
            self.staff_request("/dashboard/farmer-code-requests/")
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/dashboard/verification-requests/?type=farmers")

    def test_dashboard_login_rejects_non_staff_accounts(self):
        form = DashboardAuthenticationForm()
        non_staff_user = SimpleNamespace(is_active=True, is_staff=False)

        with self.assertRaises(ValidationError):
            form.confirm_login_allowed(non_staff_user)

    def test_dashboard_pages_include_post_logout_form(self):
        for path, view in (("/dashboard/", dashboard_users),):
            with (
                self.subTest(path=path),
                patch(
                    "dashboard.views.database_ready_for_dashboard", return_value=False
                ),
            ):
                response = view(self.staff_request(path))
                self.assertContains(response, 'method="post"')
                self.assertContains(response, 'action="/dashboard/logout/"')

    @patch("dashboard.views.farmer_users")
    def test_farmer_status_cannot_be_changed_through_generic_records_post(
        self, filter_users
    ):
        request = self.factory.post(
            "/dashboard/farmers/",
            {"section": "farmers", "target_id": "12", "stage": "1"},
        )
        request.user = self.staff_request("/dashboard/").user

        with self.assertRaises(PermissionDenied):
            dashboard_users(request, section_override="farmers")
        filter_users.assert_not_called()

    def test_dashboard_has_no_create_or_edit_routes(self):
        for path in (
            "/dashboard/create/",
            "/dashboard/create/businesses/",
            "/dashboard/edit/1/",
            "/dashboard/farmers/create/",
            "/dashboard/farmers/edit/1/",
            "/dashboard/businesses/create/",
            "/dashboard/movers/create/",
        ):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve(path)

    def test_farmer_delete_route_only_accepts_post(self):
        request = self.staff_request("/dashboard/farmers/delete/12/")

        response = farmer_delete(request, 12)

        self.assertEqual(response.status_code, 405)

    @patch("dashboard.farmer_views.database_ready_for_dashboard", return_value=True)
    @patch("dashboard.farmer_views.log_staff_audit_change")
    @patch("dashboard.farmer_views.transaction.atomic")
    @patch("dashboard.farmer_views.get_object_or_404")
    @patch("dashboard.farmer_views.farmer_users")
    def test_farmer_delete_post_marks_only_farmer_scoped_user_deleted(
        self, scoped_users, get_404, atomic, audit, mock_db
    ):
        user = MagicMock()
        user.phone_numbers.order_by.return_value.first.return_value = None
        farms = user.farms.select_related.return_value.order_by.return_value
        farms.first.return_value = None
        scoped_users.return_value.select_for_update.return_value.get.return_value = user
        get_404.return_value.username = "ana_farms"
        # Capstone ticket 47: Staff type the username to delete.
        request = self.factory.post(
            "/dashboard/farmers/delete/12/", {"confirm_name": "ana_farms"}
        )
        request.user = self.staff_request("/dashboard/").user

        response = farmer_delete(request, 12)

        self.assertEqual(response.status_code, 302)
        # A soft delete (soft deletes ticket 01): marked, never erased.
        user.delete.assert_not_called()
        user.save.assert_called_once_with(update_fields=["deleted_at"])
        self.assertIsNotNone(user.deleted_at)


class AuditLogReasonTests(SimpleTestCase):
    def setUp(self):
        queues = patch("dashboard.frame.queues", return_value=[])
        queues.start()
        self.addCleanup(queues.stop)

    def test_reason_is_read_from_logged_values(self):
        log = SimpleNamespace(new_values='{"status": 2, "reason": "Documents unclear"}')

        self.assertEqual(audit_log_reason(log), "Documents unclear")

    def test_reason_is_blank_when_missing_or_unreadable(self):
        for value in (None, "", "{}", "not json", "[1, 2]"):
            with self.subTest(value=value):
                self.assertEqual(
                    audit_log_reason(SimpleNamespace(new_values=value)), ""
                )

    def test_audit_table_has_a_reason_column(self):
        rendered = get_template("dashboard/records.html").render(
            {
                "section": "audit_logs",
                "section_title": "Audit Logs",
                "sections": [],
                "rows": [
                    {
                        "name": "staff1",
                        "action": "CODE_REQUEST_REJECTED",
                        "target": "FARMER_CODE_REQUESTS",
                        "reason": "Documents unclear",
                        "created_at": None,
                    }
                ],
                "sort_dir": "desc",
                "status_filter": "all",
            }
        )

        self.assertIn("<th>Reason</th>", rendered)
        self.assertIn("Documents unclear", rendered)

    @patch("dashboard.views.render")
    @patch("dashboard.views.build_dashboard_rows", return_value=([], None))
    @patch("dashboard.views.database_ready_for_dashboard", return_value=True)
    def test_audit_logs_default_to_newest_first(self, _ready, build_rows, _render):
        request = RequestFactory().get("/dashboard/audit-logs/")
        request.user = SimpleNamespace(
            is_active=True,
            is_staff=True,
            is_superuser=True,
            is_authenticated=True,
            has_perm=lambda perm: True,
        )

        dashboard_users(request, section_override="audit_logs")

        self.assertEqual(build_rows.call_args.args[3], "desc")


class DashboardAppRouteTests(SimpleTestCase):
    def test_dashboard_and_admin_routes_stay_outside_api_prefix(self):
        self.assertEqual(reverse("dashboard_home"), "/dashboard/")
        self.assertEqual(reverse("farmers:detail", args=[12]), "/dashboard/farmers/12/")
        self.assertEqual(resolve("/admin/").url_name, "index")

        for path in ("/api/dashboard/", "/register/"):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve(path)


class DashboardRowBuilderTests(SimpleTestCase):
    def test_bulk_buyer_section_builds_bulk_buyer_rows(self):
        bulk_buyer = SimpleNamespace(
            business_id=7,
            business_name="Market",
            user=None,
            date_time_created=True,
            registration_number="REG-7",
            is_verified=1,
        )
        queryset = MagicMock()
        queryset.select_related.return_value = queryset
        queryset.annotate.return_value = queryset
        queryset.order_by.return_value = queryset
        queryset.__iter__.return_value = iter([bulk_buyer])

        # The Businesses Staff work with (soft deletes ticket 02).
        with patch("dashboard.services.buyer_businesses", return_value=queryset):
            rows = build_dashboard_rows("businesses", "")

        self.assertEqual(rows[0]["entity"], bulk_buyer)
        self.assertEqual(rows[0]["name"], "Market")
        self.assertEqual(rows[0]["registration_number"], "REG-7")

    def test_movers_section_builds_one_row_per_mover(self):
        vehicle = SimpleNamespace(
            plate_number="ABC123", truck_model="Truck", current_health_status=2
        )
        mover = SimpleNamespace(
            mover_id=3,
            mover_name="Hauling",
            user=None,
            active_vehicles=[vehicle],
            driver_count=2,
            dashboard_created_at=None,
        )
        queryset = MagicMock()
        for method in ("filter", "select_related", "annotate", "prefetch_related"):
            getattr(queryset, method).return_value = queryset
        queryset.order_by.return_value = queryset
        queryset.__iter__.return_value = iter([mover])

        with patch("dashboard.services.Mover.objects", queryset):
            rows = build_dashboard_rows("movers", "")

        self.assertEqual(rows[0]["name"], "Hauling")
        self.assertEqual(rows[0]["driver_count"], 2)
        self.assertEqual(
            [(row["plate"], row["condition"]) for row in rows[0]["vehicles"]],
            [("ABC123", "Maintenance")],
        )


class DashboardPermissionTests(SimpleTestCase):
    def test_superuser_has_all_dashboard_permissions(self):
        user = SimpleNamespace(
            is_authenticated=True,
            is_active=True,
            is_staff=True,
            is_superuser=True,
            groups=MagicMock(),
        )

        self.assertTrue(has_dashboard_permission(user, "farmers.issue_farmer_codes"))

    def test_ungrouped_staff_get_no_permission(self):
        # Deny by default (ops-safety ticket 02, owner's decision).
        groups = MagicMock()
        groups.exists.return_value = False
        user = SimpleNamespace(
            is_authenticated=True,
            is_active=True,
            is_staff=True,
            is_superuser=False,
            groups=groups,
            has_perm=MagicMock(return_value=False),
        )

        self.assertFalse(has_dashboard_permission(user, "farmers.issue_farmer_codes"))

    def test_grouped_staff_must_have_the_required_permission(self):
        groups = MagicMock()
        groups.exists.return_value = True
        user = SimpleNamespace(
            is_authenticated=True,
            is_active=True,
            is_staff=True,
            is_superuser=False,
            groups=groups,
            has_perm=MagicMock(return_value=False),
        )

        self.assertFalse(has_dashboard_permission(user, "farmers.issue_farmer_codes"))
        user.has_perm.assert_called_once_with("farmers.issue_farmer_codes")

    def test_auditor_navigation_contains_only_reports_and_audit_logs(self):
        groups = MagicMock()
        groups.exists.return_value = True
        permissions = {
            "farmers.view_dashboard_reports",
            "farmers.view_dashboard_audit_logs",
        }
        user = SimpleNamespace(
            is_authenticated=True,
            is_active=True,
            is_staff=True,
            is_superuser=False,
            groups=groups,
            has_perm=lambda permission: permission in permissions,
        )

        self.assertEqual(
            [item.key for item in staff_frame(user).items],
            ["home", "reports", "message_reports", "audit_logs"],
        )


class DashboardWorkflowTests(SimpleTestCase):
    @patch("dashboard.workflows.Vehicle.objects.select_for_update")
    def test_invalid_status_is_rejected_before_database_write(self, select_for_update):
        with self.assertRaises(DashboardWorkflowValidationError):
            update_dashboard_status("movers", 7, "9", None, None)

        select_for_update.assert_not_called()

    def test_businesses_have_no_status_workflow(self):
        # A Business is Verified with its Buyer's Account (ticket 02).
        with self.assertRaises(DashboardWorkflowValidationError):
            update_dashboard_status("businesses", 7, "1", None, None)


class DocumentRequestRouteTests(SimpleTestCase):
    def test_farmer_document_request_routes_resolve(self):
        from django.urls import resolve

        self.assertEqual(
            resolve("/api/farmers/document-requests/").url_name,
            "document_requests",
        )
        self.assertEqual(
            resolve("/api/farmers/document-requests/5/submit/").url_name,
            "submit_document_request",
        )
