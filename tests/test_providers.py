"""Offline checks for third-party boundaries. No credentials or network required."""

import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import providers
import engine


URL = "https://www.linkedin.com/in/fixture"
PROFILE = dict(id="cd-123", profileUrl=URL)
NETWORK = dict(professional_network_identifier=dict(profile_url=URL + "/?src=test"))


def response(payload):
    return io.BytesIO(json.dumps(payload).encode())


def result(*matches):
    return dict(matched_on=URL, match_type="professional_network_profile_url", matches=matches)


class ProviderTests(unittest.TestCase):
    def test_india_search(self):
        row = dict(
            crustdata_person_id=123,
            social_handles=NETWORK,
            basic_profile=dict(
                name="Fixture", current_title="Designer", location=dict(city="Bengaluru")
            ),
            experience=dict(employment_details=dict(current=[dict(name="Example")])),
        )
        content = json.dumps(dict(profiles=[row])).encode()
        with patch("providers.urllib.request.urlopen", return_value=io.BytesIO(content)) as fetch:
            found = providers.discover("example", "Designers", 1, ["Bengaluru"])
        req = fetch.call_args.args[0]
        payload = json.loads(req.data)
        self.assertEqual(req.full_url, "https://api.crustdata.com/person/search")
        self.assertEqual(req.get_header("Authorization"), "Bearer example")
        self.assertEqual(req.get_header("X-api-version"), "2025-11-01")
        self.assertIn("experience.employment_details.current.name", payload["fields"])
        self.assertIn(
            "social_handles.professional_network_identifier.profile_url", payload["fields"]
        )
        self.assertEqual(found[0]["profileUrl"], URL)
        country, city = payload["filters"]["conditions"]
        self.assertEqual(country["value"], "India")
        self.assertEqual(city["value"], ["Bengaluru", "Bangalore"])
        self.assertEqual(payload["limit"], 1)
        self.assertEqual(found[0]["company"], "Example")
        self.assertEqual(found[0]["cohort"], "Unscreened")
        self.assertEqual(found[0]["income"], "Unverified")

    @patch("providers.urllib.request.urlopen")
    def test_enrich_single_profile_allowlist(self, fetch):
        person = dict(
            crustdata_person_id=123,
            basic_profile=dict(
                headline="Designer",
                summary="Design. private@example.org +91 98765-43210",
                phone="omitted",
            ),
            experience=dict(
                employment_details=dict(
                    current=[
                        dict(
                            name="Example",
                            title="Lead",
                            company_industries=["Design"],
                            start_date="2021-05-01",
                            email="omitted",
                        )
                    ],
                    past=[dict(name="Previous", end_date="2021-04-30")],
                )
            ),
            education=dict(schools=[dict(school="College", degree="BA", field_of_study="Arts")]),
            skills=dict(professional_network_skills=["Research", None, {"private": "omitted"}]),
            contacts="omitted",
        )
        fetch.return_value = response([result(dict(confidence_score=1.0, person_data=person))])
        background = providers.enrich("example", PROFILE)
        fetch.assert_called_once()
        req = fetch.call_args.args[0]
        self.assertEqual(req.full_url, "https://api.crustdata.com/person/enrich")
        self.assertEqual(req.get_header("Authorization"), "Bearer example")
        self.assertEqual(req.get_header("X-api-version"), "2025-11-01")
        self.assertEqual(
            json.loads(req.data),
            dict(
                professional_network_profile_urls=[URL],
                fields=[
                    "basic_profile.headline",
                    "basic_profile.summary",
                    "education",
                    "experience",
                    "skills",
                ],
            ),
        )
        self.assertEqual(
            background,
            dict(
                status="matched",
                profileUrl=URL,
                headline="Designer",
                summary="Design. [removed] [removed]",
                skills=["Research"],
                jobs=[
                    dict(
                        title="Lead",
                        company="Example",
                        industry="Design",
                        start="2021-05-01",
                        end="",
                        current=True,
                    ),
                    dict(
                        title="",
                        company="Previous",
                        industry="",
                        start="",
                        end="2021-04-30",
                        current=False,
                    ),
                ],
                schools=[dict(school="College", degree="BA", field="Arts")],
            ),
        )

    @patch("providers.urllib.request.urlopen")
    def test_legacy_id_only_lookup_then_no_match(self, fetch):
        rows = [dict(crustdata_person_id=123, social_handles=NETWORK)]
        fetch.side_effect = [response(dict(profiles=rows)), response([result()])]
        background = providers.enrich("example", {"id": "cd-123"})
        search, enrich = [call.args[0] for call in fetch.call_args_list]
        self.assertTrue(search.full_url.endswith("/person/search"))
        self.assertEqual(
            json.loads(search.data),
            dict(
                mode="exact",
                fields=["social_handles.professional_network_identifier.profile_url"],
                filters=dict(field="crustdata_person_id", type="=", value=123),
                limit=1,
            ),
        )
        self.assertTrue(enrich.full_url.endswith("/person/enrich"))
        self.assertEqual(
            background,
            dict(
                profileUrl=URL,
                headline="",
                summary="",
                jobs=[],
                schools=[],
                skills=[],
                status="no_match",
            ),
        )

    @patch("providers.urllib.request.urlopen")
    def test_unverified_urls_skip_enrichment(self, fetch):
        for profile in [
            dict(id="fixture"),
            dict(id="cd-123", profileUrl="https://example.com/in/test"),
        ]:
            with self.assertRaises(ValueError):
                providers.enrich("example", profile)
        fetch.assert_not_called()
        for rows in [
            [],
            [dict(crustdata_person_id=321, social_handles=NETWORK)],
            [dict(crustdata_person_id=123)],
        ]:
            fetch.reset_mock()
            fetch.return_value = response(dict(profiles=rows))
            with self.assertRaises(ValueError):
                providers.enrich("example", {"id": "cd-123"})
            fetch.assert_called_once()

    @patch("providers.urllib.request.urlopen")
    def test_enrich_only_exact_direct_match(self, fetch):
        good = dict(confidence_score=1, person_data=dict(crustdata_person_id=123))
        for payload in [
            {},
            [],
            [result(), result()],
            [result(good, good)],
            [dict(result(good), matched_on=URL + "2")],
            [dict(result(good), match_type="name")],
            [result(dict(good, confidence_score=0.95))],
            [result(dict(good, person_data=dict(crustdata_person_id=999)))],
        ]:
            fetch.return_value = response(payload)
            with self.assertRaises(ValueError):
                providers.enrich("example", PROFILE)
        fetch.return_value = response([result(good)])
        self.assertEqual(providers.enrich("example", PROFILE)["schools"], [])

    @patch("providers.urllib.request.urlopen")
    def test_no_retries_or_private_errors(self, fetch):
        for error in [HTTPError("", 403, "secret", {}, None), TimeoutError("secret")]:
            fetch.reset_mock()
            fetch.side_effect = error
            with self.assertRaises(ValueError) as caught:
                providers.enrich("example", PROFILE)
            self.assertNotIn("secret", str(caught.exception))
            fetch.assert_called_once()

    def test_no_fake_results(self):
        with patch(
            "providers.urllib.request.urlopen", side_effect=HTTPError("", 403, "", {}, None)
        ) as fetch:
            with self.assertRaises(ValueError):
                providers.discover("", "Designers")
            fetch.assert_not_called()
            with self.assertRaisesRegex(ValueError, "403"):
                providers.discover("fake", "Designers")

    @patch.dict(os.environ, FIELDWORK_OFFLINE="", CRUSTDATA_API_KEY="never-send")
    @patch("providers.shutil.which", return_value="/test/codex")
    def test_analysis_only_selected_lane(self, _):
        s = engine.create("Coffee routine in Pune?")
        s["sessions"] = [
            dict(id=key, mode=mode, status=status, transcript=[dict(role="user", text=answer)])
            for key, mode, status, answer in [
                ("v1", "live", "usable", "Usually after work. private@example.com"),
                ("v2", "live", "rejected", "bad-entry"),
                ("s1", "sim", "usable", "sim-only"),
            ]
        ]
        s["profiles"] = [{"name": "unconsented-name"}]
        refs = ["v1"]

        def execute(cmd, **opts):
            self.assertNotIn("CRUSTDATA_API_KEY", opts["env"])
            for word in ("private@example.com", "unconsented-name", "bad-entry", "sim-only"):
                self.assertNotIn(word, opts["input"])
            Path(cmd[cmd.index("-o") + 1]).write_text(
                json.dumps({"text": "After work", "ids": refs})
            )
            return type("Result", (), {"returncode": 0})

        with patch("providers.subprocess.run", side_effect=execute):
            self.assertIn("v1", providers.codex("report", s, "When?")["text"])
            refs[0] = "s1"
            with self.assertRaisesRegex(ValueError, "traceable"):
                providers.codex("report", s, "When?")
