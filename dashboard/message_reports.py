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

logger = logging.getLogger(__name__)


@never_cache
@require_GET
@dashboard_permission_required("farmers.view_dashboard_reports")
def reports(request):
    page = Paginator(
        MessageReport.objects.select_related("reporter").order_by("-id"), 50
    ).get_page(request.GET.get("page"))
    return render(
        request,
        "dashboard/message_reports.html",
        {
            "reports": page,
            "page": page,
            "frame": staff_frame(request.user, "message_reports"),
            "section": "reports",
        },
    )


@never_cache
@require_GET
@dashboard_permission_required("farmers.view_dashboard_reports")
def detail(request, report_id):
    report = get_object_or_404(
        MessageReport.objects.select_related("reporter", "conversation"), pk=report_id
    )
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
            "messages": page,
            "page": page,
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
