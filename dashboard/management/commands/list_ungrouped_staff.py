"""List active Staff with no group and no permission of their own.

Staff access is deny by default (ops-safety ticket 02): such an account can
sign in but opens no dashboard page. Run this before deploying the change and
put each listed account in a group (Django admin, user -> Groups).
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


def ungrouped_staff():
    return (
        get_user_model()
        .objects.filter(
            is_active=True,
            is_staff=True,
            is_superuser=False,
            groups__isnull=True,
            user_permissions__isnull=True,
        )
        .order_by("username")
    )


class Command(BaseCommand):
    help = (
        "List active Staff accounts with no group and no direct permission: "
        "they have no dashboard access until given a group."
    )

    def handle(self, *args, **options):
        accounts = list(ungrouped_staff())
        if not accounts:
            self.stdout.write("No active Staff account is without a group.")
            return
        self.stdout.write(
            f"{len(accounts)} active Staff without a group or permission "
            "(no dashboard access; put each in a group):"
        )
        for user in accounts:
            last = user.last_login.date().isoformat() if user.last_login else "never"
            self.stdout.write(
                f"  {user.username}\t{user.email or '-'}\tlast sign-in {last}"
            )
