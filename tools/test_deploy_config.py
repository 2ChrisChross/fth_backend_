"""The CI workflow and the Render Blueprint say what the docs say they do."""

import re
from pathlib import Path

import yaml
from django.test import SimpleTestCase

REPO = Path(__file__).resolve().parents[1]


def load(relative):
    return yaml.safe_load((REPO / relative).read_text(encoding="utf-8"))


class CiWorkflowTests(SimpleTestCase):
    def setUp(self):
        self.ci = load(".github/workflows/ci.yml")
        # YAML 1.1 reads the bare key `on` as True.
        self.triggers = self.ci.get("on", self.ci.get(True))

    def test_runs_on_pushes_to_the_working_branch_and_the_older_ones(self):
        branches = self.triggers["push"]["branches"]
        for branch in ("ui-refresh", "main", "fth-web-v2", "super-fth"):
            with self.subTest(branch=branch):
                self.assertIn(branch, branches)

    def test_runs_on_pull_requests(self):
        self.assertIn("pull_request", self.triggers)

    def test_a_job_runs_the_browser_flows_on_a_fresh_demo(self):
        job = self.ci["jobs"]["browser-flows"]
        self.assertIn("postgres", job["services"])
        script = "\n".join(step.get("run", "") for step in job["steps"])
        for needed in (
            "tools/demo/requirements.txt",
            "playwright install --with-deps chromium",
            "npm ci",
        ):
            with self.subTest(needed=needed):
                self.assertIn(needed, script)
        # Reset, then serve, then the flows: in that order.
        positions = [
            re.search(rf"python -m tools\.demo( --\S+ \S+)* {command}\b", script)
            for command in ("reset", "serve", "flows")
        ]
        self.assertTrue(all(positions), positions)
        starts = [match.start() for match in positions]
        self.assertEqual(starts, sorted(starts))

    def test_the_browser_job_keeps_screenshots_of_failed_flows(self):
        steps = self.ci["jobs"]["browser-flows"]["steps"]
        upload = [s for s in steps if s.get("uses", "").startswith("actions/upload")]
        self.assertEqual(len(upload), 1)
        self.assertEqual(upload[0]["if"], "failure()")


def manage_py_commands(command_line):
    """The management commands a shell command line runs."""
    return re.findall(r"python manage\.py (\w+)", command_line)


class RenderBlueprintTests(SimpleTestCase):
    """render.yaml: what docs/ARCHITECTURE.md §3 "Deployment (Render)" says."""

    def setUp(self):
        self.services = load("render.yaml")["services"]

    def of_type(self, kind):
        return [s for s in self.services if s["type"] == kind]

    def test_the_web_service_builds_migrates_and_starts_as_documented(self):
        [web] = self.of_type("web")
        self.assertEqual(web["runtime"], "python")
        build = web["buildCommand"]
        steps = [
            "pip install -r requirements.txt",
            "python manage.py collectstatic --noinput",
            "npm ci",
            "python manage.py prepare_simulator_assets",
        ]
        starts = [build.index(step) for step in steps]
        self.assertEqual(starts, sorted(starts), build)
        self.assertEqual(web["preDeployCommand"], "python manage.py migrate --noinput")
        self.assertEqual(web["startCommand"], "gunicorn fth_backend.wsgi:application")

    def test_both_cron_jobs_run_on_their_documented_schedules(self):
        schedules = {}
        for cron in self.of_type("cron"):
            [command] = manage_py_commands(cron["startCommand"])
            schedules[command] = cron["schedule"]
        self.assertEqual(
            set(schedules), {"process_order_deadlines", "run_daily_maintenance"}
        )
        self.assertEqual(schedules["process_order_deadlines"], "*/15 * * * *")
        minute, hour, *every_day = schedules["run_daily_maintenance"].split()
        self.assertTrue(minute.isdigit() and hour.isdigit(), (minute, hour))
        self.assertEqual(every_day, ["*", "*", "*"])

    def test_every_management_command_it_runs_exists(self):
        from django.core.management import get_commands

        known = get_commands()
        for service in self.services:
            for field in ("buildCommand", "preDeployCommand", "startCommand"):
                for command in manage_py_commands(service.get(field, "")):
                    with self.subTest(service=service["name"], command=command):
                        self.assertIn(command, known)

    def test_no_value_is_committed_every_variable_is_set_in_render(self):
        for service in self.services:
            for variable in service.get("envVars", []):
                with self.subTest(service=service["name"], key=variable["key"]):
                    self.assertIs(variable.get("sync"), False)
                    self.assertNotIn("value", variable)
                    self.assertNotIn("generateValue", variable)

    def test_every_service_gets_the_secret_key_and_the_database(self):
        for service in self.services:
            keys = {v["key"] for v in service.get("envVars", [])}
            with self.subTest(service=service["name"]):
                self.assertLessEqual({"SECRET_KEY", "DATABASE_URL"}, keys)
