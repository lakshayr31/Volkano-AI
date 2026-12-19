"""Create the standalone rehearsal and an empty interview guide on first run."""

from pathlib import Path
import sys
import time

import engine
import research
import server
import store


def seed(path):
    if path.exists() and path.stat().st_size:
        return
    demo = engine.create("Why don’t office workers in Bengaluru eat protein bars more often?")
    demo.update(id="bbef051473a1", title="Protein bars at work", demo=True, mode="sim", status="running")
    start = time.time() - 3600
    for i in range(300):
        step = research.tick(demo, start + i * 2)
        if not step:
            break
        demo.update(step)
        if demo["status"] == "complete":
            break
    pilot = engine.create(
        "Interview 6 adults in Bengaluru who worked in an office at least 3 days last week and ate a protein bar "
        "in the past 30 days. Compare 3 with free bars at work and 3 without. Who paid for the bars?"
    )
    pilot["id"] = "00ad3efa9be8"
    prompts = [
        "How many days did you work in a Bengaluru office in the past seven days?",
        "On how many of those days were free protein bars available to you? Enter 0 if none.",
        "In the last seven days, how many protein bars did you eat, and how many of those did you pay for yourself?",
        "Think of the last workday when a free bar was unavailable. What did you choose, if anything? If that never happened, say so.",
    ]
    questions = [dict(text=text, kind="required", when="") for text in prompts]
    questions.append(
        dict(
            text="What did you pay for that snack, and what other option did you consider?",
            kind="conditional",
            when="bought,ordered,purchased",
        )
    )
    pilot.update(
        engine.edit(
            pilot,
            dict(
                title="Free Protein Bars at Work",
                topic="Protein bars at work",
                target=6,
                batch=3,
                geo={"Bengaluru": 100},
                questions=questions,
                objective="How does consumption and personal spending vary with workplace access to free protein bars?",
                hypotheses=[
                    "Workers with free access eat more bars weekly",
                    "Workers with free access pay for fewer bars",
                    "Other snacks replace unavailable free bars",
                ],
                cohorts=[
                    dict(
                        name="Free bars at work",
                        reason="Examine behaviour when free bars are available.",
                        target=3,
                    ),
                    dict(
                        name="No free bars at work",
                        reason="Compare spending without workplace provision.",
                        target=3,
                    ),
                ],
            ),
        )
    )
    store.append(
        path,
        [
            dict(kind="context", data=dict(brand="Fieldwork tutorial", context="")),
            *[dict(kind="create", id=s["id"], data=s) for s in (demo, pilot)],
        ],
    )


if __name__ == "__main__":
    path = Path(__file__).resolve().parent / "data" / "tutorial.csv"
    seed(path)
    sys.argv = [sys.argv[0], "--csv", str(path), "--port", "8770", "--open"]
    server.main()
