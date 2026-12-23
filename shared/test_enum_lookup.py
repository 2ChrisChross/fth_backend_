"""Enumerated values are remembered per process (performance ticket 01).

Safety net: every route answers byte for byte as with the old lookup, and
the lookup costs no query once a value is known, however many rows a list
has.
"""

from django.db import connection
from django.db.transaction import atomic
from django.test.utils import CaptureQueriesContext

from shared import registration
from shared.models import EnumeratedValue
from shared.registration import clear_enum_cache, resolve_enum_order_id
from shared.test_conversation_world import ConversationWorld, swapped

ROUTES = (
    "conversations/",
    "conversations/?limit=3&offset=1",
    "notifications/unread-count/",
    "notifications/?limit=20",
    "me/",
)


def legacy_resolve_enum_order_id(enum_type, raw_value):
    """The lookup as it was before ticket 01, kept to compare answers."""
    if raw_value is None:
        return None
    value = str(raw_value).strip()
    if value == "":
        return None
    if value.isdigit():
        return int(value)
    table_name = connection.ops.quote_name(EnumeratedValue._meta.db_table)
    for column in ("order_id", "ordering"):
        try:
            with atomic(using=connection.alias):
                with connection.cursor() as cursor:
                    cursor.execute(
                        (
                            f"SELECT {column} FROM {table_name} "
                            f"WHERE LOWER(type) = LOWER(%s) "
                            f"AND LOWER(value) = LOWER(%s) LIMIT 1"
                        ),
                        [str(enum_type), value],
                    )
                    row = cursor.fetchone()
                if row:
                    return row[0]
        except Exception:
            continue
    try:
        enum = EnumeratedValue.objects.filter(
            type__iexact=str(enum_type), value__iexact=value
        ).first()
        return enum.ordering if enum is not None else None
    except Exception:
        return None


def enum_queries(sql):
    return [query for query in sql if "ENUMERATED_VALUES" in query]


class EnumLookupOutputTests(ConversationWorld):
    def test_every_route_answers_as_with_the_old_lookup(self):
        clear_enum_cache()
        now = self.answers(ROUTES)
        with swapped(resolve_enum_order_id, legacy_resolve_enum_order_id):
            before = self.answers(ROUTES)
        self.assertEqual(set(now), set(before))
        for key, answer in before.items():
            with self.subTest(key=key):
                self.assertEqual(now[key], answer)

    def test_known_values_cost_no_query_however_many_rows(self):
        few = enum_queries(self.queries(self.farmer, "conversations/"))
        self.more_conversations(self.farmer, 6)
        many = enum_queries(self.queries(self.farmer, "conversations/"))
        self.assertEqual(few, [])
        self.assertEqual(many, [])
        self.assertEqual(
            enum_queries(self.queries(self.buyer, "notifications/unread-count/")), []
        )


class EnumLookupTests(ConversationWorld):
    def setUp(self):
        clear_enum_cache()
        self.addCleanup(clear_enum_cache)

    def test_same_answers_as_the_old_lookup(self):
        values = (
            ("role", "Farmer"),
            ("role", "farmer"),
            ("ROLE", " Bulk_Buyer "),
            ("role", "Mover_Manager"),
            ("document_type", "Valid_ID"),
            ("role", "Nobody"),
            ("role", "12"),
            ("role", ""),
            ("role", "   "),
            ("role", None),
            ("nothing", "Farmer"),
        )
        for enum_type, value in values:
            with self.subTest(enum_type=enum_type, value=value):
                expected = legacy_resolve_enum_order_id(enum_type, value)
                self.assertEqual(resolve_enum_order_id(enum_type, value), expected)
                # And again, now remembered.
                self.assertEqual(resolve_enum_order_id(enum_type, value), expected)

    def test_a_known_value_is_remembered(self):
        expected = resolve_enum_order_id("role", "Farmer")
        with self.assertNumQueries(0):
            self.assertEqual(resolve_enum_order_id("role", "Farmer"), expected)

    def test_a_first_lookup_runs_no_failing_statement(self):
        resolve_enum_order_id("role", "Bulk_Buyer")  # finds the column
        clear_enum_cache(columns=False)
        with CaptureQueriesContext(connection) as captured:
            self.assertIsNotNone(resolve_enum_order_id("role", "Bulk_Buyer"))
        sql = enum_queries([query["sql"] for query in captured.captured_queries])
        self.assertEqual(len(sql), 1)
        self.assertIn('SELECT "ordering"', sql[0])

    def test_an_unknown_value_is_looked_up_again(self):
        self.assertIsNone(resolve_enum_order_id("role", "Perf_Tester"))
        EnumeratedValue.objects.create(type="role", value="Perf_Tester", ordering=91)
        self.assertEqual(resolve_enum_order_id("role", "Perf_Tester"), 91)

    def test_saving_a_value_forgets_what_was_remembered(self):
        row = EnumeratedValue.objects.create(type="role", value="Perf_Two", ordering=92)
        self.assertEqual(resolve_enum_order_id("role", "Perf_Two"), 92)
        row.ordering = 93
        row.save()
        self.assertEqual(resolve_enum_order_id("role", "Perf_Two"), 93)
        row.delete()
        self.assertIsNone(resolve_enum_order_id("role", "Perf_Two"))

    def test_the_legacy_order_id_column_still_works(self):
        # Production may still have the legacy column; it is preferred, as
        # before. (Postgres DDL rolls back with the test.)
        with connection.cursor() as cursor:
            cursor.execute(
                'ALTER TABLE "ENUMERATED_VALUES" ADD COLUMN order_id integer'
            )
            cursor.execute(
                'UPDATE "ENUMERATED_VALUES" SET order_id = ordering + 500 '
                "WHERE type = 'role'"
            )
        clear_enum_cache()
        farmer = legacy_resolve_enum_order_id("role", "Farmer")
        self.assertGreater(farmer, 500)
        self.assertEqual(resolve_enum_order_id("role", "Farmer"), farmer)
        self.assertEqual(registration._enum_columns[connection.alias], "order_id")
