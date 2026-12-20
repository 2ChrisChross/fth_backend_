"""The demo tools only ever touch a local DEBUG demo database."""

from django.test import SimpleTestCase

from tools.demo.safety import DemoOptions, DemoRefused, check_target, demo_environment

LOCAL_DEMO = {"NAME": "fth_demo", "HOST": "localhost"}


class CheckTargetTests(SimpleTestCase):
    def test_refuses_when_debug_is_off(self):
        with self.assertRaisesRegex(DemoRefused, "DEBUG"):
            check_target(debug=False, database=LOCAL_DEMO)

    def test_refuses_a_database_on_another_host(self):
        remote = {**LOCAL_DEMO, "HOST": "db.example.com"}
        with self.assertRaisesRegex(DemoRefused, "db.example.com"):
            check_target(debug=True, database=remote)

    def test_refuses_a_database_that_is_not_a_demo_database(self):
        for name in ("fth_local_test_env", "fth_t01", "postgres", "my_fth_demo"):
            with self.subTest(name=name):
                with self.assertRaisesRegex(DemoRefused, name):
                    check_target(debug=True, database={**LOCAL_DEMO, "NAME": name})

    def test_accepts_a_builders_own_demo_database(self):
        check_target(debug=True, database={**LOCAL_DEMO, "NAME": "fth_demo_t01"})

    def test_accepts_a_demo_database_on_this_computer(self):
        for host in ("localhost", "127.0.0.1", "::1", ""):
            with self.subTest(host=host):
                check_target(debug=True, database={**LOCAL_DEMO, "HOST": host})


class DemoEnvironmentTests(SimpleTestCase):
    def test_uses_the_chosen_database_and_port(self):
        env = demo_environment({}, DemoOptions(db="fth_demo_t01", port=8101))

        self.assertEqual(env["POSTGRES_DB"], "fth_demo_t01")
        self.assertEqual(env["ALLOWED_HOSTS"].split(), ["localhost", "127.0.0.1"])
        self.assertEqual(
            env["CSRF_TRUSTED_ORIGINS"].split(),
            ["http://localhost:8101", "http://127.0.0.1:8101"],
        )

    def test_other_hosts_come_from_the_options_and_the_environment(self):
        env = demo_environment(
            {"FTH_DEMO_HOSTS": "192.168.1.50"},
            DemoOptions(port=8101, hosts=("phone.local",)),
        )

        self.assertEqual(
            env["ALLOWED_HOSTS"].split(),
            ["localhost", "127.0.0.1", "phone.local", "192.168.1.50"],
        )
        self.assertIn("http://phone.local:8101", env["CSRF_TRUSTED_ORIGINS"].split())
        self.assertIn("http://192.168.1.50:8101", env["CSRF_TRUSTED_ORIGINS"].split())

    def test_turns_debug_on_unless_the_environment_turned_it_off(self):
        self.assertEqual(demo_environment({}, DemoOptions())["DEBUG"], "true")
        production = demo_environment({"DEBUG": "false"}, DemoOptions())
        self.assertEqual(production["DEBUG"], "false")

    def test_uses_fake_gcash_and_local_stand_ins(self):
        env = demo_environment({"PAYMENTS_GATEWAY": "xendit"}, DemoOptions())

        self.assertEqual(env["PAYMENTS_GATEWAY"], "fake")
        self.assertEqual(env["OPENROUTESERVICE_URL"], "http://127.0.0.1:8765/")
        self.assertEqual(
            env["OPENROUTESERVICE_MATRIX_URL"], "http://127.0.0.1:8765/matrix"
        )
        # No fallback to a real routing server (ADR 0006).
        self.assertEqual(env["ROUTING_PROVIDERS"], "openrouteservice")
        self.assertEqual(env["R2_ENDPOINT_URL"], "http://127.0.0.1:5050")

    def test_each_demo_database_keeps_its_photos_in_its_own_bucket(self):
        env = demo_environment({}, DemoOptions(db="fth_demo_t01"))

        self.assertEqual(env["R2_BUCKET_NAME"], "fth-demo-t01")

    def test_the_chosen_database_wins_over_a_database_url(self):
        env = demo_environment(
            {"DATABASE_URL": "postgres://u:p@db.example.com/live"}, DemoOptions()
        )

        self.assertEqual(env["DATABASE_URL"], "")
        self.assertEqual(env["POSTGRES_DB"], "fth_demo")
