"""Ticket 51: the Order flow's modules import each other one way only.

``order_core`` holds what they all share, so each module imports only the
ones below it, at the top of the module. Each module is imported first in a
fresh interpreter: an import cycle fails there, and so does a module that
pulls in one above it."""

import ast
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

# Bottom to top: each may import those before it, never those after it.
LAYERS = (
    "businesses.order_core",
    # Order notices (architecture ticket 06): every module that raises an
    # Order event tells the parties through them, the Ratings too.
    "businesses.order_notices",
    # The New Commitment gate (architecture ticket 02): proposing asks it,
    # and the Order policy shows its reason.
    "businesses.new_commitments",
    # The Order policy (architecture ticket 01): every transition asks it.
    "businesses.order_policy",
    # The Trip module (architecture ticket 04): it plans a Trip, and the
    # Order lifecycle advances it as its Deliveries are marked.
    "movers.trips",
    "movers.deliveries",
    "payments.payouts",
    "businesses.completion",
    # The Order lifecycle (architecture ticket 03): every Order Status change.
    "businesses.order_flow",
    "businesses.cancellation",
    # Above the lifecycle: the operations and sweeps that only say who, which
    # Order and what.
    "businesses.problems",
    "businesses.payment_window",
    "businesses.lapses",
    "movers.releases",
    # The Listing module (architecture ticket 05): adding stock calls the
    # lifecycle, imported at the top.
    "farmers.listings",
)
ROOT = Path(__file__).resolve().parent.parent

IMPORT_FIRST = """
import sys
import django

django.setup()
layers = sys.argv[1].split(",")
first = sys.argv[2]
loaded = [name for name in layers if name in sys.modules]
assert not loaded, f"django.setup() already imported {loaded}"
__import__(first)
above = layers[layers.index(first) + 1 :]
pulled = [name for name in above if name in sys.modules]
assert not pulled, f"{first} imports {pulled}, which are above it"
"""


def function_level_imports(module_name):
    """``module.function: imported`` for each import inside a function."""
    path = importlib.util.find_spec(module_name).origin
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    found = []
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(function):
            if isinstance(node, ast.Import):
                found += [f"{function.name}: {a.name}" for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                found.append(f"{function.name}: {'.' * node.level}{node.module}")
    return [f"{module_name}.{entry}" for entry in found]


class ImportOrderTests(SimpleTestCase):
    def test_the_order_flow_modules_import_nothing_inside_functions(self):
        found = [entry for name in LAYERS for entry in function_level_imports(name)]
        self.assertEqual(found, [])

    def test_each_module_imports_cleanly_first_and_only_pulls_in_those_below(self):
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": "fth_backend.settings"}
        for first in LAYERS:
            with self.subTest(first=first):
                result = subprocess.run(
                    [sys.executable, "-c", IMPORT_FIRST, ",".join(LAYERS), first],
                    cwd=ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                self.assertEqual(result.returncode, 0, result.stderr[-2000:])
