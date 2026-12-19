"""Only disposable files and dummy credentials. No provider calls."""

import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

import local_key
import server


class KeyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = Path(tmp.name) / ".env"
        self.csv = Path(tmp.name) / "app.csv"
        ctx = patch.multiple(server, KEY="", ENV_FILE=self.env, CSV=self.csv, REV=0, DB={})
        ctx.start()
        self.addCleanup(ctx.stop)
        server.initialize(self.csv, seed=False)

    def test_opt_in_and_restart(self):
        for remember in (False, None, "true", 1):
            server.command(dict(action="connect", key="test-memory", remember=remember))
            self.assertFalse(self.env.exists())
            self.assertEqual(server.crust_key(), "test-memory")
        server.command(dict(action="connect", key="test-file-1", remember=True))
        self.assertEqual(stat.S_IMODE(self.env.stat().st_mode), 0o600)
        server.KEY = ""
        server.initialize(self.csv, seed=False)
        self.assertEqual(server.crust_key(), "test-file-1")
        self.assertTrue(server.snapshot()["crust"])
        self.assertNotIn("test-file-1", json.dumps(server.snapshot()) + self.csv.read_text())
        server.command(dict(action="connect", key="test-memory"))
        self.assertEqual(server.crust_key(), "test-memory")
        self.assertEqual(local_key.read(self.env), "test-file-1")

    def test_literal_parsing_and_replace(self):
        self.env.write_text(
            "# keep\nOTHER=abc\nexport CRUSTDATA_API_KEY='old'\nCRUSTDATA_API_KEY=\"last\"\n"
        )
        self.assertEqual(server.crust_key(), "last")
        local_key.save(self.env, "dummy+/=42")
        self.assertEqual(self.env.read_text(), "# keep\nOTHER=abc\nCRUSTDATA_API_KEY=dummy+/=42\n")
        self.assertEqual(server.crust_key(), "dummy+/=42")
        self.env.unlink()
        self.assertFalse(server.snapshot()["crust"])

    def test_save_failure_keeps_old_credentials_and_cleans_up(self):
        local_key.save(self.env, "original")
        server.KEY = "session"
        with patch.object(os, "replace", side_effect=PermissionError), self.assertRaises(ValueError):
            server.command(dict(action="connect", key="new", remember=True))
        self.assertEqual(server.crust_key(), "session")
        self.assertEqual(local_key.read(self.env), "original")
        self.assertEqual(list(self.env.parent.glob(".env.*")), [])

    def test_no_symlinks_or_line_injection(self):
        self.env.symlink_to(self.csv)
        before = self.csv.read_bytes()
        self.assertEqual(local_key.read(self.env), "")
        with self.assertRaises(ValueError):
            local_key.save(self.env, "fixture")
        self.assertEqual(self.csv.read_bytes(), before)
        self.env.unlink()
        with self.assertRaises(ValueError):
            local_key.save(self.env, "bad\nOTHER=x")
        self.assertFalse(self.env.exists())
