"""Study rules and offline continuity. No integration calls or persistence here."""

import copy
import re
import time
import uuid

import research

CITIES = [
    "Bengaluru",
    "Pune",
    "Mumbai",
    "Hyderabad",
    "Chennai",
    "Gurgaon",
    "Delhi",
    "Noida",
    "Kolkata",
    "Jaipur",
    "Ahmedabad",
    "Indore",
    "Kochi",
    "Chandigarh",
    "Navi Mumbai",
    "Lucknow",
    "Surat",
    "Goa",
    "Patna",
]
DRAFT = {
    "methodology",
    "title",
    "topic",
    "objective",
    "target",
    "batch",
    "hypotheses",
    "questions",
    "geo",
    "income",
    "age",
    "cohorts",
    "roles",
    "query",
    "language",
    "prompt",
}


def shares(labels):
    return {k: 100 // len(labels) + (i < 100 % len(labels)) for i, k in enumerate(labels)}


def geography(prompt):
    norm = prompt.lower().replace("bangalore", "bengaluru").replace("gurugram", "gurgaon")
    return [c for c in CITIES if re.search(r"\b" + c.lower() + r"\b", norm)]


def create(prompt, source=""):
    prompt = prompt.strip()
    if not 3 <= len(prompt) <= 2000:
        raise ValueError("Describe your research question in 3–2000 characters.")
    lower = prompt.lower()
    topic = next(
        (
            x
            for x in (
                "protein bars",
                "skincare",
                "cold brew",
                "coffee",
                "sunscreen",
                "helmets",
                "shoes",
                "snacks",
                "whey protein",
                "running shoes",
                "shampoo",
                "chocolate",
                "tea",
                "clothing",
                "sneakers",
                "headphones",
                "furniture",
            )
            if re.search(r"\b" + re.escape(x.rstrip("s")) + r"s?\b", lower)
        ),
        "this product",
    )
    cities = geography(prompt) or ["Bengaluru", "Mumbai", "Pune"]
    requested = re.search(
        r"\b(\d{1,3})\s+(?:people|interviews|customers|users|respondents|participants)\b", lower
    )
    target = max(2, min(100, int(requested[1]))) if requested else 30
    roles = ["Software engineer", "Consultant", "Operations manager"]
    obj = prompt
    g = [
        f"Where did you last get {topic}?",
        f"How often did you use {topic} in the last seven days?",
        "Who paid and what did it cost?",
        "What alternative did you consider?",
    ]
    if topic == "protein bars":
        g[1] = "How many protein bars did you eat in the last seven days?"
    if topic == "skincare":
        g = [
            "What skincare product did you last order?",
            "How long did it last?",
            "What did you buy next and where?",
            "What influenced your choice?",
        ]
    created = time.time()
    title = prompt.partition("?")[0].strip() or prompt
    if len(title) > 76:
        title = title[:75].rsplit(" ", 1)[0] + "…"
    s = dict(
        id=uuid.uuid4().hex[:12],
        demo=False,
        ai="local",
        note="",
        title=title,
        prompt=prompt,
        source=str(source)[:500],
        status="draft",
        created=created,
        updated=created,
        objective=obj,
        topic=topic,
        mode="live",
        query="Office professionals in " + ", ".join(cities) + ", India",
        roles=roles,
        language="English",
        target=target,
        batch=min(target, 10),
        geo=shares(cities),
        age={"18–24": 20, "25–34": 50, "35+": 30},
        income={"Under ₹5L": 25, "₹5–15L": 45, "Above ₹15L": 30},
        hypotheses=[
            "Price affects repeat purchase",
            "Convenience shapes usage",
            "Product experience matters",
        ],
        cohorts=[
            dict(
                name="Occasional users", reason="Identify barriers to routine use.", target=target // 2
            ),
            dict(
                name="Regular users", reason="Find what supports a habit.", target=target - target // 2
            ),
        ],
        questions=[
            dict(text=q, kind="required" if i < 3 else "optional", when="") for i, q in enumerate(g)
        ],
        profiles=[],
        feed=[],
        sessions=[],
        decisions=[],
        qa=[],
        chat=[
            dict(role="user", text=prompt),
            dict(
                role="assistant",
                text="What matters more here — how often people use the product, or whether they buy it again?",
            ),
        ],
    )
    s["people"] = research.people(s)
    return s


def clean(val, length=500):
    if not isinstance(val, str) or not val.strip() or len(val) > length:
        raise ValueError(f"Use non-empty text up to {length} characters.")
    return val.strip()


def edit(s, patch):
    if s["status"] != "draft":
        raise ValueError("This guide is in use. Create a follow-up to make changes.")
    if not isinstance(patch, dict):
        raise ValueError("Expected a study draft.")
    out = {k: v for k, v in patch.items() if k in DRAFT and s.get(k) != v}
    for k in ("title", "objective", "topic", "query", "language", "prompt", "methodology"):
        if k in out:
            out[k] = clean(out[k], 2000 if k in ("objective", "prompt", "methodology") else 600)
    n = int(out.get("target", s["target"]))
    if not 2 <= n <= 100:
        raise ValueError("Choose a target of 2–100.")
    if "target" in out:
        out["target"] = n
    if "batch" in out or "target" in out:
        out["batch"] = max(1, min(n, int(out.get("batch", s["batch"]))))
    for k in ("geo", "income", "age"):
        if k not in out:
            continue
        if not isinstance(out[k], dict) or not 1 <= len(out[k]) <= 30:
            raise ValueError("Add an audience distribution.")
        vals = {clean(label, 70): int(v) for label, v in out[k].items()}
        if sum(vals.values()) != 100 or min(vals.values()) < 0:
            raise ValueError(f"{k.title()} allocations must total 100%.")
        out[k] = vals
    for k in ("roles", "hypotheses"):
        if k in out:
            if not isinstance(out[k], list) or not 1 <= len(out[k]) <= 15:
                raise ValueError(f"Supply 1–15 {k}.")
            out[k] = [clean(q) for q in out[k]]
            if k == "hypotheses" and len({h.casefold() for h in out[k]}) != len(out[k]):
                raise ValueError("Each hypothesis must be distinct.")
    if "cohorts" in out or "target" in out:
        cohorts = copy.deepcopy(out.get("cohorts", s["cohorts"]))
        if not isinstance(cohorts, list) or not 1 <= len(cohorts) <= min(n, 20):
            raise ValueError("Each comparison group needs at least one place.")
        for c in cohorts:
            c["name"] = clean(c["name"], 120)
            c["reason"] = clean(c.get("reason") or "Compare this group with other participants.")
            c["target"] = max(1, int(c["target"]))
        if len({c["name"].lower() for c in cohorts}) != len(cohorts):
            raise ValueError("Group names must be unique.")
        total = sum(c["target"] for c in cohorts)
        if total != n:
            remaining = n
            for i, c in enumerate(cohorts):
                new = max(1, min(remaining - (len(cohorts) - i - 1), round(c["target"] * n / total)))
                c["target"] = new if i + 1 < len(cohorts) else remaining
                remaining -= new
        out["cohorts"] = cohorts
    if "questions" in out:
        if not isinstance(out["questions"], list) or not 1 <= len(out["questions"]) <= 25:
            raise ValueError("Include between 1 and 25 questions.")
        for q in out["questions"]:
            q["text"] = clean(q["text"], 700)
            if q["kind"] not in ("required", "optional", "conditional"):
                raise ValueError("Unknown question type.")
            q["when"] = str(q.get("when") or "")[:200]
        if not any(q["kind"] != "conditional" for q in out["questions"]):
            raise ValueError("The opening question must be unconditional.")
    if any(k in out for k in ("geo", "income", "age", "roles", "target", "cohorts", "batch")):
        out["people"] = research.people({**s, **out})
    if s.get("scenarios") and any(k in out for k in ("questions", "cohorts", "topic")):
        out["scenarios"] = []
    # The audience strategy depends on the brief. Recompute after a manual edit.
    if s.get("strategies") and out.keys() & {
        "objective",
        "hypotheses",
        "cohorts",
        "topic",
        "roles",
        "geo",
        "prompt",
        "query",
    }:
        out["strategies"] = []
    # Searches build a cumulative shortlist. A guide edit must never discard
    # paid profile details or put a prospect in a newly defined group.
    if s.get("profiles") and "cohorts" in out:
        valid = {group["name"] for group in out["cohorts"]}
        out["profiles"] = [
            {**profile, "proposedCohort": ""}
            if profile.get("proposedCohort") and profile["proposedCohort"] not in valid
            else profile
            for profile in s["profiles"]
        ]
    if "cohorts" in out and s.get("contacts"):
        valid = {c["name"] for c in out["cohorts"]}
        out["contacts"] = [p if p["cohort"] in valid else {**p, "cohort": ""} for p in s["contacts"]]
    if out and s.get("planReview"):
        out["planReview"] = None
    return out


def scripts(study, examples):
    """Keep only anonymous rehearsal answers matching the current guide."""
    groups = {g["name"] for g in study["cohorts"]}
    rows = []
    for x in examples[:16] if isinstance(examples, list) else []:
        if not isinstance(x, dict) or str(x.get("cohort")) not in groups:
            continue
        answers = x.get("answers")
        if not isinstance(answers, list) or len(answers) != len(study["questions"]):
            continue
        if all(isinstance(a, str) and 0 < len(a.strip()) <= 450 for a in answers):
            rows.append(dict(cohort=x["cohort"], answers=answers))
    return rows


def clarify(s, text):
    cities = geography(text)
    patch = {}
    if cities:
        if re.search(r"\b(add|include|also)\b", text, re.I):
            cities = list(dict.fromkeys([*s["geo"], *cities]))
        patch.update(geo=shares(cities), query="Professionals in " + ", ".join(cities) + ", India")
    size = re.search(r"\b(\d{1,3})\s+(?:people|users|interviews|participants|respondents)\b", text, re.I)
    if size:
        patch["target"] = int(size[1])
    patch["objective"] = (s["objective"] + " · " + text)[:2000]
    return edit(s, patch)


def volunteer(s, demographics=None):
    pid = "v-" + uuid.uuid4().hex[:8]
    first = next(q for q in s["questions"] if q["kind"] != "conditional")
    allowed = {
        "city": s["geo"],
        "income": s["income"],
        "age": s["age"],
        "cohort": [c["name"] for c in s["cohorts"]],
    }
    details = {}
    for field, choices in allowed.items():
        value = (demographics or {}).get(field)
        if value and value not in choices:
            raise ValueError("Choose a listed option or leave it blank.")
        details[field] = value or ("Volunteer" if field == "cohort" else "Unknown")
    probe = next((d["probe"] for d in reversed(s["decisions"]) if d["mode"] == "live"), "")
    return dict(
        id=pid,
        name="Volunteer " + pid[-4:],
        **details,
        nextProbe=probe,
        mode="live",
        status="active",
        reason="",
        index=s["questions"].index(first),
        canSkip=first["kind"] != "required",
        transcript=[dict(role="assistant", text=first["text"])],
        fields={},
        started=time.time(),
        ended=None,
    )


def respond(s, p, text, skip=False, *, generated_probe=None):
    if p["status"] != "active":
        raise ValueError("This interview has ended.")
    if skip and not p["canSkip"]:
        raise ValueError("This answer is required.")
    p = copy.deepcopy(p)
    text = "[Skipped]" if skip else clean(text, 2000)
    turns = p["transcript"]
    turns.append(dict(role="user", text=text))
    low = text.lower()
    fields = p["fields"]
    idx = p["index"]
    probe = ""
    reason = "Explore the detail raised in the last answer."
    source = "Local"
    if not skip:
        if "free" in low or "no cost" in low:
            fields["Personal cost"] = "₹0"
        if any(w in low for w in ("pantry", "office", "workplace", "employer")):
            fields["Setting"] = "Workplace"
            reason = "Check whether access at work changes the choice."
            probe = "What happened the last time it wasn’t available at work?"
        elif any(w in low for w in ("expensive", "price", "costly", "too much")):
            fields["Price mentioned"] = "Yes"
            reason = "Check which alternative shaped the price comparison."
            probe = "What did you compare the price with, and what did you actually choose?"
        elif any(w in low for w in ("taste", "flavour", "sweet", "bitter")):
            fields["Taste mentioned"] = "Yes"
            probe = "What did you do with the rest of it?"
        elif "blinkit" in low or "zepto" in low:
            fields["Channel"] = "Blinkit" if "blinkit" in low else "Zepto"
            probe = "Which other options did you look at before ordering?"
        elif any(w in low for w in ("instagram", "influencer", "reel", "youtube")):
            probe = "What did you do after seeing it there?"
            reason = "Distinguish discovery from a decision to purchase."
        elif any(
            w in low for w in ("partner", "friend", "wife", "sister", "father", "mother", "husband")
        ):
            probe = "What changed, if anything, after hearing their opinion?"
            reason = "Check the influence of a recommendation on the decision."
        if p["city"] == "Unknown":
            for c in geography(text):
                fields["City"] = p["city"] = c
        if not p.get("probing") and not p.get("retried"):
            fields["Q" + str(idx + 1)] = text[:120]
    if generated_probe is not None:
        source = "Codex"
        if isinstance(generated_probe, dict):
            probe = generated_probe.get("text", "")
            reason = (
                generated_probe.get("reason")
                or "Explore the specific choice described in the last answer."
            )
        else:
            probe = generated_probe
    asked = {t["text"].strip().casefold() for t in turns if t["role"] == "assistant"}
    asked.update(q["text"].strip().casefold() for q in s["questions"])
    if probe and not p.get("probing") and not p.get("retried") and probe.strip().casefold() not in asked:
        turns.append(dict(role="assistant", text=probe, adaptive=True, engine=source, reason=reason))
        p.update(probing=True, canSkip=True)
        return p
    answers = " ".join(t["text"].lower() for t in turns if t["role"] == "user")
    for i, q in enumerate(s["questions"][idx + 1 :], idx + 1):
        if (
            q["kind"] == "conditional"
            and q.get("when")
            and not any(
                term.strip().lower() in answers for term in re.split(r"[,|]", q["when"]) if term.strip()
            )
        ):
            continue
        p.update(index=i, canSkip=q["kind"] != "required", probing=False)
        follow = (
            dict(
                adaptive=True, engine="Branch", reason="An earlier answer matched the guide’s condition."
            )
            if q["kind"] == "conditional"
            else {}
        )
        turns.append(dict(role="assistant", text=q["text"], **follow))
        return p
    next_probe = p.pop("nextProbe", "")
    if next_probe and not any(t["text"] == next_probe for t in turns):
        p.update(probing=True, canSkip=True)
        turns.append(
            dict(
                role="assistant",
                text=next_probe,
                adaptive=True,
                engine="Batch review",
                reason="A previous batch raised this comparison.",
            )
        )
        return p
    reason = research.evaluate(p, s["questions"])
    if reason and not p.get("retried"):
        p.update(retried=True, canSkip=False)
        turns.append(
            dict(
                role="assistant",
                text="Could you describe one specific occasion in your own words?",
                adaptive=True,
                engine="Local",
                reason="A specific example is still missing.",
            )
        )
        return p
    p.update(status="rejected" if reason else "usable", reason=reason, ended=time.time())
    return p


def answer(s, mode, text):
    report = research.findings(s, mode)
    accepted = [p for p in s["sessions"] if p["mode"] == mode and p["status"] == "usable"]
    if not accepted:
        return "No usable interviews in this source yet."
    terms = set(re.findall(r"\w{4,}", text.lower())) - set(
        "what about from which have that with were respondents people results show give they this said mention".split()
    )
    if not terms or terms & {"summary", "summarize", "findings", "answer"}:
        return report["answer"]
    cities = geography(text)
    matched = []
    for p in accepted:
        if cities and p["city"] not in cities:
            continue
        quotes = [t["text"] for t in p["transcript"] if t["role"] == "user"]
        hits = [q for q in quotes if any(word in q.lower() for word in terms)]
        if hits or (cities and quotes):
            matched.append(f"{p['id']} · “{(hits or quotes)[0][:180]}”")
    if not matched:
        return "Insufficient matching evidence. Try a phrase from a transcript."
    return f"{len(matched)} matching interviews. " + " ".join(matched[:4])
