from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase

from dashboard import message_reports


class MessageReportPermissionTests(SimpleTestCase):
    def request(self):
        request = RequestFactory().get("/dashboard/message-reports/")
        request.user = SimpleNamespace(
            is_authenticated=True, is_active=True, is_staff=True
        )
        return request

    @patch("dashboard.permissions.has_dashboard_permission", return_value=False)
    def test_staff_without_reports_access_cannot_view_reports(self, permission):
        with self.assertRaises(PermissionDenied):
            message_reports.reports(self.request())

    @patch("dashboard.message_reports.render", return_value=HttpResponse("ok"))
    @patch("dashboard.message_reports.dashboard_navigation", return_value=[])
    @patch("dashboard.message_reports.log_staff_audit_change")
    @patch("dashboard.message_reports.get_object_or_404")
    @patch("dashboard.permissions.has_dashboard_permission", return_value=True)
    def test_opening_report_is_audited(
        self, permission, get_report, audit, navigation, render
    ):
        messages = Mock()
        messages.select_related.return_value.prefetch_related.return_value = []
        reporter = object()
        report = SimpleNamespace(
            pk=11, reporter=reporter, conversation=SimpleNamespace(messages=messages)
        )
        get_report.return_value = report
        request = self.request()
        response = message_reports.detail(request, 11)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(audit.call_args.kwargs["target_id"], 11)
        self.assertEqual(audit.call_args.kwargs["action_type"], "MESSAGE_REPORT_VIEWED")
        self.assertIs(audit.call_args.kwargs["staff_user"], request.user)
