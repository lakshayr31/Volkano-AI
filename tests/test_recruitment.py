"""Offline checks for Director review proposals. Never execute a provider request."""

import copy
import unittest

import engine
import recruitment
import research
import server


def example(answer, mode="live"):
    s = engine.create("Why do people eat protein bars at the office in Bengaluru?")
    s.update(mode="both", geo={"Bengaluru": 60, "Pune": 40, "Mumbai": 0}, roles=["Analyst"])
    s["sessions"].append(
        dict(
            id=f"{mode}-1",
            mode=mode,
            status="usable",
            started=100,
            ended=110,
            transcript=[dict(role="user", text=answer)],
        )
    )
    d = research.review(s, mode)
    s["decisions"].append(d)
    return s, d


def batch(d, plan):
    return dict(
        strategy="batch",
        decision=d["pid"],
        query=plan["queries"][1]["query"],
        option=1,
        limit=1,
    )


class TestRecruitment(unittest.TestCase):
    def test_office_review_is_screened_not_inferred(self):
        s, d = example("The office pantry near desk B7 has bars.")
        before = copy.deepcopy(s)
        plan = recruitment.proposal(s, d)
        self.assertEqual(s, before)
        self.assertIn("who paid", plan["screen"])
        self.assertIn("employer", plan["screen"])
        self.assertIn("protein bars", plan["screen"])
        for item in plan["queries"]:
            self.assertIn("Analyst", item["query"])
            self.assertIn("Bengaluru", item["query"])
            self.assertIn("Pune", item["query"])
            self.assertNotIn("Mumbai", item["query"])
            for private in ["desk B7", "protein bars", "pantry", "paid", "income"]:
                self.assertNotIn(private, item["query"])
        self.assertEqual(
            [q["title"] for q in plan["queries"]], ["Larger employers", "Smaller employers"]
        )

    def test_every_review_theme_has_two_different_bounded_searches(self):
        examples = {
            "Office availability": "It was free at work.",
            "Habit": "I forgot to use it.",
            "Product experience": "It was poor quality.",
            "Availability": "It was sold out last weekend.",
            "Price": "It was too expensive.",
            "Taste": "It had an aftertaste.",
        }
        for theme, answer in examples.items():
            with self.subTest(theme=theme):
                s, d = example(answer)
                s["roles"] = ["x" * 500] * 15
                s["geo"] = {str(i) + "y" * 69: 10 for i in range(10)}
                self.assertEqual(d["theme"], theme)
                plan = recruitment.proposal(s, d)
                self.assertTrue(plan["screen"].endswith("?"))
                self.assertEqual(len(plan["queries"]), 2)
                self.assertEqual(len({item["query"] for item in plan["queries"]}), 2)
                for item in plan["queries"]:
                    self.assertTrue(item["title"] and item["rationale"])
                    self.assertLessEqual(len(item["query"]), 600)

    def test_no_proposal_without_same_lane_usable_evidence(self):
        s, d = example("It was free at work.")
        for bad in [
            None,
            {},
            dict(d, theme=""),
            dict(d, theme="Price"),
            dict(d, quote="Invented"),
            dict(d, pid="unknown"),
            dict(d, mode="sim"),
        ]:
            self.assertIsNone(recruitment.proposal(s, bad))
        s["sessions"][0]["status"] = "rejected"
        self.assertIsNone(recruitment.proposal(s, d))
        s, d = example("I brought a banana.")
        self.assertIsNone(recruitment.proposal(s, d))

    def test_simulated_review_can_rehearse_but_cannot_search(self):
        s, d = example("It was free at work.", mode="sim")
        plan = recruitment.proposal(s, d)
        self.assertTrue(plan)
        with self.assertRaises(ValueError):
            server.search_plan(s, batch(d, plan))

    def test_live_search_must_match_the_selected_query_and_single_result(self):
        s, d = example("It was free at work.")
        plan = recruitment.proposal(s, d)
        request = batch(d, plan)
        query, meta = server.search_plan(s, request)
        self.assertEqual(query, request["query"])
        self.assertEqual(meta["screen"], plan["screen"])
        self.assertEqual(meta["decision"], d["pid"])
        for patch in [
            dict(limit=2),
            dict(option=0),
            dict(query="Unrelated"),
            dict(decision="wrong"),
        ]:
            with self.assertRaises(ValueError):
                server.search_plan(s, {**request, **patch})
