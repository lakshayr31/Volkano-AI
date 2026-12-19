"""Exercise the study workflow through server.command with a disposable, offline ledger."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
import store


PROMPT = "What drives cold brew purchases in Pune?"


def design():
    return dict(
        text="Compare repeat orders with first orders.",
        objective="What changes after a first cold brew order?",
        methodology="Compare two buyer groups using recent purchases.",
        hypotheses=["Packaging changes repeat orders."],
        target=2,
        batch=2,
        cohorts=[dict(name="First order", target=1), dict(name="Repeat", target=1)],
        questions=[
            dict(text="Tell me about your last order.", kind="required"),
            dict(text="What did you choose next?", kind="optional"),
        ],
        query="Professionals in Pune",
    )


class FlowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "research.csv"
        for ctx in (
            patch.dict(os.environ, FIELDWORK_OFFLINE="1"),
            patch.multiple(
                server,
                DB={},
                REV=0,
                CSV=self.path,
                ENV_FILE=self.path.with_suffix(".env"),
                KEY="fixture-only",
                TELEGRAM=None,
            ),
            patch("providers.urllib.request.urlopen", side_effect=AssertionError("No network")),
            patch("providers.subprocess.run", side_effect=AssertionError("No CLI")),
            patch("providers.enrich", side_effect=AssertionError("Unexpected enrichment")),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.codex = self.mock("providers.codex")
        self.discover = self.mock("providers.discover")
        self.thread = self.mock("server.threading.Thread")
        server.initialize(self.path, seed=False)
        self.sid, _ = server.command(dict(action="create", staged=True, prompt=PROMPT))

    def mock(self, name):
        ctx = patch(name, autospec=True)
        self.addCleanup(ctx.stop)
        return ctx.start()

    def act(self, action, **data):
        return server.command(dict(action=action, id=self.sid, **data))[1]

    def view(self):
        return server.snapshot()["studies"][0]

    def replay(self):
        stored = store.materialize(store.read(self.path))
        self.assertEqual(stored, server.DB)
        return stored["studies"][0]

    def run_job(self):
        # Run the captured worker synchronously. No sleeps or race with fixture teardown.
        self.thread.return_value.start.assert_called()
        job = self.thread.call_args.kwargs
        job["target"](*job["args"])

    def ready(self):
        self.codex.side_effect = [dict(text="Ready.", ready=True), design()]
        self.run_job()
        self.assertEqual(self.view()["phase"], "methodology")
        self.codex.side_effect = None
        self.codex.reset_mock()

    def test_no_template_and_no_downstream_writes_until_planned(self):
        first = store.read(self.path)[1]["data"]
        self.assertEqual(first["chat"], [dict(role="user", text=PROMPT)])
        for field in ("hypotheses", "questions", "people", "cohorts", "roles", "query"):
            self.assertFalse(first[field])
        self.assertEqual(self.view()["strategies"], [])
        for phase in ("brief", "drafting"):
            self.assertEqual(self.view()["phase"], phase)
            for action in ("brief", "save", "review_plan", "launch", "discover_many", "begin"):
                with self.subTest(phase=phase, action=action), self.assertRaises(ValueError):
                    self.act(action)
            if phase == "brief":
                self.act("methodology")
        self.codex.assert_not_called()
        self.discover.assert_not_called()
        self.assertEqual(self.replay()["sessions"], [])

    def test_force_draft_supersedes_inflight_clarification(self):
        def slow_reply(*args):
            self.act("methodology", text="Include recent online orders.")
            return dict(text="Discard this outdated question.", ready=False)

        self.codex.side_effect = slow_reply
        self.run_job()
        self.assertEqual(self.view()["phase"], "drafting")
        self.codex.side_effect = [design()]
        self.run_job()
        s = self.replay()
        self.assertEqual(
            [m["text"] for m in s["chat"]],
            [PROMPT, "Include recent online orders.", design()["text"]],
        )
        self.assertEqual(s["methodology"], design()["methodology"])
        self.assertEqual([c.args[0] for c in self.codex.call_args_list], ["brief", "design"])
        with self.assertRaises(ValueError):
            self.act("methodology")

    def test_ready_reply_automatically_drafts_without_a_second_submit(self):
        self.codex.side_effect = [
            dict(text="Which orders?", ready=False),
            dict(text="Understood.", ready=True),
            design(),
        ]
        self.run_job()
        self.assertEqual(self.view()["chat"][-1]["text"], "Which orders?")
        self.act("brief", text="Orders placed via apps.")
        self.run_job()
        s = self.replay()
        self.assertEqual((s["phase"], s["ai"]), ("methodology", "ready"))
        self.assertEqual(s["questions"][0]["text"], design()["questions"][0]["text"])
        self.assertEqual(
            self.codex.call_args.args[1]["chat"][-2]["text"], "Orders placed via apps."
        )

    def test_three_clarifications_cap_the_conversation(self):
        self.codex.side_effect = [dict(text="Clarify?", ready=False)] * 3 + [design()]
        self.run_job()
        for reply in ("Repeat orders", "Pune", "Last month"):
            self.act("brief", text=reply)
            self.run_job()
        self.assertEqual([c.args[0] for c in self.codex.call_args_list], ["brief"] * 3 + ["design"])
        self.assertEqual(self.replay()["phase"], "methodology")

    def test_failed_steps_retry_without_duplicate_user_turns_or_placeholder_guide(self):
        self.codex.side_effect = [
            ValueError("offline"),
            dict(text="Ready.", ready=True),
            dict(text="Missing guide"),
            design(),
        ]
        self.run_job()
        for stage in ("brief", "methodology"):
            s = self.view()
            self.assertTrue(s["briefError"])
            self.assertEqual(s["briefErrorStage"], stage)
            self.assertFalse(s["questions"])
            self.act(stage, text="")
            self.run_job()
        s = self.replay()
        self.assertFalse(s["briefError"])
        self.assertEqual([m["text"] for m in s["chat"] if m["role"] == "user"], [PROMPT])

    def test_restart_preserves_retry_stage(self):
        self.act("methodology")
        server.initialize(self.path, seed=False)
        s = self.view()
        self.assertTrue(s["briefError"])
        self.assertEqual(s["briefErrorStage"], "methodology")
        self.run_job()
        self.codex.assert_not_called()
        self.assertEqual(self.replay()["phase"], "brief")

    def test_review_validates_suggestions_and_waits_for_explicit_save(self):
        self.ready()
        prior = self.view()
        item = dict(
            kind="question", index=0, text="What happened on your last order?", reason="Neutral"
        )
        self.codex.return_value = dict(
            text="Improve recall.",
            items=[
                item,
                dict(item, index=20),
                dict(item, text="Same row again"),
                dict(item, kind="hypothesis", text="x" * 501),
                dict(
                    item, kind="hypothesis", index=-1, text="Delivery time affects repeat orders."
                ),
            ],
        )
        review = self.act("review_plan")
        self.assertEqual(review["engine"], "Codex")
        self.assertEqual([x["kind"] for x in review["items"]], ["question", "hypothesis"])
        self.assertEqual(review, self.replay()["planReview"])
        self.assertEqual(self.view()["questions"], prior["questions"])
        questions = prior["questions"]
        questions[0]["text"] = item["text"]
        self.act("save", patch=dict(questions=questions))
        saved = self.replay()
        self.assertIsNone(saved["planReview"])
        self.assertEqual(saved["hypotheses"], prior["hypotheses"])
        self.assertEqual(saved["questions"], questions)
        self.codex.side_effect = ValueError("offline")
        self.assertEqual(self.act("review_plan")["engine"], "Local")

    def test_review_discards_stale_suggestions(self):
        self.ready()

        def revise(*args):
            self.act("save", patch=dict(objective="Study the next order."))
            return dict(text="Stale review", items=[])

        self.codex.side_effect = revise
        with self.assertRaisesRegex(ValueError, "changed"):
            self.act("review_plan")
        self.assertFalse(self.replay().get("planReview"))

    def test_shared_limit_deduplication_and_atomic_assignment(self):
        self.ready()
        searches = [dict(strategy=k) for k in ("baseline", "interest", "comparison")]
        for invalid, cap in [
            (searches * 2, 10),
            (searches, 2),
            (searches[:1] * 2, 5),
            (searches, 101),
        ]:
            with self.assertRaises(ValueError):
                self.act("discover_many", searches=invalid, limit=cap)
        self.discover.assert_not_called()
        first, second = dict(id="cd-1"), dict(id="cd-2")
        self.discover.side_effect = [[first], [first, second], []]
        result = self.act("discover_many", searches=searches, limit=8)
        self.assertEqual(result, dict(count=3, added=2, errors=[]))
        self.assertEqual([c.args[2] for c in self.discover.call_args_list], [3, 3, 2])
        s = self.view()
        self.assertEqual([run["added"] for run in s["discoveryRuns"]], [1, 1, 0])
        self.assertEqual(s["query"], design()["query"])
        self.assertEqual(
            [m["strategy"] for m in s["profiles"][0]["matches"]], ["baseline", "interest"]
        )
        with self.assertRaises(ValueError):
            self.act("assign_many", pids=["cd-1", "cd-999"], cohort="Repeat")
        self.assertEqual(self.view()["profiles"], s["profiles"])
        result = self.act("assign_many", pids=["cd-1", "cd-2", "cd-2"], cohort="Repeat")
        self.assertEqual(result["count"], 2)
        self.assertEqual([p["proposedCohort"] for p in self.replay()["profiles"]], ["Repeat"] * 2)
        self.assertEqual(self.view()["sessions"], [])

    def test_credit_error_stops_remaining_searches_and_keeps_earlier_results(self):
        self.ready()
        self.discover.side_effect = [[dict(id="cd-1")], ValueError("Insufficient credits")]
        searches = [dict(strategy=k) for k in ("baseline", "interest", "comparison")]
        result = self.act("discover_many", searches=searches, limit=30)
        self.assertEqual(self.discover.call_count, 2)
        self.assertEqual(result["added"], 1)
        self.assertIn("interest", result["errors"][0])
        self.assertEqual(len(self.replay()["profiles"]), 1)

    def test_manual_telegram_contact_is_not_a_prospect_or_an_interview(self):
        self.ready()
        contact = self.act("add_contact", name="Fixture", username="@test_fixture", cohort="Repeat")
        for invalid in ("@TEST_FIXTURE", "invalid name"):
            with self.assertRaises(ValueError):
                self.act("add_contact", name="Other", username=invalid)
        s = self.replay()
        self.assertEqual(
            s["contacts"],
            [dict(id=contact["id"], name="Fixture", username="test_fixture", cohort="Repeat")],
        )
        self.assertFalse(s["sessions"] or s["profiles"])
        self.discover.assert_not_called()
        self.codex.assert_not_called()
        self.act("launch", mode="live")
        self.act("begin", contactId=contact["id"])
        with self.assertRaises(ValueError):
            self.act("begin", contactId=contact["id"])
        p = self.replay()["sessions"][0]
        self.assertEqual((p["contactId"], p["name"]), (contact["id"], "Fixture"))
        self.assertFalse(p["aiConsent"])

    def test_consent_redaction_and_single_adaptive_turn(self):
        self.ready()
        self.act("launch", mode="live")
        local = self.act("begin", adaptive=False)["pid"]
        self.act("reply", pid=local, text="I chose it for the price.")
        self.codex.assert_not_called()
        self.assertEqual(self.view()["sessions"][0]["transcript"][-1]["engine"], "Local")
        self.codex.return_value = dict(text="What did you notice?", reason="Clarify the delivery.")
        pid = self.act("begin", adaptive=True, name="Private Fixture")["pid"]
        self.act("reply", pid=pid, text="A package came. My email is example@example.test.")
        self.codex.assert_called_once()
        task, brief, _ = self.codex.call_args.args
        self.assertEqual(task, "probe")
        self.assertNotIn("Private Fixture", str(brief))
        self.assertNotIn("example@example.test", str(brief))
        self.assertIn("[removed]", brief["turns"][-1]["text"])
        question = self.view()["sessions"][1]["transcript"][-1]
        self.assertTrue(question["adaptive"])
        self.assertEqual(question["engine"], "Codex")
        self.assertEqual(question["reason"], "Clarify the delivery.")
        self.act("reply", pid=pid, text="The wrapper broke.")
        self.act("reply", pid=pid, skip=True)
        self.codex.assert_called_once()
        self.assertEqual(self.replay()["sessions"][1]["status"], "usable")

    def test_running_simulation_can_add_volunteers_without_resetting_interviews(self):
        self.ready()
        self.act("launch", mode="sim")
        initial = self.view()["sessions"]
        self.assertTrue(initial)
        self.act("enable_live")
        self.assertEqual(self.view()["sessions"], initial)
        self.act("begin", adaptive=False)
        self.act("advance")
        s = self.replay()
        self.assertEqual((s["status"], s["mode"]), ("running", "both"))
        self.assertEqual([p["status"] for p in s["sessions"] if p["mode"] == "live"], ["active"])

    def test_probe_failure_and_repeated_question_fall_back_to_the_guide(self):
        self.ready()
        guide = self.view()["questions"]
        branch = dict(
            text="What did you do after the delay?", kind="conditional", when="delay, late"
        )
        self.act("save", patch=dict(questions=[guide[0], branch, guide[1]]))
        self.act("launch", mode="live")
        self.codex.side_effect = [ValueError("offline"), dict(text=guide[1]["text"])]
        first = self.act("begin", adaptive=True)["pid"]
        self.act("reply", pid=first, text="My order was late.")
        response = self.view()["sessions"][0]["transcript"][-1]
        self.assertEqual((response["engine"], response["text"]), ("Branch", branch["text"]))
        second = self.act("begin", adaptive=True)["pid"]
        self.act("reply", pid=second, text="It arrived on time.")
        response = self.replay()["sessions"][1]["transcript"][-1]
        self.assertEqual(response["text"], guide[1]["text"])
        self.assertFalse(response.get("adaptive"))
        self.assertEqual(self.codex.call_count, 2)

    def test_volunteer_withdrawal_during_probe_wins(self):
        self.ready()
        self.act("launch", mode="live")
        pid = self.act("begin", adaptive=True)["pid"]

        def withdraw(*args):
            self.act("stop", pid=pid)
            return dict(text="What did you notice?")

        self.codex.side_effect = withdraw
        with self.assertRaises(ValueError):
            self.act("reply", pid=pid, text="Late reply.")
        p = self.replay()["sessions"][0]
        self.assertEqual(p["status"], "withdrawn")
        self.assertEqual(len(p["transcript"]), 1)

    def test_live_after_simulation_and_mode_scoped_director_evidence(self):
        self.ready()
        with self.assertRaises(ValueError):
            self.act("enable_live")
        self.act("launch", mode="sim")
        self.act("advance")
        s = self.view()
        self.assertEqual(s["status"], "complete")
        sim = next(p["id"] for p in s["sessions"] if p["status"] == "usable")
        self.act("enable_live")
        self.assertEqual(self.view()["mode"], "both")
        with self.assertRaises(ValueError):
            self.act("enable_live")
        live = self.act("begin")["pid"]
        self.act("reply", pid=live, text="I picked cold brew from a cafe.")
        self.act("reply", pid=live, text="I went back to filter coffee.")
        pending = self.act("begin")["pid"]
        self.assertEqual(self.view()["stats"]["live"]["usable"], 1)
        self.assertEqual(self.view()["stats"]["sim"]["usable"], 2)
        self.codex.return_value = dict(
            text="Compare alternatives.",
            findings=["A switch to filter coffee."],
            gaps=["Only one buyer."],
            next="What prompted the switch?",
            ids=[live, sim, pending],
        )
        review = self.act("assist", task="director", mode="live")
        sections = review["sections"]
        self.assertEqual(sections["ids"], [live])
        for key in ("findings", "gaps", "next"):
            self.assertEqual(sections[key], self.codex.return_value[key])
        self.assertEqual(self.replay()["feed"][-1]["sections"], sections)
        sim_review = self.act("assist", task="director", mode="sim")["sections"]
        self.assertEqual(sim_review["ids"], [sim])
        self.assertRegex(sim_review["gaps"][0].lower(), "fiction|simulat")
        self.codex.side_effect = ValueError("offline")
        fallback = self.act("assist", task="director", mode="live")
        self.assertEqual(fallback["engine"], "Local rules")
        self.assertTrue(fallback["sections"]["findings"])
        self.assertNotIn(sim, self.replay()["feed"][-1]["sections"]["ids"])
