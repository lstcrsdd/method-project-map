"""Task context is derived from the static map alone."""

import unittest

from pmap.adaptive import format_task_context
from pmap.mermaid import format_agent_context
from pmap.models import ActualEdge, ActualMap, ActualNode, CodeLocation, EdgeLocation


def node(path, name, start=1, end=50, kind="function"):
    return ActualNode(f"{kind}:{path}:{name}", kind, name.split(".")[-1], name,
                      location=CodeLocation(path, start, end, ""))


class TestAdaptive(unittest.TestCase):
    def setUp(self):
        self.target = node("src/cart.py", "Cart.total", 10, 15, "method")
        self.other = node("src/tax.py", "Tax.total")
        self.actual = ActualMap("1", "", ".", nodes=[
            node("src/cart.py", "cart", kind="module"),
            node("src/cart.py", "Cart", 4, 17, "class"), self.target,
            node("src/tax.py", "tax", kind="module"), self.other,
        ])

    def test_explicit_references_and_name_only(self):
        for task in ("Fix Cart.total()", "Fix Cart::total", self.target.id, "src/cart.py:11"):
            with self.subTest(task=task):
                text = format_task_context(self.actual, task)
                self.assertIn("src/cart.py:10-15  " + self.target.id, text)
                self.assertNotIn(self.other.id, text)
        self.assertIn("[ID]", format_task_context(self.actual, self.target.id))
        self.assertIn("[path]", format_task_context(self.actual, "See ./src/cart.py."))
        self.assertIn("[name only]", format_task_context(self.actual, "Other.total"))

    def test_ambiguity_and_explicit_file(self):
        for task in ("total", "check `total`", "check total()"):
            text = format_task_context(self.actual, task)
            self.assertIn(self.target.id, text)
            self.assertIn(self.other.id, text)
        self.assertNotIn(self.other.id, format_task_context(self.actual, "fix total() in src/cart.py"))
        # Break a line-range tie in favour of the function.
        self.assertIn(self.other.id, format_task_context(self.actual, "src/tax.py:1"))

    def test_patch_uses_only_headers(self):
        self.actual.nodes.append(node("b/test.py", "example", kind="module"))
        diff = "--- a/b/test.py\n+++ b/b/test.py\t2026\n@@ -1 +1 @@\n+Cart.total()"
        text = format_task_context(self.actual, diff)
        self.assertIn("b/test.py:1-50", text)
        self.assertNotIn(self.target.id, text)
        missing = diff.replace("b/test.py", "unknown.py")
        self.assertEqual(format_task_context(self.actual, missing), format_agent_context(self.actual, max_chars=2000))

    def test_plain_prose_and_unknown_symbols_get_the_budgeted_overview(self):
        for task in ("the total is incorrect", "unknown()", "сумма не совпадает"):
            self.assertEqual(format_task_context(self.actual, task),
                             format_agent_context(self.actual, max_chars=2000))
        for task in ("Cart.total", "unknown()", "total is wrong " * 2000):
            for limit in (1, 2, 20, 90, 200):
                self.assertLessEqual(len(format_task_context(self.actual, task, limit)), limit)

    def test_single_target_shows_only_resolved_runtime_references(self):
        def link(path, line=7, confidence="resolved", **kwargs):
            caller = node(path, "caller")
            self.actual.nodes.append(caller)
            self.actual.edges.append(ActualEdge(caller.id, self.target.id, "calls", confidence,
                                                location=EdgeLocation(path, line), **kwargs))

        link("tests/test_cart.py", 10)
        link("tests/test_cart.py", 2)
        link("unsafe.py", confidence="inferred")
        link("typing.py", type_only=True)
        link("gap.py", bridge={"missing": True})
        link("src/api.py")
        text = format_task_context(self.actual, "Cart.total")
        self.assertEqual(text.splitlines()[1:3], ["test  tests/test_cart.py:2", "caller  src/api.py:7"])
        for path in ("unsafe.py", "typing.py", "gap.py", "test_cart.py:10"):
            self.assertNotIn(path, text)
        self.assertNotIn("caller  ", format_task_context(self.actual, "total"))
        for index in range(5):
            link(f"extra{index}.py")
        self.assertEqual(format_task_context(self.actual, "Cart.total").count("caller  "), 2)

    def test_matching_order_cap_and_coverage(self):
        self.actual.languages["go"] = {"files": 4, "mapped": False}
        self.actual.nodes.extend(node(f"{i}.py", "readFile") for i in range(8))
        extra = node("external.py", "readFile")
        extra.external = True
        self.actual.nodes.append(extra)
        task = "fix readFile for a private request"
        text = format_task_context(self.actual, task)
        self.assertEqual(text.count("[name]"), 6)
        self.assertIn("2 more matches", text)
        self.assertIn("Incomplete scan", text)
        self.assertNotIn("private request", text)
        self.actual.nodes.reverse()
        self.assertEqual(format_task_context(self.actual, task), text)
