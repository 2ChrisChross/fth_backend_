# Performance ticket 06: two indexes, built without blocking writes.
#
# CREATE INDEX CONCURRENTLY lets CONVERSATION_MESSAGES and NOTIFICATIONS keep
# taking INSERTs while each index is built (a plain CREATE INDEX would hold a
# write lock for the whole build, during Render's pre-deploy migrate). It
# cannot run inside a transaction, hence atomic = False.
#
# If a build fails halfway, PostgreSQL leaves an INVALID index of that name
# and the next migrate stops at "already exists". Drop it, then deploy again:
#   DROP INDEX CONCURRENTLY IF EXISTS conversation_thread_idx;
#   DROP INDEX CONCURRENTLY IF EXISTS notification_newest_idx;
# Undo: python manage.py migrate api 0032 (drops both, also concurrently).

from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("api", "0032_user_verification_code_copy"),
    ]

    operations = [
        AddIndexConcurrently(
            model_name="conversationmessage",
            index=models.Index(
                fields=["conversation", "id"], name="conversation_thread_idx"
            ),
        ),
        AddIndexConcurrently(
            model_name="notification",
            index=models.Index(
                fields=["user", "-created_at", "-notification_id"],
                name="notification_newest_idx",
            ),
        ),
    ]
