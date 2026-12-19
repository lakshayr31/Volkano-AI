"""Isolated ledger and simulated interview tests; no outbound connections."""

import copy
import csv
import tempfile
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import research
import store


def study(topic="protein bars", target=30, mode="sim"):
    return dict(
        id="trial",
        mode=mode,
        topic=topic,
        target=target,
        batch=min(target, 10),
        geo={"Bengaluru": 60, "Pune": 40},
        age={"18–24": 50, "25+": 50},
        income={"Under ₹5L": 20, "₹5L+": 80},
        status="running",
        hypotheses=["Price affects purchases", "Taste creates a barrier", "Other"],
        cohorts=[
            dict(name="Occasional", target=target // 2, reason="Frequency"),
            dict(name="Regular", target=target - target // 2, reason="Habits"),
        ],
        sessions=[],
        feed=[],
        decisions=[],
        questions=[
            dict(text=t, kind="required")
            for t in ("Where did you last get it?", "How often?", "Who paid?", "What alternative?")
        ],
    )


def live(pid="v1", text="I pay full price.", status="usable"):
    return dict(
        id=pid,
        mode="live",
        status=status,
        started=100,
        ended=110,
        cohort="Regular",
        transcript=[dict(role="assistant", text="Who paid?"), dict(role="user", text=text)],
    )


def run(s, max_turns=500):
    for i in range(max_turns):
        update = research.tick(s, 100 + i * 1.5)
        if not update:
            return
        s.update(update)
        assert sum(p["status"] == "active" and p["mode"] == "sim" for p in s["sessions"]) <= 4
    raise AssertionError("Simulation did not settle")


class TestStore(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "trial.csv"

    def test_incremental_session_order_and_multiline_history(self):
        self.assertEqual(store.read(self.path), [])
        lines = 'Say, "यह क्या है?"\n₹99, ₹180'
        events = [
            dict(id="", kind="context", data={"brand": "Bengaluru", "context": lines}),
            dict(id="x", kind="create", data=dict(id="x", sessions=[], title="Original")),
            dict(id="y", kind="create", data=dict(id="y", sessions=[])),
            dict(id="x", kind="session", data=live(status="active")),
            dict(id="x", kind="session", data=live("v2")),
            dict(id="x", kind="session", data=live(text=lines)),
            dict(id="x", kind="patch", data=dict(title="Updated", chat=[{"text": lines}])),
            dict(id="x", kind="audit", data={"text": "a" * 160000}),
        ]
        self.assertEqual(len(store.append(self.path, events)), 8)
        history = store.read(self.path)
        self.assertEqual((history[3]["participant_id"], history[3]["mode"]), ("v1", "live"))
        data = store.materialize(history)
        first, second = data["studies"]
        self.assertEqual(first["title"], "Updated")
        self.assertEqual(first["sessions"], [live(text=lines), live("v2")])
        self.assertEqual(second["sessions"], [])
        self.assertEqual(data["context"], first["chat"][0]["text"])
        self.assertEqual(history[1]["data"]["sessions"], [])
        self.assertEqual(history[3]["data"]["status"], "active")

    def test_parallel_retries(self):
        event = {"id": "x", "event_id": "once", "kind": "create", "data": {}}
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(
                pool.map(
                    lambda i: store.append(
                        self.path, [event, dict(id="x", kind="message", data={"i": i})]
                    ),
                    range(10),
                )
            )
        self.assertEqual(sum(map(len, ids)), 11)
        self.assertEqual(len(store.read(self.path)), 11)

    def test_malformed_rows_reported(self):
        self.path.write_text("invalid\n")
        with self.assertRaisesRegex(ValueError, "header"):
            store.read(self.path)
        with self.path.open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(store.FIELDS)
            writer.writerow(["malformed"])
        with self.assertRaisesRegex(ValueError, "line 2"):
            store.read(self.path)

    def test_invalid_changes(self):
        with self.assertRaises(ValueError):
            store.append(self.path, [dict(kind="session", id="x", data=live(), participant_id="y")])
        with self.assertRaises(ValueError):
            store.materialize([dict(kind="patch", id="x", data={})])


class TestResearch(unittest.TestCase):
    def test_guide_scenarios_rotate_within_cohort_and_skip_conditionals(self):
        s = study("cycling helmets", 12)
        s["batch"] = 6
        s["questions"] = [
            dict(text="Where do you cycle?", kind="required"),
            dict(text="Which road?", kind="conditional", when="road|outdoors"),
            dict(text="Why did you choose that helmet?", kind="required"),
        ]
        s["scenarios"] = []
        for group in ("Regular", "Occasional"):
            s["scenarios"].extend(
                [
                    dict(
                        cohort=group,
                        answers=[
                            group + " road rides",
                            "FC Road in Pune",
                            "The alternative was too expensive.",
                        ],
                    ),
                    dict(
                        cohort=group,
                        answers=[
                            group + " trail rides",
                            "Hidden answer",
                            "The helmet fit is comfortable.",
                        ],
                    ),
                ]
            )
        run(s)
        metrics = research.metrics(s, "sim", 300)
        self.assertEqual(metrics["usable"], 12)
        self.assertGreater(metrics["rejected"], 0)
        for group in ("Regular", "Occasional"):
            valid = sorted(
                (p for p in s["sessions"] if p["cohort"] == group and p["status"] == "usable"),
                key=lambda row: row["slot"],
            )
            self.assertEqual(
                [p["fields"]["Q1"] for p in valid], [group + " road rides", group + " trail rides"] * 3
            )
            self.assertEqual(sum("Q2" in p["fields"] for p in valid), 3)
            self.assertTrue(all("Q3" in p["fields"] for p in valid))
        self.assertNotIn("Hidden answer", str(s["sessions"]))
        self.assertTrue(
            all(
                "Comparison" in p["fields"]
                for p in s["sessions"]
                if p["status"] == "usable" and p["batch"] == 2
            )
        )
        self.assertGreaterEqual(metrics["hypotheses"][0]["support"], 6)

    def test_missing_or_invalid_scenario_uses_local_script(self):
        s = study("protein bars", 6)
        s["scenarios"] = [dict(cohort="Regular", answers=["Skip"] * 4)]
        run(s)
        self.assertIn("pantry", str(s["sessions"]))
        self.assertEqual(research.metrics(s, "sim", 300)["usable"], 6)

    def test_complete_recruitment_and_revision(self):
        s = study()
        s["profiles"] = [{"id": "real", "name": "Not in simulation"}]
        s["people"] = research.people(s)
        self.assertEqual(s["people"], research.people(s))
        original = copy.deepcopy(s)
        research.tick(s, 100)
        self.assertEqual(s, original)
        run(s)
        m = research.metrics(s, "sim", 300)
        self.assertEqual(m["eta"], "Complete")
        self.assertEqual(m["active"], 0)
        self.assertEqual(s["status"], "complete")
        self.assertGreater(m["invited"], 30)
        self.assertEqual(m["usable"], 30)
        for k in ["no_reply", "screened_out", "rejected"]:
            self.assertGreater(m[k], 0)
        self.assertEqual(m["completed"], m["usable"] + m["rejected"])
        self.assertTrue(all(m[k] == len(ids) for k, ids in m["metricIds"].items()))
        self.assertTrue(all(row["usable"] == row["target"] for row in m["coverage"]))
        self.assertEqual(len(s["decisions"]), 3)
        self.assertEqual(s["decisions"][0]["theme"], "Office availability")
        self.assertEqual(s["decisions"][-1]["title"], "Conclude this sample")
        accepted = [p for p in s["sessions"] if p["status"] == "usable"]
        self.assertTrue(all(p["id"].startswith("sim-") for p in accepted))
        self.assertEqual(Counter(p["city"] for p in accepted), {"Bengaluru": 18, "Pune": 12})
        self.assertEqual(Counter(p["income"] for p in accepted), {"Under ₹5L": 6, "₹5L+": 24})
        self.assertEqual(len({p["id"] for p in s["sessions"]}), len(s["sessions"]))
        self.assertEqual(
            Counter(p["fields"]["Pantry access"] for p in accepted if p["batch"] == 2),
            {"Yes, in the office pantry.": 5, "No free bars at work.": 5},
        )
        report = research.findings(s, "sim")
        self.assertIn("simulation", report["answer"].lower())
        answers = {
            p["id"]: [t["text"] for t in p["transcript"] if t["role"] == "user"] for p in accepted
        }
        for row in s["decisions"] + report["findings"]:
            self.assertIn(row["quote"], answers[row["pid"]])
        self.assertTrue(any("Counterexample" in f["title"] for f in report["findings"]))

    def test_mixed_mode_isolation_and_withdrawal(self):
        s = study("cold brew", 10, "both")
        s["sessions"] = [live(), live("v2", "Too sweet."), live(status="withdrawn")]
        run(s)
        self.assertEqual(s["status"], "running")
        self.assertEqual(research.tick(s, 400), {})
        stats = research.metrics(s, "live", 300)
        self.assertEqual(stats["usable"], 1)
        self.assertEqual(stats["withdrawn"], 1)
        self.assertEqual(stats["eta"], "Estimating")
        self.assertEqual(stats["hypotheses"][0]["ids"], [])
        self.assertEqual(stats["hypotheses"][1]["ids"], ["v2"])
        self.assertEqual(research.metrics(s, "sim", 300)["usable"], 10)
        self.assertEqual(research.review(s, "live")["theme"], "Taste")
        self.assertTrue(all(f["pid"] == "v2" for f in research.findings(s, "live")["findings"]))

    def test_pausing_and_eta(self):
        s = study()
        s["sessions"] = [live(), live("v2")]
        self.assertIn("min", research.metrics(s, "live", 180)["eta"])
        s["status"] = "paused"
        self.assertEqual(research.tick(s, 180), {})
        self.assertEqual(research.metrics(s, "live", 180)["eta"], "Paused")
        self.assertIsNone(research.review(s, "sim"))

    def test_mixed_evidence_and_guide(self):
        s = study()
        p = live(text="It is expensive but worth it.")
        s["sessions"] = [p]
        self.assertEqual(research.metrics(s, "live", 120)["hypotheses"][0]["mixed"], 1)
        self.assertTrue(research.evaluate(p, s["questions"]))
        self.assertEqual(research.evaluate(p, [s["questions"][2]]), "")
        self.assertTrue(research.evaluate(live(text="[Skipped]"), [s["questions"][2]]))
        self.assertTrue(research.evaluate(live(status="withdrawn"), []))
        self.assertTrue(research.evaluate({**p, "conflict": True}, []))

    def test_other_topics_odd_quota_and_custom_guide(self):
        for topic in ("skincare", "cold brew", "shoes"):
            with self.subTest(topic=topic):
                s = study(topic, 7)
                s["batch"] = 3
                s["questions"] = [
                    dict(text=t, kind="required") for t in ("Describe it", "How was it?", "What next?")
                ]
                run(s)
                self.assertEqual(research.metrics(s, "sim", 300)["usable"], 7)
                self.assertNotIn("pantry", str(s).lower())
                self.assertNotIn("office access", research.findings(s, "sim")["answer"])
