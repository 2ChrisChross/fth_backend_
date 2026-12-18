"""Static files get fingerprinted names in production and are revalidated in
development, so a browser never keeps running an old script after an update."""

import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from wsgiref.util import setup_testing_defaults

from django.conf import settings
from django.core.management import call_command, get_commands, load_command_class
from django.test import Client, SimpleTestCase, override_settings

MANIFEST_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"


class ProductionStaticStorageTests(SimpleTestCase):
    def test_production_uses_fingerprinted_names(self):
        # Settings read outside `manage.py test`, as gunicorn reads them.
        env = {**os.environ, "DEBUG": "false", "SECRET_KEY": "x" * 60}
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import fth_backend.settings as s; "
                "print(s.STORAGES['staticfiles']['BACKEND'])",
            ],
            cwd=Path(settings.BASE_DIR),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.stdout.strip(), MANIFEST_STORAGE, result.stderr)


class FingerprintedStaticFilesTests(SimpleTestCase):
    """The build's collectstatic with the production storage. It fails on a CSS
    url() or sourcemap comment naming a missing file, so this catches that."""

    def test_pages_link_hashed_scripts_that_are_served_immutable(self):
        with (
            TemporaryDirectory() as static_root,
            override_settings(
                STATIC_ROOT=static_root,
                STORAGES={
                    **settings.STORAGES,
                    "staticfiles": {"BACKEND": MANIFEST_STORAGE},
                },
                DEBUG=False,
                ALLOWED_HOSTS=["testserver"],
            ),
        ):
            call_command("collectstatic", interactive=False, verbosity=0)
            client = Client()
            page = client.get("/users/frontend_access/farmers/login/")
            self.assertEqual(page.status_code, 200)
            script = re.search(
                r'src="(/static/farmers/login_web\.[0-9a-f]{12}\.js)"',
                page.content.decode(),
            )
            self.assertIsNotNone(script, "login page must link the hashed script")
            response = client.get(script[1])
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Farmer sign-in", b"".join(response.streaming_content))
            self.assertIn("immutable", response["Cache-Control"])


class DevelopmentStaticFilesTests(SimpleTestCase):
    """`manage.py runserver` (and the demo, which runs it) with DEBUG on."""

    def runserver_get(self, path):
        name = "runserver"
        command = load_command_class(get_commands()[name], name)
        options = command.create_parser("manage.py", name).parse_args([])
        handler = command.get_handler(**vars(options))
        environ = {"PATH_INFO": path, "REQUEST_METHOD": "GET"}
        setup_testing_defaults(environ)
        started = {}

        def start_response(status, headers, exc_info=None):
            started.update(status=status, headers=dict(headers))

        body = handler(environ, start_response)
        try:
            content = b"".join(body)
        finally:
            getattr(body, "close", lambda: None)()
        return started["status"], started["headers"], content

    @override_settings(DEBUG=True)
    def test_browsers_revalidate_scripts_on_every_load(self):
        status, headers, content = self.runserver_get("/static/farmers/login_web.js")
        self.assertEqual(status, "200 OK")
        self.assertIn(b"Farmer sign-in", content)
        self.assertIn("max-age=0", headers.get("Cache-Control", ""))
