from functools import wraps

from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied


def has_dashboard_permission(user, permission):
    """Deny by default: superusers have every permission; other active Staff
    only what their groups (or permissions granted directly) give them."""
    if not user.is_authenticated or not user.is_active or not user.is_staff:
        return False
    if user.is_superuser:
        return True
    permissions = (permission,) if isinstance(permission, str) else permission
    return any(user.has_perm(required) for required in permissions)


def dashboard_permission_required(permission):
    def decorate(view):
        @staff_member_required(login_url="dashboard_login")
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not has_dashboard_permission(request.user, permission):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapped

    return decorate
