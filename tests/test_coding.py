"""Offline model-output fixtures. No live sessions, credentials or provider calls."""

import unittest

import coding

HYPOTHESES = [
    "Social media drives initial jewellery discovery",
    "Personal style matters more than brand recognition",
    "Friends or partners influence the final choice",
]
ANSWERS = {
    "support": [
        "I first saw those earrings on an Instagram reel.",
        "I chose the design that suited my style over a famous name.",
        "My partner picked the final pair and I went with it.",
    ],
    "against": [
        "I discovered them at a Pune shop, never on social media.",
        "The brand mattered more than whether the style suited me.",
        "I made the choice myself without asking friends or my partner.",
    ],
    "mixed": [
        "I found one pair on Instagram but the other at a market.",
        "For rings I value style more, but for chains the brand comes first.",
        "Friends chose my ring but I ignored their advice on the earrings.",
    ],
    "inconclusive": ["The package arrived on Tuesday."],
}


def session(pid, answers, mode="live", status="usable"):
    return dict(
        id=pid,
        mode=mode,
        status=status,
        transcript=[dict(role="assistant", text="Who picked the earrings?")]
        + [dict(role="user", text=answer) for answer in answers],
    )


def row(pid, index, label, quote):
    return dict(pid=pid, index=index, label=label, quote=quote)


class CodingTests(unittest.TestCase):
    def setUp(self):
        self.study = dict(
            hypotheses=HYPOTHESES,
            sessions=[session(f"v{i}", answers) for i, answers in enumerate(ANSWERS.values())]
            + [
                session("sim", ["Fictional answer"], "sim"),
                session("rejected", ["Rejected answer"], status="rejected"),
                session("old", ["Old answer"]),
                session("old", ["Old answer"], status="withdrawn"),
            ],
            contacts=[{"username": "private-contact"}],
        )
        self.batch = coding.payload(
            self.study, "live", ["v0", "v1", "v2", "v3", "sim", "old", "rejected"]
        )

    def test_quote_backed_jewellery_claims(self):
        self.assertEqual(
            self.batch,
            dict(
                hypotheses=HYPOTHESES,
                interviews={f"v{i}": a for i, a in enumerate(ANSWERS.values())},
            ),
        )
        rows = [
            row(f"v{i}", index, label, "" if label == "inconclusive" else answers[index])
            for i, (label, answers) in enumerate(ANSWERS.items())
            for index in range(3)
        ]
        checked = coding.validate(self.batch, {"rows": list(reversed(rows))})
        self.assertEqual(len(checked), 12)
        self.study["coding"] = [dict(r, mode="live") for r in checked]
        self.assertEqual(coding.missing(self.study, "live"), [])
        for i, claim in enumerate(coding.claims(self.study, "live")):
            self.assertEqual(claim["name"], HYPOTHESES[i])
            for j, (label, answers) in enumerate(ANSWERS.items()):
                self.assertEqual(claim[label], [f"v{j}"])
                self.assertEqual(claim["quotes"][f"v{j}"], "" if j == 3 else answers[i])
            self.assertEqual((claim["coded"], claim["total"], claim["pending"]), (4, 4, 0))
        self.assertEqual(coding.missing(self.study, "sim"), ["sim"])

    def test_invalid_pairs_stay_pending(self):
        good = row("v0", 0, "support", "Instagram reel")
        for bad in [
            None,
            {},
            dict(good, pid="unknown"),
            dict(good, pid="sim"),
            dict(good, pid=[]),
            dict(good, index=False),
            dict(good, index=-1),
            dict(good, index=3),
            dict(good, label="yes"),
            dict(good, quote=None),
            dict(good, quote=""),
            dict(good, quote="Who picked the earrings?"),
            dict(good, quote="instagram reel"),
            dict(good, quote="reel. I chose"),
            dict(good, quote="."),
            dict(good, pid="v1"),
            dict(good, label="inconclusive", quote="invented"),
            dict(good, label="inconclusive"),
        ]:
            with self.subTest(bad=bad):
                self.assertEqual(coding.validate(self.batch, {"rows": [bad]}), [])
        valid = row("v2", 0, "mixed", ANSWERS["mixed"][0])
        for duplicate in [good, dict(good, label="against"), dict(good, quote="invented")]:
            checked = coding.validate(self.batch, {"rows": [good, duplicate, valid]})
            self.assertEqual([r["pid"] for r in checked], ["v2"])
        self.study["coding"] = [dict(r, mode="live") for r in checked]
        first = coding.claims(self.study, "live")[0]
        self.assertEqual((first["coded"], first["inconclusive"], first["pending"]), (1, [], 3))
        self.assertEqual(coding.missing(self.study, "live"), ["v0", "v1", "v2", "v3"])

    def test_redacted_contacts_cannot_be_cited(self):
        self.study["sessions"].append(
            session(
                "pii",
                [
                    "Saw a pendant. @username me@example.com +91 9876543210",
                    "[Skipped]",
                ],
            )
        )
        batch = coding.payload(self.study, "live", ["pii"])
        self.assertEqual(list(batch["interviews"]), ["pii"])
        self.assertEqual(len(batch["interviews"]["pii"]), 1)
        for text in ["@username", "me@example.com", "9876543210", "private-contact"]:
            self.assertNotIn(text, str(batch))
        for quote in ["[removed]", "pendant. [removed]", "removed", "@username"]:
            self.assertFalse(coding.validate(batch, {"rows": [row("pii", 0, "support", quote)]}))
        self.assertTrue(
            coding.validate(batch, {"rows": [row("pii", 0, "support", "Saw a pendant")]})
        )

    def test_cached_data_cannot_cross_sources_or_outlive_withdrawal(self):
        checked = coding.validate(self.batch, {"rows": [row("v0", 0, "support", "Instagram reel")]})
        self.study["coding"] = [dict(checked[0], mode="sim")]
        self.assertEqual(coding.claims(self.study, "live")[0]["coded"], 0)
        self.study["coding"].append(dict(checked[0], mode="live"))
        self.assertEqual(coding.claims(self.study, "live")[0]["coded"], 1)
        self.study["sessions"][0]["status"] = "withdrawn"
        claim = coding.claims(self.study, "live")[0]
        self.assertEqual((claim["total"], claim["coded"], claim["quotes"]), (3, 0, {}))
        self.assertEqual(coding.missing(self.study, "live"), ["v1", "v2", "v3"])
