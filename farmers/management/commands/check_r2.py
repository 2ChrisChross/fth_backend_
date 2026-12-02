import urllib.request

from django.core.management.base import BaseCommand, CommandError

from farmers import r2


class Command(BaseCommand):
    help = (
        "Verify R2 end to end: presigned upload, server-side verification, "
        "presigned view, then delete."
    )

    def handle(self, *args, **options):
        data = b"\x89PNG\r\n\x1a\n" + b"fth-check"
        key = None
        try:
            slot = r2.create_upload_slot("check", "image/png", len(data))
            key = r2.read_upload_token(slot["upload_token"])["key"]
            put = urllib.request.Request(
                slot["upload_url"],
                data=data,
                method="PUT",
                headers=slot["upload_headers"],
            )
            urllib.request.urlopen(put, timeout=30).close()
            r2.verify_upload(r2.read_upload_token(slot["upload_token"]))
            with urllib.request.urlopen(
                r2.presigned_view_url(key), timeout=30
            ) as response:
                body = response.read()
            if body != data:
                raise CommandError("Downloaded content did not match.")
        except r2.R2NotConfigured as exc:
            raise CommandError(str(exc)) from exc
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError(f"R2 check failed: {type(exc).__name__}: {exc}") from exc
        finally:
            if key:
                try:
                    r2.delete_object(key)
                except Exception:
                    pass
        self.stdout.write(
            self.style.SUCCESS(f"R2 bucket '{r2.bucket_name()}' works end to end.")
        )
