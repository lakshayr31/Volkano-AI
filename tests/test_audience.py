"""Audience actions against temporary CSV ledgers. Never use a real provider."""

import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import server


KEY = "MOCK_KEY_ONLY"
PID = "cd-123"
URL = "https://www.linkedin.com/in/fieldwork-fixture-123"


def profile(pid=PID, url=URL):
    return dict(
        id=pid,
        name="Discovery fixture",
        city="Bengaluru",
        role="Designer",
        company="Example Studio",
        income="Unverified",
        age="Unverified",
        cohort="Unscreened",
        status="Needs screening",
        profileUrl=url,
    )


def result(status="matched"):
    return dict(
        profileUrl=URL,
        status=status,
        headline="Product designer",
        summary="Designs packaging",
        jobs=[
            dict(
                title="Designer",
                company="Example Studio",
                industry="Design",
                start="2024",
                end="",
                current=True,
            )
        ],
        schools=[dict(school="Sample college", degree="BDes", field="Design")],
        skills=["Branding", "Packaging"],
    )


class TestAudience(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "audience.csv"
        for ctx in (
            patch.dict(os.environ, FIELDWORK_OFFLINE="1"),
            patch.multiple(server, CSV=self.path, KEY=KEY, DB={}, REV=0, ENRICHING=set()),
            patch(
                "providers.urllib.request.urlopen", side_effect=AssertionError("Unexpected network")
            ),
            patch("providers.subprocess.run", side_effect=AssertionError("Unexpected CLI")),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        lookup = patch("providers.enrich", side_effect=lambda key, p: result())
        self.enrich = lookup.start()
        self.addCleanup(lookup.stop)
        server.initialize(self.path, seed=False)
        self.sid = self.create()

    def act(self, action, sid=None, **fields):
        return server.command(dict(action=action, id=sid or self.sid, **fields))

    def create(self):
        return server.command(dict(action="create", prompt="Who eats protein bars in Bengaluru?"))[
            0
        ]

    def view(self, sid=None):
        return next(s for s in server.snapshot()["studies"] if s["id"] == (sid or self.sid))

    def discover(self, *profiles, sid=None):
        with patch("providers.discover", return_value=list(profiles)):
            self.act("discover", sid, limit=max(1, len(profiles)))

    def person(self, sid=None, pid=PID):
        return next(p for p in self.view(sid)["profiles"] if p["id"] == pid)

    def fetch(self, sid=None, pid=PID, lookup=False):
        self.act("enrich", sid, pid=pid, confirmed=True, lookup=lookup)
        return self.person(sid, pid)["enrichment"]

    def test_search_accumulates_by_id_across_edits_and_keeps_assignments(self):
        self.discover(profile())
        self.assertEqual(self.person().get("proposedCohort", ""), "")
        group = self.view()["cohorts"][0]["name"]
        self.act("assign", pid=PID, cohort=group)
        self.act("save", patch={"query": "Designers in Pune"})
        self.assertEqual(self.person()["proposedCohort"], group)
        self.act("save", patch={"geo": {"Pune": 100}})
        self.discover(profile("cd-456", URL + "b"))
        self.discover(profile())
        self.discover()
        self.assertCountEqual([p["id"] for p in self.view()["profiles"]], [PID, "cd-456"])
        server.initialize(self.path, seed=False)
        self.assertEqual(self.person()["proposedCohort"], group)
        self.assertEqual(self.person()["cohort"], "Unscreened")
        with self.assertRaises(ValueError):
            self.act("assign", pid=PID, cohort="Missing cohort")
        self.act("assign", pid=PID, cohort="")
        self.assertEqual(self.person().get("proposedCohort", ""), "")

    def test_renaming_a_group_clears_only_stale_proposals_and_keeps_details(self):
        self.discover(profile(), profile("cd-456", URL + "b"))
        groups = self.view()["cohorts"]
        self.act("assign", pid=PID, cohort=groups[0]["name"])
        self.act("assign", pid="cd-456", cohort=groups[1]["name"])
        details = self.fetch()
        groups[0]["name"] = "Self-funded users"
        self.act("save", patch={"cohorts": groups})
        self.assertEqual(self.person().get("proposedCohort", ""), "")
        self.assertEqual(self.person(pid="cd-456")["proposedCohort"], groups[1]["name"])
        self.assertEqual(self.person()["enrichment"], details)

    def test_actions_require_a_local_profile_and_enrichment_confirmation(self):
        self.discover(profile(), profile("cd-invalid"))
        other = self.create()
        for sid, pid in [
            (other, PID),
            (self.sid, "cd-invalid"),
            (self.sid, "cd-987"),
            (self.sid, self.view()["people"][0]["id"]),
        ]:
            with self.subTest(sid=sid, pid=pid):
                with self.assertRaises(ValueError):
                    self.fetch(sid, pid)
                with self.assertRaises(ValueError):
                    self.act("assign", sid, pid=pid, cohort="Regular users")
        for flags in ({}, {"confirmed": False}, {"confirmed": "false"}):
            with self.assertRaises(ValueError):
                self.act("enrich", pid=PID, **flags)
        self.enrich.assert_not_called()

    def test_legacy_url_requires_lookup_approval_and_persists(self):
        legacy = profile()
        del legacy["profileUrl"]
        self.discover(legacy)
        with self.assertRaises(ValueError):
            self.fetch()
        self.enrich.assert_not_called()
        details = self.fetch(lookup=True)
        self.enrich.assert_called_once()
        self.assertEqual(self.enrich.call_args.args[0], KEY)
        self.assertEqual(self.enrich.call_args.args[1]["id"], PID)
        self.assertGreater(details["fetchedAt"], 0)
        for key, value in result().items():
            if key != "profileUrl":
                self.assertEqual(details[key], value)
        server.initialize(self.path, seed=False)
        self.assertEqual(self.person()["profileUrl"], URL)
        self.assertEqual(self.person()["enrichment"], details)
        self.assertNotIn(KEY, self.path.read_text(encoding="utf-8"))

    def test_cache_is_workspace_wide_but_assignments_are_study_specific(self):
        other = self.create()
        self.discover(profile())
        self.discover(profile(), sid=other)
        self.act("assign", pid=PID, cohort="Regular users")
        details = self.fetch()
        self.assertEqual(self.fetch(), details)
        self.discover(profile())
        self.assertEqual(self.person()["enrichment"], details)
        server.initialize(self.path, seed=False)
        self.assertEqual(self.fetch(other), details)
        self.assertEqual(self.person(other).get("proposedCohort", ""), "")
        self.assertEqual(self.person()["proposedCohort"], "Regular users")
        self.enrich.assert_called_once()

    def test_no_match_is_cached_across_studies_and_restarts(self):
        self.discover(profile())
        self.enrich.side_effect = lambda key, p: dict(
            status="no_match",
            profileUrl=URL,
            headline="",
            summary="",
            jobs=[],
            schools=[],
            skills=[],
        )
        details = self.fetch()
        self.assertEqual(details["status"], "no_match")
        self.assertEqual(self.fetch(), details)
        server.initialize(self.path, seed=False)
        other = self.create()
        self.discover(profile(), sid=other)
        self.assertEqual(self.fetch(other), details)
        self.enrich.assert_called_once()

    def test_concurrent_duplicate_rejected_while_first_request_in_flight(self):
        other = self.create()
        self.discover(profile())
        self.discover(profile(), sid=other)
        entered, release = threading.Event(), threading.Event()

        def blocked(key, p):
            entered.set()
            self.assertTrue(release.wait(5), "Lookup blocked the workspace lock")
            return result()

        self.enrich.side_effect = blocked
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.fetch)
            try:
                self.assertTrue(entered.wait(2))
                duplicate = pool.submit(self.fetch, other)
                with self.assertRaises(ValueError):
                    duplicate.result(timeout=2)
            finally:
                release.set()
            self.assertEqual(first.result(timeout=2), self.fetch(other))
        self.enrich.assert_called_once()

    def test_failure_allows_retry_and_does_not_count_as_interview_evidence(self):
        before = self.view()
        self.discover(profile())
        self.act("assign", pid=PID, cohort="Regular users")
        self.enrich.side_effect = [ValueError("Provider unavailable"), result()]
        with self.assertRaises(ValueError):
            self.fetch()
        self.assertFalse(self.person().get("enrichment"))
        self.assertEqual(self.fetch()["status"], "matched")
        self.assertEqual(self.enrich.call_count, 2)
        after = self.view()
        for key in ("people", "sessions", "reports", "stats", "decisions", "feed"):
            self.assertEqual(before[key], after[key], key)
        self.act("launch", mode="both")
        self.act("advance")
        self.act("begin")
        study = self.view()
        self.assertEqual({row["mode"] for row in study["sessions"]}, {"sim", "live"})
        for key in ("sessions", "reports", "stats"):
            self.assertNotIn(PID, str(study[key]))
            self.assertNotIn("Discovery fixture", str(study[key]))
