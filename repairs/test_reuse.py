"""Exercise the actual controller on a tiny file tree with instrumented tool runners."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import projects
import reuse


class ReuseTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tree = self.root / "tree"
        self.tests = projects.suite("click")
        self.source = "src/click/core.py"
        for name in [*self.tests, "tests/conftest.py", self.source, "mypy.ini", "pytest.ini"]:
            path = self.tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"a")
        self.gate = reuse.Gate(self.tree, "click", "tracked", self.root / "cache")
        self.enterContext(patch.object(reuse, "types", return_value=({"messages": [], "exit": 0}, {})))
        self.enterContext(patch.object(reuse, "tests", side_effect=self.run_tests))
        base = self.gate.check("base")
        self.assertEqual(set(base["calls"]), {"mypy", "pytest"})
        self.assertEqual(base["executed"], self.tests)

    @staticmethod
    def run_tests(tree, repo, names):
        return {name: {"failed": []} for name in names}, {}

    def test_no_changes(self):
        self.assertEqual(self.gate.check("same")["calls"], {})

    def test_edit_test_then_edit_source(self):
        self.gate.write(self.tests[1], b"red")
        red = self.gate.check("red")
        self.assertEqual(red["executed"], [self.tests[1]])
        self.assertEqual(set(red["calls"]), {"pytest"})
        self.assertIn(reuse.TYPE, red["hits"])
        self.gate.write(self.source, b"fixed")
        self.assertEqual(self.gate.check("fixed")["hits"], {})

    def test_shared_fixture(self):
        self.gate.write("tests/conftest.py", b"new")
        changed = self.gate.check("fixture")
        self.assertEqual(changed["executed"], self.tests)
        self.assertEqual(set(changed["calls"]), {"pytest"})

    def test_only_type_configuration(self):
        self.gate.write("mypy.ini", b"strict")
        changed = self.gate.check("config")
        self.assertEqual(set(changed["calls"]), {"mypy"})
        self.assertEqual(changed["generation"], 1)

    def test_same_size_and_timestamp(self):
        f = self.tree / self.source
        before = f.stat()
        f.write_bytes(b"b")
        os.utime(f, ns=(before.st_atime_ns, before.st_mtime_ns))
        changed = self.gate.check("external")
        self.assertEqual(changed["generation"], 1)
        self.assertEqual(changed["hits"], {})


if __name__ == "__main__":
    unittest.main()
