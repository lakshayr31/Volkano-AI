"""Prepare and check research briefs, guide edits and source-linked reviews."""

import re

import discovery
import engine
import research


def brief_start(s):
    # Keep only the founder's input. No template questions enter the new study's ledger.
    s.update(
        phase="brief",
        chat=s["chat"][:1],
        questions=[],
        hypotheses=[],
        cohorts=[],
        roles=[],
        people=[],
        query="",
        ai="pending",
        note="",
        briefError=False,
    )


def methodology(s, result):
    if not all(
        result.get(k)
        for k in ("methodology", "objective", "cohorts", "hypotheses", "questions", "query")
    ):
        raise ValueError("Incomplete methodology")
    patch = engine.edit(s, result)
    draft = {**s, **patch}
    patch["strategies"] = discovery.validate(draft, result.get("strategies"))
    patch["scenarios"] = engine.scripts(draft, result.get("scenarios"))
    patch.update(phase="methodology", ai="ready", note="", briefError=False)
    return patch


def plan_review(s, result):
    """Only offer actionable edits to actual rows. Index -1 means append."""
    items = []
    seen = set()
    for item in (result.get("items") or [])[:10]:
        if not isinstance(item, dict):
            continue
        kind = item.get("kind")
        key = {
            "hypothesis": "hypotheses",
            "question": "questions",
            "objective": "objective",
            "methodology": "methodology",
        }.get(kind)
        if not key:
            continue
        index = item.get("index", -1) if key in ("hypotheses", "questions") else 0
        existing = s.get(key, "")
        if type(index) is not int or not -1 <= index < max(1, len(existing)):
            continue
        if index == -1 and len(existing) + sum(
            x["kind"] == kind and x["index"] == -1 for x in items
        ) >= (25 if key == "questions" else 15):
            continue
        if index >= 0 and (kind, index) in seen:
            continue
        try:
            text = engine.clean(
                item.get("text"), 700 if kind == "question" else 500 if kind == "hypothesis" else 2000
            )
            reason = engine.clean(item.get("reason"), 500)
        except ValueError:
            continue
        current = [q["text"] for q in existing] if kind == "question" else existing
        if text in (current if isinstance(current, list) else [current]) or any(
            i["text"] == text for i in items
        ):
            continue
        seen.add((kind, index))
        items.append(dict(kind=kind, index=index, text=text, reason=reason))
    return dict(summary=engine.clean(result["text"], 1200), items=items, engine="Codex")


def basic_review(s):
    """Limited local checks can be used when a model review fails."""
    items = []
    for index, q in enumerate(s["questions"]):
        text = q["text"]
        if re.match(r"^(wouldn't you agree|don't you think|do you agree)\b", text, re.I):
            items.append(
                dict(
                    kind="question",
                    index=index,
                    text=f"What stood out the last time you considered {s['topic']}?",
                    reason="The original wording suggests agreement. Invite an account in their own words.",
                )
            )
    if not any(re.search(r"\b(last|recent|yesterday)\b", q["text"], re.I) for q in s["questions"]):
        items.append(
            dict(
                kind="question",
                index=-1,
                text=f"Walk me through the last time you considered {s['topic']}. What happened?",
                reason="Anchor the interview in a specific occasion.",
            )
        )
    review = plan_review(
        s,
        dict(
            text="Codex was unavailable. Local checks covered leading wording and recent examples only. Retry for a full methodology review.",
            items=items,
        ),
    )
    review["engine"] = "Local"
    return review


def director_sections(s, mode, result):
    report = research.findings(s, mode)
    decision = research.review(s, mode) or {}
    valid = {p["id"] for p in s["sessions"] if p["mode"] == mode and p["status"] == "usable"}

    def points(key):
        values = result.get(key)
        if not isinstance(values, list):
            return []
        out = []
        for line in values[:5]:
            if isinstance(line, str):
                clean = re.sub(r"\b(?:sim|v)-[a-zA-Z0-9_-]+\b", "", line).strip(" ·,")
                if clean:
                    out.append(clean[:500])
        return out

    ids = [pid for pid in result.get("ids", []) if isinstance(pid, str) and pid in valid][:6]
    findings = points("findings") if ids else []
    if not findings:
        findings = [f"{f['title']} · {f['text']}" for f in report["findings"][:3]] or [report["answer"]]
        ids = [f["pid"] for f in report["findings"][:3] if f.get("pid") in valid]
    gaps = points("gaps") or report["limitations"][:2]
    if mode == "sim" and not any("fiction" in v.lower() or "simulat" in v.lower() for v in gaps):
        gaps.insert(0, report["limitations"][0])
    question = result.get("next")
    if not isinstance(question, str) or not question.strip():
        question = decision.get("probe") or "What mattered most the last time you made this choice?"
    return dict(findings=findings, gaps=gaps, next=question.strip()[:500], ids=list(dict.fromkeys(ids)))
