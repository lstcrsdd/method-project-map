"""Exercise method selection and excerpt budgets on small, local Python projects."""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from pmap.direct import format_direct_context
from pmap.langs import available
from pmap.scanner import ProjectScanner


class TestMethodLocalization(unittest.TestCase):
    def scan(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for path, body in files.items():
            (self.root / path).write_text(body, encoding="utf-8")
        self.repo = ProjectScanner().scan_repository(self.root)
        self.assertFalse(self.repo.errors)

    def direct(self, task, limit=2800):
        out = format_direct_context(self.repo, task, self.root, limit)
        self.assertLessEqual(len(out), limit)
        return out

    def test_owner_disambiguates_identical_methods_and_appears_in_header(self):
        self.scan({"sinks.py": "".join(
            f"class {owner}Sink:\n    def run(self, packet_size):\n        return packet_size\n\n"
            for owner in ("Archive", "Network"))})
        for owner in ("Network", "Archive"):
            with self.subTest(owner=owner):
                out = self.direct(f"{owner.lower()} packet size")
                header = next(line for line in out.splitlines() if line.startswith("# "))
                self.assertIn(f"{owner}Sink.run [terms]", header)
                self.assertIn("return packet_size", out)

    def test_distinct_resolved_wrappers_promote_the_shared_implementation(self):
        self.scan({"buffers.py": (
            "def flush_buffer(packet_size):\n    return release(packet_size)\n\n"
            "def drain_buffer(packet_size):\n    return release(packet_size)\n\n"
            "def release(packet_size):\n    return packet_size - 1\n")})
        task = "flush drain packet size"
        out = self.direct(task)
        self.assertIn("release [terms]", next(line for line in out.splitlines() if line.startswith("# ")))
        self.assertIn("return packet_size - 1", out)
        first, second = [edge for edge in self.repo.edges if edge.kind == "calls"]
        self.assertEqual((first.confidence, second.confidence), ("resolved", "resolved"))
        # A second call site in one wrapper cannot replace a second resolved caller.
        other = [edge for edge in self.repo.edges if edge.kind != "calls"]
        self.repo.edges = other + [first, first, replace(second, confidence="inferred")]
        out = self.direct(task)
        self.assertIn("def flush_buffer", out)
        self.assertIn("def drain_buffer", out)
        self.assertNotIn("def release", out)

    def test_named_argument_focuses_guard_after_long_docstring(self):
        self.scan({"send.py": (
            'def deliver(result, retries=0):\n    """if retries:\n'
            + "    This is sample text in a long docstring.\n" * 30
            + '    """\n    if retries:\n        return 7\n    return result\n')})
        out = self.direct("deliver(retries=1)", 260)
        self.assertIn("match L34", out)
        self.assertIn("34      if retries:\n", out)
        self.assertNotIn("def deliver", out)
        self.assertIn("def deliver", self.direct("deliver(retries==1)", 260))

    @unittest.skipUnless(available("typescript"), "TypeScript grammar required")
    def test_adjacent_method_and_argument_names_do_not_pin_the_signature(self):
        self.scan({"queue.ts": (
            "class Queue {\n  dispatch(retries: number) {\n"
            + "    this.flush()\n" * 45
            + "    if (retries <= 0) return false\n    return true\n  }\n}\n")})
        out = self.direct("Queue.dispatch(retries=0)", 350)
        self.assertIn("Queue.dispatch [name] match L48", out)
        self.assertIn("48      if (retries <= 0) return false", out)
        self.assertNotIn("dispatch(retries: number)", out)
        self.assertIn("dispatch(retries: number)", self.direct("Queue.dispatch", 350))

    def test_described_subclass_can_show_a_resolved_local_base(self):
        self.scan({"client.py": (
            "class Sender:\n    def submit(self):\n        return 2\n\n"
            "class DurableSender(Sender):\n    pass\n")})
        task = "DurableSender drops buffered payloads"
        out = self.direct(task)
        self.assertLess(out.index("DurableSender [name]"), out.index("Sender [base]"))
        self.assertIn("def submit", out)
        self.assertNotIn("def submit", self.direct("DurableSender"))
        self.repo.edges = [replace(e, confidence="inferred") if e.kind == "inherits" else e
                           for e in self.repo.edges]
        self.assertNotIn("def submit", self.direct(task))

    def test_subclass_does_not_expand_into_a_different_file(self):
        self.scan({"base.py": "class Sender:\n    def submit(self):\n        return 2\n",
                   "client.py": "from base import Sender\nclass DurableSender(Sender):\n    pass\n"})
        self.assertTrue(any(e.kind == "inherits" and e.confidence == "resolved" for e in self.repo.edges))
        out = self.direct("DurableSender drops buffered payloads")
        self.assertIn("DurableSender [name]", out)
        self.assertNotIn("base.py", out)

    def test_long_excerpts_share_space_with_competitors_and_other_paths(self):
        self.scan({f"{name}_worker_file.py": (
            f"def copy_batch_{name}(counter):\n" + "    counter += 1\n" * (180 + i) + "    return counter\n")
            for i, name in enumerate("abcde")})
        for limit in (1850, 2800):
            with self.subTest(limit=limit):
                out = self.direct("copy batch", limit)
                self.assertIn("1  def copy_batch_a", out)
                self.assertIn("1  def copy_batch_b", out)
                self.assertNotIn("return counter", out)
                self.assertEqual(out.partition("Other candidates:\n")[2].splitlines(),
                                 [f"{name}_worker_file.py:1" for name in "cde"])
        small = self.direct("copy batch", 350)
        self.assertIn("1  def copy_batch_a", small)
        self.assertNotIn("1  def copy_batch_b", small)
