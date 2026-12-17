import logging

from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from farmers import r2
from shared.audit import log_staff_audit_change
from shared.models import MessageImage, MessageReport

from .frame import staff_frame
from .permissions import dashboard_permission_required
from .services import full_name

logger = logging.getLogger(__name__)


def _name_people(report):
    """Name the reporter and the other person in the reported conversation."""
    conversation = report.conversation
    reporter = getattr(report, "reporter", None)
    report.reporter_name = full_name(reporter, "A deleted Account")
    first = getattr(conversation, "first", None)
    other = getattr(conversation, "second", None)
    if first is not None and first != reporter:
        other = first
    report.reported = other
    report.reported_name = full_name(other, "A deleted Account")


@never_cache
@require_GET
@dashboard_permission_required("farmers.view_dashboard_reports")
def reports(request):
    page = Paginator(
        MessageReport.objects.select_related(
            "reporter", "conversation__first", "conversation__second"
        ).order_by("-id"),
        50,
    ).get_page(request.GET.get("page"))
    for report in page:
        _name_people(report)
    return render(
        request,
        "dashboard/message_reports.html",
        {
            "reports": page,
            "page": page,
            "page_obj": page,
            "frame": staff_frame(request.user, "message_reports"),
            "section": "reports",
        },
    )


@never_cache
@require_GET
@dashboard_permission_required("farmers.view_dashboard_reports")
def detail(request, report_id):
    report = get_object_or_404(
        MessageReport.objects.select_related(
            "reporter", "conversation__first", "conversation__second"
        ),
        pk=report_id,
    )
    _name_people(report)
    log_staff_audit_change(
        staff_user=request.user,
        user=report.reporter,
        action_type="MESSAGE_REPORT_VIEWED",
        target_table="MESSAGE_REPORTS",
        target_id=report.pk,
        request=request,
    )
    page = Paginator(
        report.conversation.messages.select_related("sender").prefetch_related(
            "images"
        ),
        100,
    ).get_page(request.GET.get("page"))
    return render(
        request,
        "dashboard/message_report_detail.html",
        {
            "report": report,
            # Not "messages": base.html prints Django's flash messages from
            # that name (ticket 15).
            "conversation_messages": page,
            "page": page,
            "page_obj": page,
            "frame": staff_frame(request.user, "message_reports"),
            "section": "reports",
        },
    )


@never_cache
@require_GET
@dashboard_permission_required("farmers.view_dashboard_reports")
def image(request, report_id, image_id):
    report = get_object_or_404(MessageReport, pk=report_id)
    attachment = get_object_or_404(
        MessageImage, pk=image_id, message__conversation=report.conversation
    )
    try:
        url = r2.presigned_view_url(attachment.storage_key)
    except r2.R2NotConfigured:
        logger.exception("Message storage is not configured")
        return HttpResponse("Image storage is unavailable.", status=503)
    log_staff_audit_change(
        staff_user=request.user,
        user=report.reporter,
        action_type="MESSAGE_REPORT_IMAGE_VIEWED",
        target_table="MESSAGE_REPORTS",
        target_id=report.pk,
        request=request,
    )
    return redirect(url)
