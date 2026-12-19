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
            patch.multiple(
                server, CSV=self.path, ENV_FILE=self.path.parent / ".env", KEY="", DB={}, REV=0
            ),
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

    def test_strategies_preserve_design_and_match_history(self):
        sid, _ = self.act("create", prompt="Why do people buy protein bars in Bengaluru?")
        self.act("connect", key="TEST_ONLY_NO_NETWORK")
        first = self.view(sid)
        self.assertEqual([x["id"] for x in first["strategies"]], ["baseline", "interest", "comparison"])
        person = dict(id="cd-123", name="Fixture", cohort="Unscreened")
        with patch("providers.discover", side_effect=[[person], [person], []]) as search:
            with self.assertRaises(ValueError):
                self.act("discover", sid, strategy="missing")
            for name in ("baseline", "interest", "comparison"):
                self.act("discover", sid, strategy=name, query=f"Edited {name}")
            self.assertEqual(search.call_count, 3)
        current = self.view(sid)
        self.assertEqual(current["query"], first["query"])
        self.assertEqual(len(current["profiles"]), 1)
        self.assertEqual(
            [m["strategy"] for m in current["profiles"][0]["matches"]], ["baseline", "interest"]
        )
        self.assertEqual([r["added"] for r in current["discoveryRuns"]], [1, 0, 0])
        self.assertEqual(current["sessions"], [])
        self.replay()

    def test_batch_search_requires_exact_volunteer_source(self):
        sid = self.create()
        self.act("connect", key="TEST_ONLY_NO_NETWORK")
        self.act("advance", sid)
        self.interview(sid)
        self.interview(sid)
        by_mode = {d["mode"]: d for d in self.view(sid)["decisions"]}
        decision = by_mode["live"]
        query = decision["proposal"]["queries"][0]["query"]
        args = dict(strategy="batch", query=query, decision=decision["pid"], option=0)
        with patch("providers.discover", return_value=[dict(id="cd-789", name="Fixture")]) as search:
            for bad in [
                dict(decision=by_mode["sim"]["pid"]),
                dict(query="Replaced"),
                dict(option=-1),
                dict(limit=2),
            ]:
                with self.assertRaises(ValueError):
                    self.act("discover", sid, **{**args, **bad})
            search.assert_not_called()
            self.act("discover", sid, **args)
            search.assert_called_once_with("TEST_ONLY_NO_NETWORK", query, 1, ["Bengaluru"])
        current = self.view(sid)
        match = current["profiles"][0]["matches"][0]
        self.assertEqual(match["decision"], decision["pid"])
        self.assertNotIn(decision["quote"], str(match))
        self.assertEqual(current["stats"]["live"]["usable"], 2)
        self.replay()

    def test_codex_proposals_survive_search_during_design_then_refresh_on_edit(self):
        sid, _ = self.act("create", prompt="How are protein bars used in Bengaluru?")
        self.act("connect", key="TEST_ONLY_NO_NETWORK")
        original = self.view(sid)
        paths = original["strategies"]
        paths[0]["title"] = "Office architects"
        paths[0]["query"] = "Architects in Bengaluru"
        groups = original["cohorts"]
        groups[0]["name"] = "Updated group"

        def generate(*args):
            self.act("discover", sid, strategy="baseline")
            return dict(text="Ready", query="Professionals", strategies=paths, cohorts=groups)

        with (
            patch("providers.discover", return_value=[dict(id="cd-1")]),
            patch("providers.codex", side_effect=generate),
        ):
            self.act("assist", sid, task="audience", text="Compare office architects")
        after = self.view(sid)
        self.assertEqual(after["strategies"][0]["title"], "Office architects")
        self.assertEqual(after["profiles"][0]["id"], "cd-1")
        self.act("save", sid, patch={"geo": {"Pune": 100}})
        self.assertIn("Pune", self.view(sid)["strategies"][0]["query"])
        self.replay()

    def test_telegram_interviews(self):
        sid = self.create("live")
        with patch.dict(os.environ, TELEGRAM_BOT_TOKEN="fixture"):
            bot = server.telegram_bot.Bot(self.path, server.interview_turn, server.telegram_study)
        with patch.object(server, "TELEGRAM", bot):
            self.assertEqual(self.view(sid)["telegramUrl"], "https://t.me/volcanointerviewbot?start=" + sid)

        def send(uid, text, chat=101):
            with patch.object(bot, "call") as call:
                bot.handle(dict(update_id=uid, message=dict(chat=dict(id=chat, type="private"), text=text)))
                self.assertEqual(call.call_args.kwargs["chat_id"], chat)
                return call.call_args.kwargs["text"]

        welcome = send(1, "/start " + sid)
        self.assertIn("Volkano-AI, a research company", welcome)
        self.assertIn(self.view(sid)["title"], welcome)
        self.assertIn("only for research", welcome)
        self.assertIn("external AI service", welcome)
        self.assertNotIn("OpenAI", welcome)
        self.assertFalse(self.view(sid)["sessions"])
        first = send(2, "/agree")
        self.assertEqual(first, send(2, "/agree"))
        self.assertIn("Reply Yes", send(3, "/start", 202))
        self.assertEqual(first, send(4, "/agree", 202))
        probe = send(5, "Free at the office pantry")
        self.assertIn("available at work", probe)
        server.initialize(self.path, seed=False)
        self.assertEqual(probe, send(5, "Free at the office pantry"))
        self.assertEqual(probe, send(6, "/resume"))
        self.assertIn("stopped", send(7, "/stop", 202))
        self.assertEqual([len(p["transcript"]) for p in self.view(sid)["sessions"]], [3, 1])
        for uid, answer in enumerate(["I chose an apple when they ran out.", "Three times last week.",
                                      "My employer covered it.", "A banana."], 8):
            reply = send(uid, answer)
        self.assertIn("complete", reply)
        self.assertEqual(send(uid, answer), reply)
        sessions = self.view(sid)["sessions"]
        self.assertEqual([p["status"] for p in sessions], ["usable", "withdrawn"])
        self.assertNotIn("telegramKey", sessions[0])
        self.assertEqual(self.view(sid)["stats"]["live"]["usable"], 1)

    def test_voice_and_telegram_share_cohort(self):
        sid = self.create("live")
        invite = sid + "_c0"
        code, _ = server.telegram_study(invite)
        group = self.view(sid)["cohorts"][0]["name"]
        data = dict(channel="telegram", session_id="chat", invite_code=code, update_id=1, consent=True)
        server.interview_turn(data)
        for n, answer in enumerate(["Free at the office pantry", "I ate a banana instead.",
                                    "Three times last week.", "My employer covered it.", "A banana."], 2):
            server.interview_turn(dict(data, response=answer, update_id=n))
        payload = dict(id=sid, cid="conv_test", invite=invite, turns=[
            dict(role="agent", message="Where did you get one?"),
            dict(role="user", message="At our office pantry downstairs.")])
        saved = server.save_voice(payload)
        self.assertTrue(server.save_voice(payload)["duplicate"])
        self.assertEqual(self.view(sid)["voiceGroups"][0]["count"], 1)
        self.act("reviewVoice", sid, pid=saved["pid"], accept=True)
        server.initialize(self.path, seed=False)
        combined = self.view(sid)["voiceGroups"][0]
        self.assertEqual((combined["name"], combined["count"], combined["voice"], combined["telegram"]),
                         (group, 2, 1, 1))
        self.assertNotIn("downstairs", combined["url"])
        self.assertIn("var_cohort_insights=", combined["url"])
        self.assertEqual(self.view(sid)["voiceGroups"][1]["count"], 0)
        with self.assertRaises(ValueError):
            server.save_voice(dict(payload, invite=sid + "_c1"))

    def test_voice_remote_sync(self):
        sid = self.create("live")
        sample = dict(agent_id=server.voice.AGENT, status="done")
        listing = dict(conversations=[dict(sample, conversation_id="conv_" + str(i)) for i in range(4)])
        def call(code, answer, local=False):
            return dict(sample, conversation_initiation_client_data=dict(dynamic_variables=dict(
                volkano_invite=code, volkano_local=local)), transcript=[
                    dict(role="user", message=answer), dict(role="agent", message="When?"),
                    dict(role="user", message="Yesterday after lunch")])
        with patch("voice.key", return_value="test"), patch("voice.get", side_effect=[
                listing, call(sid, "No"), call("other", "Yes"), call(sid, "Yes", True),
                call(sid + "_c0", "Yes.")]):
            self.assertIn("1 new", server.sync_voice())
        s = self.view(sid)
        self.assertEqual(len(s["sessions"]), 1)
        self.assertEqual(s["sessions"][0]["status"], "review")
        self.act("reviewVoice", sid, pid=s["sessions"][0]["id"], accept=False)
        self.assertEqual(self.view(sid)["stats"]["live"]["usable"], 0)

    def test_telegram_plain_consent_and_generated_probe(self):
        sid = self.create("live")
        with patch.dict(os.environ, TELEGRAM_BOT_TOKEN="fixture"):
            bot = server.telegram_bot.Bot(self.path, server.interview_turn, server.telegram_study)
        bot.message("chat", 1, "/start " + sid)
        bot.message("chat", 2, "No")
        self.assertFalse(self.view(sid)["sessions"])
        bot.message("chat", 3, "/start " + sid)
        bot.message("chat", 4, "Yes")
        question = "What made you choose that shop?"
        with patch("providers.codex", return_value={"text": question}) as model:
            reply = bot.message("chat", 5, "I went to the shop downstairs.")
            self.assertIn(question, reply)
            self.assertEqual(reply, bot.message("chat", 5, "I went to the shop downstairs."))
            self.assertNotIn(question, bot.message("chat", 6, "It was close."))
            model.assert_called_once()

    def test_telegram_study_rules(self):
        sid = self.create("sim")
        with self.assertRaises(ValueError):
            server.telegram_study(sid)
        sid = self.create("live")
        payload = dict(channel="telegram", session_id="abc", update_id=1, invite_code=sid)
        with self.assertRaisesRegex(ValueError, "Consent"):
            server.interview_turn(payload)
        server.interview_turn(dict(payload, consent=True))
        self.act("pause", sid)
        with self.assertRaises(ValueError):
            server.interview_turn(dict(payload, response="test", update_id=2))
        self.assertTrue(server.interview_turn(dict(payload, action="stop", update_id=3))["stopped"])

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
        sid = data["id"]
        self.act("launch", sid, mode="live")
        body = dict(channel="telegram", invite_code=sid, session_id="chat", consent=True, update_id=21)
        for update in [body, dict(body, update_id=22, response="The office pantry was empty.")]:
            conn.request("POST", "/api/interview/respond", json.dumps(update),
                         {"Content-Type": "application/json"})
            res = conn.getresponse()
            self.assertEqual(res.status, 200)
            answer = json.loads(res.read())
            self.assertTrue(answer["next_question"])
            self.assertNotIn("state", answer)
        self.assertIn("available at work", answer["next_question"])
