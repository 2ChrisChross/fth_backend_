"""``{% load staff_timeline %}{% account_timeline user %}``: an Account's
timeline (capstone ticket 47, dashboard/timeline.py), drawn only for Staff
who may read the audit log."""

from django import template

from dashboard.timeline import account_timeline as timeline

register = template.Library()


@register.inclusion_tag("dashboard/_account_timeline.html", takes_context=True)
def account_timeline(context, user):
    request = context.get("request")
    viewer = getattr(request, "user", None)
    return {"timeline": timeline(viewer, user) if viewer else None}
