"""Check batching, replays and explicit backfill using a throwaway ledger."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "research.csv"
        for context in (
            patch.multiple(
                server,
                CSV=self.path,
                DB={},
                REV=0,
                ANALYSES={},
                ENV_FILE=self.path.with_suffix(".env"),
            ),
            patch.dict(os.environ, FIELDWORK_OFFLINE="1"),
            patch("server.shutil.which", return_value="/fixture/codex"),
        ):
            context.start()
            self.addCleanup(context.stop)
        server.initialize(self.path, seed=False)
        self.sid, _ = server.command(
            dict(
                action="create", prompt="Interview 5 people in Pune about protein bars"
            )
        )
        self.run_action("save", patch=dict(batch=2))
        self.run_action("launch")
        self.key = (self.sid, "sim")

    def run_action(self, action, **data):
        return server.command(dict(action=action, id=self.sid, mode="sim", **data))[1]

    def stats(self):
        return server.snapshot()["studies"][0]["stats"]["sim"]

    def classify(self, task, data, text, mode):
        self.assertFalse(server.LOCK._is_owned())
        self.assertEqual((task, mode), ("code_hypotheses", "sim"))
        return dict(
            rows=[
                dict(pid=pid, index=i, label="inconclusive", quote="")
                for pid in data["interviews"]
                for i in range(len(data["hypotheses"]))
            ]
        )

    @patch("server.threading.Thread")
    def test_multiple_batches_once_and_persistent(self, thread):
        os.environ["FIELDWORK_OFFLINE"] = ""
        with patch("providers.codex", side_effect=self.classify) as codex:
            for _ in range(3):
                self.run_action("advance")
            self.assertEqual(
                [len(group) for group in server.ANALYSES[self.key]], [2, 2, 1]
            )
            self.assertEqual(self.run_action("analyse")["status"], "running")
            thread.return_value.start.assert_called_once()
            server.analyse_batches(self.key)
            before = self.stats()
            self.assertEqual(before["analysis"]["status"], "ready")
            self.assertEqual(len(before["hypotheses"][0]["inconclusive"]), 5)
            server.initialize(self.path, seed=False)
            for _ in range(3):
                self.assertEqual(self.stats()["hypotheses"], before["hypotheses"])
            self.run_action("analyse")
            self.assertEqual(codex.call_count, 3)
            thread.return_value.start.assert_called_once()

    @patch("server.threading.Thread")
    def test_backfill_and_retry_only_unverified_interviews(self, thread):
        self.run_action("advance")
        thread.assert_not_called()
        self.assertEqual(self.stats()["analysis"]["status"], "unavailable")
        os.environ["FIELDWORK_OFFLINE"] = ""

        def invalid(task, data, text, mode):
            result = self.classify(task, data, text, mode)
            result["rows"][0].update(label="support", quote="Completely invented.")
            return result

        with patch("providers.codex", side_effect=invalid):
            self.run_action("analyse")
            server.analyse_batches(self.key)
        self.assertEqual(self.stats()["analysis"]["missing"], 1)
        self.run_action("analyse")
        self.assertEqual(len(server.ANALYSES[self.key][0]), 1)
        with patch("providers.codex", side_effect=self.classify):
            server.analyse_batches(self.key)
        self.assertTrue(all(h["coded"] == 2 for h in self.stats()["hypotheses"]))
        self.assertEqual(server.snapshot()["studies"][0]["stats"]["live"]["usable"], 0)
