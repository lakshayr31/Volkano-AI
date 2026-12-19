"""Discovery is offline until the researcher explicitly runs a search."""

import copy
import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import discovery
import engine
import providers


class DiscoveryTests(unittest.TestCase):
    def test_bengaluru_protein_bars(self):
        study = engine.create("Who pays for protein bars at work in Bangalore?")
        study["geo"]["Delhi"] = 0
        before = copy.deepcopy(study)
        with patch("providers.urllib.request.urlopen") as fetch:
            paths = discovery.strategies(study)
            fetch.assert_not_called()
        self.assertEqual(study, before)
        self.assertEqual([p["id"] for p in paths], ["baseline", "interest", "comparison"])
        self.assertEqual(paths, discovery.validate(study, paths))
        for path in paths:
            self.assertIn("Bengaluru", path["query"])
            self.assertIn("India", path["query"])
            self.assertNotIn("Delhi", path["query"])
            self.assertNotIn("posts", path["query"])
            self.assertIn("protein bars", path["screen"])
        baseline, interest, comparison = paths
        self.assertIn("software", baseline["query"].lower())
        self.assertIn("consultant", baseline["query"])
        self.assertIn("fitness", interest["query"])
        self.assertIn("nutrition", interest["query"])
        self.assertIn("proxy", interest["signal"])
        self.assertIn("covered the cost", interest["screen"])
        self.assertIn("large companies", comparison["query"])
        self.assertIn("startups", comparison["query"])

    def test_other_briefs_change_the_contrast_and_question(self):
        for prompt, keyword, contrast, screen in [
            (
                "Do cyclists in Pune buy helmets online or in stores?",
                "cycling",
                "e-commerce",
                "sellers",
            ),
            ("What drives skincare repurchase in Mumbai?", "beauty", "store chains", "buy next"),
            (
                "Do commuting cyclists check helmet fit in Chennai?",
                "cycling",
                "Field sales",
                "check",
            ),
            ("Is cold brew taste a barrier in Jaipur?", "coffee", "hospitality", "taste"),
        ]:
            with self.subTest(prompt=prompt):
                study = engine.create(prompt)
                paths = discovery.strategies(study)
                self.assertEqual(paths, discovery.validate(study, paths))
                _, interest, compare = paths
                self.assertIn(keyword, interest["query"])
                self.assertIn(contrast, compare["query"])
                self.assertIn(screen, interest["screen"])
                self.assertIn(next(iter(study["geo"])), compare["query"])

    def test_hypotheses_and_roles(self):
        study = engine.create("How do people choose tea in Kochi?")
        study["roles"] = ["Architects"]
        study["hypotheses"].append("Discounts encourage trial")
        baseline, interest, _ = discovery.strategies(study)
        self.assertIn("Architects", baseline["query"])
        self.assertIn("pay", interest["screen"])
        study["hypotheses"] = ["Employer subsidies influence choice"]
        self.assertIn("covered the cost", discovery.strategies(study)[1]["screen"])

    def test_saved_paths_normalized_without_mutating_inputs(self):
        study = engine.create("Who buys protein bars in Pune?")
        paths = discovery.strategies(study)
        paths[0].update(title="  Saved   comparison ", other="ignore")
        study["strategies"] = list(reversed(paths))
        result = discovery.strategies(study)
        self.assertEqual(result[0]["title"], "Saved comparison")
        self.assertNotIn("other", result[0])
        self.assertEqual(paths[0]["other"], "ignore")

    def test_malformed_or_unsupported_drafts_fall_back_together(self):
        study = engine.create("Coffee in Mumbai")
        paths = discovery.strategies(study)
        for change in [
            {"id": "comparison"},
            {"title": None},
            {"query": " "},
            {"query": "x" * 601},
            {"query": paths[0]["query"].upper()},
            {"query": "Find public posts about coffee"},
            {"signal": "Estimated income"},
            {"query": "name@example.test"},
            {"query": "Call +91 9876543210"},
        ]:
            with self.subTest(change=change):
                raw = copy.deepcopy(paths)
                raw[1].update(change)
                self.assertEqual(discovery.validate(study, raw), [])
                self.assertEqual(discovery.strategies(dict(study, strategies=raw)), paths)
        for raw in (None, "bad", {}, paths[:2], [None] * 3, paths * 2):
            self.assertEqual(discovery.validate(study, raw), [])

    @patch.dict(os.environ, FIELDWORK_OFFLINE="", CRUSTDATA_API_KEY="secret-token")
    @patch("providers.shutil.which", return_value="/fixture/codex")
    def test_codex_receives_only_research_inputs(self, _):
        study = engine.create("Skincare in Mumbai")
        study["profiles"] = [{"name": "private-profile"}]
        choices = discovery.strategies(study)

        def execute(cmd, **options):
            self.assertNotIn("CRUSTDATA_API_KEY", options["env"])
            prompt = options["input"]
            for value in ('"strategies"', '"baseline"', '"interest"', '"comparison"', "proxy"):
                self.assertIn(value, prompt)
            self.assertNotIn("private-profile", prompt)
            result = dict(text="Draft", strategies=choices)
            Path(cmd[cmd.index("-o") + 1]).write_text(json.dumps(result))
            return type("Result", (), {"returncode": 0})

        with patch("providers.subprocess.run", side_effect=execute):
            for task in ["design", "audience"]:
                result = providers.codex(task, study, "Refine the audience")
                self.assertEqual(result["strategies"], choices)

    def test_generated_query_preserves_key_and_city_filters(self):
        study = engine.create("Do office workers buy protein bars in Bengaluru?")
        query = discovery.strategies(study)[1]["query"]
        with patch(
            "providers.urllib.request.urlopen", return_value=io.BytesIO(b'{"profiles":[]}')
        ) as fetch:
            providers.discover("fixture-key", query, 1, study["geo"])
        request = fetch.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer fixture-key")
        payload = json.loads(request.data)
        self.assertEqual(payload["search"]["query"], query)
        country, city = payload["filters"]["conditions"]
        self.assertEqual(country["value"], "India")
        self.assertEqual(city["value"], ["Bengaluru", "Bangalore"])
