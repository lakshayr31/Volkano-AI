import tempfile
import unittest
from pathlib import Path

import store
import tutorial


class TutorialTests(unittest.TestCase):
    def test_fresh_tutorial_is_fictional_and_reopening_keeps_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "tutorial.csv"
            tutorial.seed(path)
            original = path.read_bytes()
            demo, pilot = store.materialize(store.read(path))["studies"]
            self.assertTrue(all(p["mode"] == "sim" for p in demo["sessions"]))
            self.assertEqual(len(demo["sessions"]), 39)
            self.assertEqual(len(demo["decisions"]), 3)
            self.assertEqual(sum(p["status"] == "usable" for p in demo["sessions"]), 30)
            self.assertEqual((pilot["target"], pilot["sessions"]), (6, []))
            self.assertFalse(pilot["profiles"] or demo["profiles"])
            tutorial.seed(path)
            self.assertEqual(original, path.read_bytes())
