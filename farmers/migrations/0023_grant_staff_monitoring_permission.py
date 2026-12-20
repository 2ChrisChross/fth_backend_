from django.db import migrations

GROUP_NAMES = ("Auditor", "Support editor")
CODENAME = "view_marketplace_monitoring"
NAME = "Can view every Listing and the Consolidation Groups"


def grant_monitoring_permission(apps, schema_editor):
    """Capstone ticket 14: the read-only monitoring pages, for the Auditor and
    Support editor groups."""
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    database = schema_editor.connection.alias
    content_type, _ = ContentType.objects.using(database).get_or_create(
        app_label="farmers",
        model="marketplacelisting",
    )
    permission, _ = Permission.objects.using(database).get_or_create(
        content_type=content_type,
        codename=CODENAME,
        defaults={"name": NAME},
    )
    for group in Group.objects.using(database).filter(name__in=GROUP_NAMES):
        group.permissions.add(permission)


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("farmers", "0022_staff_monitoring_permission"),
    ]

    operations = [
        migrations.RunPython(grant_monitoring_permission, migrations.RunPython.noop),
    ]
