"""Local HTTP command flows, always with a disposable ledger and disabled providers."""

import http.client
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import server
import store


class TestIntegration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "fieldwork.csv"
        for ctx in (
            patch.dict(os.environ, FIELDWORK_OFFLINE="1"),
            patch.multiple(server, CSV=self.path, KEY="", DB={}, REV=0),
            patch("providers.urllib.request.urlopen", side_effect=AssertionError("Unexpected network")),
            patch("providers.subprocess.run", side_effect=AssertionError("Unexpected CLI")),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        server.initialize(self.path, seed=False)

    def act(self, action, sid="", **fields):
        return server.command(dict(action=action, id=sid, **fields))

    def view(self, sid):
        return next(s for s in server.snapshot()["studies"] if s["id"] == sid)

    def create(self, mode="both", target=4):
        sid, _ = self.act("create", prompt="How often are protein bars eaten at work in Bengaluru?")
        self.act("save", sid, patch={"batch": 2, "target": target})
        self.act("launch", sid, mode=mode)
        return sid

    def interview(self, sid):
        _, result = self.act("begin", sid)
        pid = result["pid"]
        answers = [
            "Free at the office pantry",
            "I chose an apple when they ran out.",
            "Three times last week.",
            "My employer covered it.",
            "A banana.",
        ]
        for text in answers:
            self.act("reply", sid, pid=pid, text=text)
        p = next(p for p in self.view(sid)["sessions"] if p["id"] == pid)
        self.assertEqual(p["status"], "usable")
        self.assertEqual(p["fields"]["Personal cost"], "₹0")
        self.assertEqual([m["text"] for m in p["transcript"] if m["role"] == "user"], answers)
        self.assertIn("available", p["transcript"][2]["text"])
        with self.assertRaises(ValueError):
            self.act("reply", sid, pid=pid, text="Duplicate final response.")
        return pid

    def replay(self):
        expected = server.snapshot()
        server.initialize(self.path, seed=False)
        actual = server.snapshot()
        for obj in (expected, actual):
            obj.pop("revision", None)
            for s in obj["studies"]:
                for m in s["stats"].values():
                    m.pop("eta", None)
        self.assertEqual(expected, actual)

    def test_context_guide_and_parallel_experiments(self):
        self.assertEqual(server.snapshot()["studies"], [])
        self.act("context", brand="Demo India", context="Bengaluru and Pune\nBrand context")
        sid, _ = self.act("create", prompt="Why aren't Bengaluru workers eating protein bars?")
        other, _ = self.act("create", prompt="What affects a second skincare purchase in Pune?")
        self.act("chat", sid, text="Also include Mumbai, survey 10 people")
        draft = self.view(sid)
        self.assertEqual(draft["target"], 10)
        self.assertEqual(set(draft["geo"]), {"Mumbai", "Bengaluru"})
        q = draft["questions"]
        q.append({"text": "Did you pay for it?", "kind": "conditional", "when": "shop"})
        self.act("save", sid, patch=dict(questions=q, batch=5))
        self.assertEqual(self.view(sid)["questions"], q)
        with self.assertRaises(ValueError):
            self.act("save", sid, patch={"geo": {"Pune": 60}})
        self.assertEqual(self.view(sid)["geo"], draft["geo"])
        self.act("launch", sid, mode="sim")
        self.act("launch", other, mode="sim")
        self.act("pause", other)
        with self.assertRaises(ValueError):
            self.act("advance", other)
        with self.assertRaises(ValueError):
            self.act("save", sid, patch={"target": 8})
        self.act("advance", sid)
        stage = self.view(sid)
        self.assertEqual(stage["stats"]["sim"]["usable"], 5)
        self.assertEqual(len(stage["decisions"]), 1)
        self.assertEqual(stage["decisions"][0]["theme"], "Office availability")
        self.assertEqual(self.view(other)["stats"]["sim"]["usable"], 0)
        self.act("resume", other)
        self.act("advance", other)
        self.act("advance", sid)
        parent = self.view(sid)
        self.assertEqual(parent["status"], "complete")
        self.assertEqual(self.view(other)["status"], "running")
        self.assertIn("n=", parent["reports"]["sim"]["answer"])
        child, _ = self.act("followup", sid, mode="sim", prompt="Which alternative did they choose?")
        follow = self.view(child)
        self.assertEqual(follow["parent"], sid)
        self.assertIn("Simulation", follow["source"])
        self.assertEqual(follow["sessions"], [])
        self.assertEqual(self.view(sid), parent)
        self.assertEqual(server.snapshot()["brand"], "Demo India")
        self.replay()

    def test_live_and_simulation_replay(self):
        sid = self.create()
        self.act("advance", sid)
        self.act("advance", sid)
        self.assertEqual(self.view(sid)["status"], "running")
        _, answer = self.act("ask", sid, mode="live", text="Findings")
        self.assertIn("No usable", answer["text"])
        pid = self.interview(sid)
        self.act("ask", sid, mode="live", text="pantry")
        self.act("assist", sid, task="report", mode="sim", text="Findings")
        self.act("assist", sid, task="director", mode="live", text="Review")
        current = self.view(sid)
        self.assertEqual(current["stats"]["live"]["usable"], 1)
        self.assertEqual(current["stats"]["sim"]["usable"], 4)
        self.assertTrue(all(row["pid"] == pid for row in current["reports"]["live"]["findings"]))
        self.assertTrue(all(row["pid"] != pid for row in current["reports"]["sim"]["findings"]))
        self.assertIn(pid, current["qa"][-3]["text"])
        self.assertEqual(current["qa"][-1]["mode"], "sim")
        self.assertEqual(current["feed"][-1]["mode"], "live")
        self.assertIn("session", {r["kind"] for r in store.read(self.path)})
        self.replay()

    def test_self_report_and_director_probe(self):
        sid = self.create("live", 4)
        for _ in range(2):
            self.interview(sid)
        row = self.view(sid)
        self.assertEqual(row["decisions"][-1]["mode"], "live")
        with self.assertRaises(ValueError):
            self.act("begin", sid, demographics=dict(cohort="Unsupported"))
        _, result = self.act(
            "begin", sid, demographics=dict(city="Bengaluru", income="₹5–15L", cohort="Regular users")
        )
        for text in ["Bought a bar at the gym", "Twice this week", "Paid ₹90 myself", "Bananas"]:
            self.act("reply", sid, pid=result["pid"], text=text)
        p = self.view(sid)["sessions"][-1]
        self.assertEqual(p["transcript"][-1]["text"], row["decisions"][-1]["probe"])
        self.assertEqual(p["income"], "₹5–15L")
        self.act("reply", sid, pid=p["id"], text="I brought one from home.")
        coverage = self.view(sid)["stats"]["live"]["coverage"]
        self.assertEqual(
            {c["name"]: c["usable"] for c in coverage if c["usable"]},
            {"Regular users": 1, "Unassigned": 2},
        )
        self.replay()

    def test_live_finishes_first(self):
        sid = self.create("both", 2)
        for _ in range(2):
            self.interview(sid)
        self.assertEqual(self.view(sid)["status"], "running")
        with self.assertRaises(ValueError):
            self.act("begin", sid)
        self.act("advance", sid)
        self.assertEqual(self.view(sid)["status"], "complete")
        self.replay()

    def test_volunteer_exit_and_pause(self):
        sid = self.create("live", 2)
        _, r = self.act("begin", sid)
        self.act("pause", sid)
        with self.assertRaises(ValueError):
            self.act("reply", sid, pid=r["pid"], text="answer")
        self.act("stop", sid, pid=r["pid"])
        self.act("resume", sid)
        for _ in range(2):
            self.interview(sid)
        s = self.view(sid)
        self.assertEqual((s["status"], s["stats"]["live"]["withdrawn"]), ("complete", 1))
        self.assertEqual(s["stats"]["sim"]["invited"], 0)
        self.replay()

    def test_discovery_separate_from_fictional_people(self):
        sid, _ = self.act("create", prompt="Investigate cold brew in Mumbai")
        with self.assertRaises(ValueError):
            self.act("discover", sid, limit=1)
        self.act("connect", key="TEST_ONLY_NO_NETWORK")
        profile = {"id": "cd-test", "name": "External participant", "income": "Unverified"}
        with patch("providers.discover", return_value=[profile]) as mock_search:
            self.act("discover", sid, query="Mumbai professionals", limit=1)
            mock_search.assert_called_once_with(
                "TEST_ONLY_NO_NETWORK", "Mumbai professionals", 1, ["Mumbai"]
            )
        self.act("launch", sid, mode="sim")
        self.act("advance", sid)
        s = self.view(sid)
        self.assertEqual(s["profiles"], [profile])
        self.assertNotIn("External participant", str(s["sessions"]))
        self.assertNotIn("TEST_ONLY_NO_NETWORK", self.path.read_text(encoding="utf-8"))
        self.replay()

    def test_http_state_and_validation(self):
        try:
            httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        except PermissionError:
            self.skipTest("Sandbox denies opening a loopback listener. Run with local networking.")
        thread = threading.Thread(
            target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        thread.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        conn = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
        self.addCleanup(conn.close)

        def request(action=None, origin=None):
            if action is None:
                conn.request("GET", "/api/state")
            else:
                headers = {"Content-Type": "application/json"}
                if origin:
                    headers["Origin"] = origin
                conn.request("POST", "/api/action", json.dumps(action), headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())

        payload = {"action": "create", "prompt": "First impressions of skincare in Pune"}
        self.assertEqual(request(payload, "https://example.org")[0], 403)
        self.assertEqual(request({"action": "unknown"})[0], 400)
        self.assertEqual(request()[1]["studies"], [])
        status, data = request(payload)
        self.assertEqual(status, 200)
        self.assertEqual(data["state"], request()[1])
        self.assertFalse(data["state"]["codex"])
        self.assertEqual(data["state"]["studies"][0]["id"], data["id"])
