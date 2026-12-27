import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mirror import Mirror


class ImpactTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def build(self, edges):
        config = self.root / "fleet.json"
        config.write_text(json.dumps({key: dict(service="api.service", depends_on=targets)
                                      for key, targets in edges.items()}))
        return Mirror(config, self.root)

    def test_invalid_edges(self):
        for targets in [None, "db", ["missing"], ["api"], ["db", "db"], [{}]]:
            with self.subTest(targets=targets), self.assertRaises(ValueError):
                self.build({"api": targets, "db": []})

    @patch("mirror.ssh", side_effect=AssertionError("unexpected remote call"))
    def test_cycle_and_diamond(self, ssh):
        engine = self.build({"api": ["one", "two"], "two": ["db"], "one": ["db"],
                             "db": ["api"], "alone": []})
        report = engine.impact("api")
        self.assertEqual(report["dependencies"]["db"], {"via": "one", "hops": 2})
        self.assertNotIn("api", report["potential_consumers"])
        self.assertNotIn("alone", report["evidence"])
        self.assertEqual(report["evidence"]["db"]["service"], "unobserved")
        self.assertEqual(engine.history(), [])

    def test_stale_and_recovery(self):
        engine = Mirror(root=self.root)
        with patch("mirror.time.time", return_value=1000):
            engine.record("checkout", "service", "failed")
        with patch("mirror.time.time", return_value=1180):
            self.assertEqual(engine.impact("edge")["failed_dependencies"], ["checkout"])
        with patch("mirror.time.time", return_value=1181):
            self.assertEqual(engine.impact("edge")["failed_dependencies"], [])
        engine.record("checkout", "service", "active")
        self.assertEqual(engine.impact("edge")["failed_dependencies"], [])
        self.assertEqual(engine.impact("ledger")["potential_consumers"]["edge"]["hops"], 2)
