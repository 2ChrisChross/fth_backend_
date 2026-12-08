"""Notification inbox endpoints, mounted under each role's API by
notification_patterns(authentication): /api/<role>/notifications/…"""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Notification
from .pagination import paginated_response


def notification_data(notification):
    return {
        "notification_id": notification.pk,
        "kind": notification.kind,
        "title": notification.title,
        "body": notification.body,
        "data": notification.data,
        "created_at": notification.created_at,
        "read_at": notification.read_at,
    }


class NotificationView(APIView):
    permission_classes = [IsAuthenticated]

    def inbox(self, request):
        return Notification.objects.filter(user=request.user)


class NotificationsView(NotificationView):
    """GET: newest first. ``?unread=1`` for unread only. Supports ?limit/offset."""

    def get(self, request):
        notifications = self.inbox(request)
        if request.query_params.get("unread") in ("1", "true"):
            notifications = notifications.filter(read_at__isnull=True)
        return paginated_response(
            request,
            notifications,
            lambda page: [notification_data(item) for item in page],
        )


class UnreadCountView(NotificationView):
    def get(self, request):
        return Response(
            {"unread": self.inbox(request).filter(read_at__isnull=True).count()}
        )


class ReadView(NotificationView):
    def post(self, request, notification_id):
        with transaction.atomic():
            notification = get_object_or_404(
                self.inbox(request).select_for_update(), pk=notification_id
            )
            if notification.read_at is None:
                notification.read_at = timezone.now()
                notification.save(update_fields=["read_at"])
        return Response(notification_data(notification))


class ReadAllView(NotificationView):
    def post(self, request):
        updated = (
            self.inbox(request)
            .filter(read_at__isnull=True)
            .update(read_at=timezone.now())
        )
        return Response({"marked_read": updated})


def notification_patterns(authentication):
    kwargs = {"authentication_classes": [authentication]}
    return [
        path(
            "notifications/",
            NotificationsView.as_view(**kwargs),
            name="notifications",
        ),
        path(
            "notifications/unread-count/",
            UnreadCountView.as_view(**kwargs),
            name="notifications_unread_count",
        ),
        path(
            "notifications/read-all/",
            ReadAllView.as_view(**kwargs),
            name="notifications_read_all",
        ),
        path(
            "notifications/<int:notification_id>/read/",
            ReadView.as_view(**kwargs),
            name="notification_read",
        ),
    ]
