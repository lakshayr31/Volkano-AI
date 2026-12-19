"""Source-separated interview evidence and a deterministic fictional research panel."""

import math
import random
import re
from collections import Counter
from statistics import median


def _allocation(weights, size, rng):
    """Convert percentage or count weights to exactly size places, including rounding."""
    positive = {label: count for label, count in weights.items() if count > 0}
    if not positive:
        return [""] * size
    counts = {k: size * v / sum(positive.values()) for k, v in positive.items()}
    places = [k for k, quota in counts.items() for _ in range(int(quota))]
    places += sorted(counts, key=lambda k: counts[k] % 1, reverse=True)[: size - len(places)]
    rng.shuffle(places)
    return places


def people(s):
    """Fictional target slots only. No real discovery profile is copied into this pool."""
    rng = random.Random(s["id"])
    first = "Kavya Rohan Maya Ankit Leela Rahul Isha Aarav Nidhi Kabir Zoya Ritvik Neha Arjun Mira Rishi Nisha Om Madhav Zara".split()
    last = "Rao Kapoor Joshi Pillai Kapoor Das Shah Kulkarni Mehta Iyer Sen Ali Batra Dutta Nair".split()
    firms = ["Sample Labs", "Demo Works", "Fictional Foods", "Example Systems"]
    roles = s.get("roles") or ["Designer", "Engineer", "Associate", "Analyst"]
    size = s["target"]
    cohorts = {c["name"]: c["target"] for c in s["cohorts"]}
    reasons = {c["name"]: c["reason"] for c in s["cohorts"]}
    groups = []
    remaining = dict(cohorts)
    # Spread each group's slots over the study instead of front-loading one group.
    for i in range(0, size, s.get("batch", size)):
        chunk = _allocation(remaining, min(s.get("batch", size), size - i), rng)
        groups.extend(chunk)
        for g in chunk:
            remaining[g] -= 1
    # Start with contrasting cohorts so the first review need not wait for the last batch.
    preferred = next(
        (
            g
            for g in groups
            if re.search(r"regular|frequent|repeat|daily|loyal", g, re.I)
            and "infrequent" not in g.lower()
        ),
        None,
    )
    if preferred:
        groups.remove(preferred)
        groups.insert(0, preferred)
    cities, ages, incomes = (_allocation(s.get(k, {}), size, rng) for k in ("geo", "age", "income"))
    names = [f"{a} {b}" for a in first for b in dict.fromkeys(last)]
    rng.shuffle(names)
    return [
        dict(
            id=f"sim-{s['id']}-{i + 1:03}",
            name=names[i],
            cohort=group,
            role=rng.choice(roles),
            company=rng.choice(firms),
            city=cities[i],
            income=incomes[i],
            age=ages[i],
            status="Simulated",
            reason=reasons.get(group, ""),
        )
        for i, group in enumerate(groups)
    ]


def _answers(p):
    return [t["text"].strip() for t in p["transcript"] if t["role"] == "user"]


def evaluate(p, questions):
    """Return the exclusion reason for a finished interview, empty when usable."""
    if p.get("status") in {"withdrawn", "screened_out", "no_reply"}:
        return p.get("reason") or "No eligible interview"
    if p.get("eligible") is False:
        return "Outside study eligibility"
    if p.get("duplicate"):
        return "Duplicate interview"
    if p.get("conflict"):
        return "Unresolved contradiction after clarification"
    pairs = {}
    prompt = ""
    for turn in p["transcript"]:
        text = turn["text"].strip()
        if turn["role"] == "assistant":
            prompt = text
        elif turn["role"] == "user":
            pairs[prompt] = text
    missing = {"", "-", "skip", "skipped", "[skipped]", "n/a", "pass"}
    for q in questions:
        if q["kind"] == "required" and pairs.get(q["text"].strip(), "").lower() in missing:
            return "Missing a required answer"
    unique = {a.casefold() for a in _answers(p)} - missing
    if not unique:
        return "No substantive answers"
    if len(unique) == 1 and len(_answers(p)) >= 3 and len(questions) >= 3:
        return "Identical answers after clarification"
    return ""


def _latest(s, mode):
    return list({p["id"]: p for p in s["sessions"] if p["mode"] == mode}.values())


def _accepted(s, mode):
    return [p for p in _latest(s, mode) if p["status"] == "usable"]


# Each entry codes observed language, never a respondent's title or inferred earnings.
# Tuple positions: hypothesis keywords, support indicators, disconfirming evidence, segment.
THEMES = {
    "Price": (
        r"pric|cost|budget|afford|expensive|discount|value|income|premium",
        r"expensive|too much|costly|can.t afford|cheaper|too high|overpriced|discount|on sale|out of budget",
        r"affordable|worth it|full price|price (isn.t|wasn.t|doesn.t|is not)|not (too )?expensive|not the price",
        "Budget-conscious buyers",
    ),
    "Office availability": (
        r"office|workplace|pantry|employer|subsid",
        r"office pantry|free at work|provided at work|employer (pays|provides)|company pays|free at (the )?office",
        r"no pantry|no (free )?bars at work|bring my own",
        "Office snackers",
    ),
    "Taste": (
        r"tast|flav|texture|sweet|chew",
        r"too sweet|aftertaste|too chewy|chalky|didn.t like the taste|hate the flav|too hard",
        r"love the (flav|taste)|taste is (fine|great)|like the flavour|taste isn.t",
        "Flavour-sensitive shoppers",
    ),
    "Availability": (
        r"convenien|access|availab|stock|channel|delivery|location|easy|distribution|time",
        r"out of stock|sold out|unavailable|convenient|within reach|delivery|couldn.t find|easy to|quickly",
        r"always in stock|easy to find|stock isn.t|availability isn.t|never sold out",
        "Availability-led shoppers",
    ),
    "Product experience": (
        r"trust|quality|effect|skin|experience|fit|result|performance|reliab|ingredient|comfort",
        r"irritat|didn.t work|did not work|poor quality|uncomfortable|let me down|no difference|too greasy|disappointed|too chewy|too sweet",
        r"worked well|works well|good quality|happy with|no irritation|satisfied|comfortable fit|taste is great",
        "Product-sensitive buyers",
    ),
    "Habit": (
        r"habit|routin|forget|repeat|frequency|remind",
        r"forgot|forget|slipped my mind|no routine|not a habit|missed",
        r"daily habit|never forget|part of my routine|every day",
        "Occasional users",
    ),
}


def _stance(answer, theme):
    _, positive, negative, _ = THEMES[theme]
    contrary = re.search(negative, answer, re.I)
    # Negated phrases such as "not expensive" must not also score as support.
    remains = re.sub(negative, "", answer, flags=re.I)
    support = re.search(positive, remains, re.I)
    if support and contrary:
        return "mixed"
    if support:
        return "support"
    if contrary:
        return "against"
    return ""


def _evidence(accepted, theme):
    votes = {"support": [], "against": [], "mixed": []}
    for p in accepted:
        examples = {}
        for answer in _answers(p):
            label = _stance(answer, theme)
            if label:
                examples.setdefault(label, answer)
        if examples:
            label = "mixed" if len(examples) > 1 else next(iter(examples))
            votes[label].append((p["id"], next(iter(examples.values()))))
    return votes


def _hypothesis(name, accepted):
    theme = next((key for key, rule in THEMES.items() if re.search(rule[0], name, re.I)), None)
    evidence = _evidence(accepted, theme) if theme else {}
    row = {"name": name, "ids": [], "theme": theme or ""}
    for label in ("support", "against", "mixed"):
        ids = [pid for pid, _ in evidence.get(label, [])]
        row[label], row[label + "Ids"] = len(ids), ids
        row["ids"].extend(ids)
    return row


def _eta(s, accepted, now):
    remaining = s["target"] - len(accepted)
    if remaining <= 0:
        return "Complete"
    if s["status"] == "paused":
        return "Paused"
    if s["status"] == "complete":
        return "Incomplete"
    if len(accepted) < 2:
        return "Estimating"
    elapsed = now - min(p["started"] for p in accepted)
    if elapsed <= 0:
        return "Estimating"
    # Project wall-clock usable throughput, including idle time and discarded work.
    seconds = elapsed * remaining / len(accepted)
    if seconds < 45:
        return "<1 min"
    low = max(1, math.floor(seconds * 0.75 / 60))
    high = max(low + 1, math.ceil(seconds * 1.25 / 60))
    return f"{low}–{high} min"


def metrics(s, mode, now):
    sessions = _latest(s, mode)
    accepted = [p for p in sessions if p["status"] == "usable"]
    counts = Counter(p["status"] for p in sessions)
    ids = {key: [] for key in ("invited", "replied", "qualified", "completed", "rejected", "usable")}
    for p in sessions:
        status = p["status"]
        ids["invited"].append(p["id"])
        if status in {"rejected", "usable"}:
            ids["completed"].append(p["id"])
            ids[status].append(p["id"])
        if status in {"usable", "rejected"} or (status == "active" and _answers(p)):
            ids["qualified"].append(p["id"])
        if status in {"usable", "rejected", "screened_out"} or (
            status in {"active", "withdrawn"} and _answers(p)
        ):
            ids["replied"].append(p["id"])
    totals = Counter(p["cohort"] for p in accepted)
    coverage = [dict(name=c["name"], target=c["target"], usable=totals[c["name"]]) for c in s["cohorts"]]
    # Volunteers without a confirmed cohort must remain visible, not arbitrarily assigned.
    if mode == "live" and not any(c["usable"] for c in coverage):
        coverage = [dict(name="Volunteer sample", target=s["target"], usable=len(accepted))]
    elif mode == "live" and sum(c["usable"] for c in coverage) < len(accepted):
        coverage.append(
            dict(
                name="Unassigned",
                target=0,
                usable=len(accepted) - sum(c["usable"] for c in coverage),
            )
        )
    return dict(
        **{k: len(group) for k, group in ids.items()},
        metricIds=ids,
        active=counts["active"],
        withdrawn=counts["withdrawn"],
        no_reply=counts["no_reply"],
        screened_out=counts["screened_out"],
        eta=_eta(s, accepted, now),
        coverage=coverage,
        hypotheses=[_hypothesis(h, accepted) for h in s["hypotheses"]],
    )


def _pantry_comparison(accepted):
    """Use only interviews after the pantry comparison was introduced."""
    counts = {True: [], False: []}
    for p in accepted:
        if p.get("focus") != "Office availability":
            continue
        fields = p["fields"]
        weekly = fields.get("Weekly use", "").split()
        access = fields.get("Pantry access", "")
        if weekly and weekly[0].isdigit() and access and fields.get("Office days") == "Five days.":
            counts[access.startswith("Yes")].append(int(weekly[0]))
    if not all(counts.values()):
        return ""
    yes, no = counts[True], counts[False]
    conclusion = (
        "The weekly medians are equal. The comparison does not show higher use with free access."
        if median(yes) == median(no)
        else "This small comparison cannot separate cost from convenience."
    )
    return (
        f"Among simulated workers in the office five days a week, median weekly use was "
        f"{median(yes):g} bars with free access (n={len(yes)}) and {median(no):g} without "
        f"(n={len(no)}). {conclusion}"
    )


def findings(s, mode):
    accepted = _accepted(s, mode)
    limitations = [
        "Targeted sample • descriptive evidence only. No population estimate.",
        "Local theme coding uses phrases. Review quoted answers before interpreting counts.",
    ]
    if mode == "sim":
        limitations.insert(
            0, "Fictional interviews only. These conclusions cannot describe real customers."
        )
        if s.get("scenarios"):
            limitations.insert(
                1,
                f"The simulation rotates {len(s['scenarios'])} fictional scripts across "
                "the sample. Repeated answers are not independent observations.",
            )
    if len(accepted) < s["target"]:
        limitations.append(f"Incomplete study • {len(accepted)} of {s['target']} usable interviews.")
    if not accepted:
        return dict(
            answer="No usable interviews in this source yet.",
            findings=[],
            personas=[],
            limitations=limitations,
        )

    groups = [(theme, _evidence(accepted, theme)) for theme in THEMES]
    groups.sort(key=lambda pair: len(pair[1]["support"]), reverse=True)
    findings_list, personas, contrasts = [], [], []
    for theme, votes in groups:
        direct, contrary = votes["support"], votes["against"]
        mixed = votes["mixed"]
        if direct:
            ids = [pid for pid, _ in direct]
            subject = "participant" if len(ids) == 1 else "participants"
            personas.append(
                dict(
                    name=THEMES[theme][3],
                    ids=ids,
                    text=f"{len(ids)} {subject} used language linked to {theme.lower()}.",
                )
            )
            pid, quote = direct[0]
            summary = (
                f"Signal in {len(ids)} of {len(accepted)} usable interviews."
                if len(accepted) > 1
                else "Signal in the only usable interview."
            )
            if contrary or mixed:
                summary += f" Counterexamples {len(contrary)} · Mixed {len(mixed)}."
            findings_list.append(dict(title=theme, text=summary, pid=pid, quote=quote, ids=ids))
        if contrary or mixed:
            pid, quote = (contrary or mixed)[0]
            title = "Counterexample" if contrary else "Mixed evidence"
            contrasts.append(
                dict(
                    title=f"{title} · {theme}",
                    pid=pid,
                    quote=quote,
                    text="This answer challenges a simple explanation. Compare the full interview.",
                )
            )
    prefix = "In this simulation" if mode == "sim" else "In the volunteer interviews"
    if dict(groups)["Office availability"]["support"]:
        comparison = _pantry_comparison(accepted) if mode == "sim" else ""
        answer = f"{prefix}, using a product and personally buying it are different behaviours. "
        answer += comparison or (
            "Free access can mask a low willingness to pay. Compare people with and "
            "without workplace access before attributing low use to price."
        )
        findings_list.sort(key=lambda item: item["title"] != "Office availability")
    elif findings_list:
        lead = findings_list[0]
        if len(accepted) == 1:
            answer = f"{prefix}, one participant mentioned {lead['title'].lower()}. More interviews are needed."
        else:
            answer = (
                f"{prefix}, {lead['title'].lower()} appears in {len(lead['ids'])} of "
                f"{len(accepted)} usable interviews. The cause remains uncertain."
            )
    else:
        answer = f"{prefix}, evidence is insufficient to identify one leading explanation."
        if not contrasts:
            for p in accepted[:3]:
                if _answers(p):
                    findings_list.append(
                        dict(
                            title="Direct testimony",
                            text="Uncoded response",
                            pid=p["id"],
                            quote=_answers(p)[0],
                        )
                    )
    return dict(
        answer=answer, findings=findings_list + contrasts, personas=personas, limitations=limitations
    )


COMPARISONS = {
    "Office availability": (
        "Separate eating from buying",
        "Free office bars may hide the effect of price.",
        "With and without free bars, similar office attendance",
        "When the pantry last ran out, what did you choose and who paid?",
    ),
    "Taste": (
        "Compare finished and unfinished servings",
        "Taste could matter even at the same price.",
        "People who finished a serving versus people who left some",
        "What happened to the rest of the last serving you opened?",
    ),
    "Price": (
        "Test the price explanation",
        "A complaint about price can mean poor value.",
        "Full-price buyers versus shoppers who switched",
        "What did you actually pay for the alternative last time?",
    ),
    "Availability": (
        "Check availability",
        "A missed purchase may reflect stock rather than preference.",
        "Shoppers who found stock versus shoppers who switched",
        "The last time you could not find it, what did you do next?",
    ),
    "Product experience": (
        "Compare first use with repeat use",
        "An initial experience may explain the switch.",
        "Repeat users versus people who stopped after first use",
        "Walk me through the first time you tried it. What did you do after that?",
    ),
    "Habit": (
        "Compare routines",
        "Frequency may be tied to a routine.",
        "Regular users versus occasional users",
        "When was the last time your routine changed?",
    ),
}


def review(s, mode):
    """Select a comparison grounded in actual responses. Never mix sources."""
    accepted = _accepted(s, mode)
    if not accepted:
        return None
    previous = [d for d in s.get("decisions", []) if d["mode"] == mode]
    seen = {d.get("theme") for d in previous}
    old = previous[-1]["after"] if previous else " / ".join(c["name"] for c in s["cohorts"])
    evidence = {theme: _evidence(accepted, theme)["support"] for theme in COMPARISONS}
    choices = [theme for theme in evidence if evidence[theme] and theme not in seen]
    theme = max(choices, key=lambda t: (t == "Office availability", len(evidence[t]))) if choices else ""
    last = accepted[-1]
    if len(accepted) >= s["target"]:
        title, reason, after, probe = (
            "Conclude this sample",
            "Usable target reached.",
            "Review findings",
            "",
        )
        theme = ""
    elif theme:
        title, reason, after, probe = COMPARISONS[theme]
        if theme == "Office availability" and not re.search("bar", s.get("topic", ""), re.I):
            title = "Separate workplace access from personal purchases"
            reason = "Employer-funded access may hide the effect of price."
            after = "Compare access at similar office attendance"
            probe = "What do you choose when it is unavailable at work?"
    else:
        title, reason, after, probe = (
            "Continue sampling",
            "No distinct new explanation yet.",
            old,
            "What did you actually choose on that occasion?",
        )
    pid, quote = evidence[theme][0] if theme else (last["id"], next(iter(_answers(last)), ""))
    return dict(
        title=title,
        reason=reason,
        before=old,
        after=after,
        probe=probe,
        quote=quote,
        pid=pid,
        theme=theme,
        mode=mode,
        time=max(p.get("ended") or p["started"] for p in accepted),
    )


# All scenarios below are fictional and have their own participant namespace.
# Each category supplies a reason, counterexample and realistic alternatives.
SCENARIOS = {
    "bar": (
        120,
        "a banana and curd",
        (
            "It is expensive. I still eat one sometimes because the office pantry stocks them.",
            "The texture was too chewy so I left half the bar in my bag.",
            "I pay full price after my workout. The taste is great.",
            "The bar was out of stock on Blinkit, so I bought a banana.",
            "I bring my own because we have no pantry.",
            "It feels too expensive for a snack I rarely finish.",
        ),
    ),
    "skin": (
        650,
        "the moisturiser I already had",
        (
            "I stopped after the first bottle. The texture felt too greasy.",
            "It worked well, so I reordered at full price.",
            "I buy on sale. The full-size bottle is too expensive.",
            "I switched because the refill was out of stock.",
            "I forgot to use it once my morning routine changed.",
            "It left irritation on my face, so I went back to my previous brand.",
        ),
    ),
    "coffee": (
        180,
        "coffee from our neighbourhood café",
        (
            "The first sip was too sweet. I wanted to try a less sweet version.",
            "I love the taste and pay full price for the unsweetened one.",
            "It is expensive compared with a cup at home.",
            "The flavour I like was out of stock, so I changed brands.",
            "I have it every day. It is part of my routine.",
            "I stopped halfway through because of the aftertaste.",
        ),
    ),
    "other": (
        480,
        "a similar product from a local shop",
        (
            "The last one was too expensive, so I looked for another option.",
            "I paid full price again. It worked well the first time.",
            "It was out of stock when I came back.",
            "The quality let me down after the first use.",
            "I usually buy on sale. A friend helped me choose last time.",
            "It is part of my routine, so I reorder before running out.",
        ),
    ),
}


def _scenario(s, p):
    topic = s.get("topic") or "this product"
    category = next(
        (
            name
            for name, terms in [
                ("bar", "protein bar|snack bar"),
                ("skin", "skin|moisturi|serum|sunscreen"),
                ("coffee", "coffee|cold brew"),
            ]
            if re.search(terms, topic, re.I)
        ),
        "other",
    )
    price, alternative, reasons = SCENARIOS[category]
    index = p["slot"]
    segment = p["cohort"].casefold()
    regular = (
        bool(re.search(r"regular|frequent|repeat|daily|loyal", segment)) and "infrequent" not in segment
    )
    occasional = bool(re.search(r"occasional|first|infrequent|lapsed|one.time", segment))
    variant = index % len(reasons)
    focus = p["focus"]
    left = (index - (p["batch"] - 1) * s["batch"]) % 2 == 0
    if category == "bar" and focus == "Office availability":
        variant = 0 if left else (4 if index % 3 else 2)
    elif category == "bar" and not focus:
        if occasional and variant == 0:
            variant = 1
        if regular and variant == 1:
            variant = 0
    elif focus:
        comparison = {
            "Taste": (0 if category == "coffee" else 1, 1 if category == "coffee" else 2),
            "Price": (
                2 if category in {"coffee", "skin"} else 5 if category == "bar" else 0,
                2 if category == "bar" else 1,
            ),
            "Product experience": (0 if category == "skin" else 3, 1),
            "Availability": (2 if category == "other" else 3, 1),
        }
        if focus in comparison:
            variant = comparison[focus][int(left)]
    free = category == "bar" and variant == 0
    if regular or occasional:
        frequency = 2 + index % 4 if regular else index % 2
    elif category == "bar" and focus == "Office availability":
        frequency = 1 + index % 4
    else:
        frequency = (index * 3 + 1) % 6
    if free and not occasional:
        frequency = 3 + index % 3
    city = p["city"] or "my neighbourhood"
    place = (
        "on Blinkit" if category != "other" else "on the brand website",
        "at a local shop",
        "on the brand website",
        "from a shop near work",
    )[index % 4]
    location = (
        "I got it from the office pantry. It was free at work."
        if free
        else f"I got it {place} in {city}."
    )
    amount = price + (index % 4) * 10
    paid = "My employer pays. It cost me ₹0." if free else f"I paid ₹{amount} myself."
    choices = (alternative, "a smaller pack", "the same one again", "another brand")
    return dict(
        place=location,
        frequency=f"{frequency} times in the last seven days.",
        payment=paid,
        reason=reasons[variant],
        alternative=choices[index % 4],
        category=category,
        free=free,
        topic=topic,
        variant=variant,
    )


def _guide_script(s, p):
    """Rotate eligible fictional examples by within-cohort slot, including on retry."""
    scenarios = [
        row["answers"]
        for row in s.get("scenarios", [])
        if row.get("cohort") == p["cohort"] and len(row.get("answers", [])) == len(s["questions"])
    ]
    if not scenarios:
        return []
    answers = scenarios[p.get("cohortIndex", p["slot"]) % len(scenarios)]
    lines = []
    for i, (q, text) in enumerate(zip(s["questions"], answers), start=1):
        if q["kind"] == "conditional" and q.get("when"):
            context = " ".join(reply.casefold() for _, reply, _ in lines)
            terms = re.split(r"[,|]", q["when"].casefold())
            if not any(term.strip() in context for term in terms if term.strip()):
                continue
        lines.append((q["text"], text.strip() or "Skip", f"Q{i}"))
    # A rejected scripted slot would otherwise repeat forever on every replacement.
    example = [
        {"role": role, "text": text}
        for q, a, _ in lines
        for role, text in (("assistant", q), ("user", a))
    ]
    if evaluate({"transcript": example}, s["questions"]):
        return []
    if p.get("probe"):
        # Don't invent extra facts for a question outside the supplied scenario.
        theme = p.get("focus")
        response = next(
            (text for _, text, _ in lines if theme in THEMES and _stance(text, theme)),
            "I don't recall another example.",
        )
        lines.append((p["probe"], response, "Comparison"))
    return lines


def _local_script(s, p):
    a = _scenario(s, p)
    lines = []
    if p.get("probe"):
        probe = p["probe"]
        detail = a["reason"]
        if p["focus"] == "Office availability":
            lines.append(
                (
                    "Were free bars available at work last week?",
                    "Yes, in the office pantry." if a["free"] else "No free bars at work.",
                    "Pantry access",
                )
            )
            lines.append(
                ("How many days did you work in the office last week?", "Five days.", "Office days")
            )
            detail = (
                "I picked up a banana instead. I paid for it myself."
                if a["free"]
                else "There are no free bars at work. I bring my own."
            )
        lines.append((probe, detail, "Comparison"))
    for q in s["questions"]:
        text = q["text"]
        if q["kind"] == "conditional":
            when = q.get("when", "").lower().split()
            context = " ".join([reply.lower() for _, reply, _ in lines])
            if when and not any(word in context for word in when if len(word) >= 4):
                continue
        if a["category"] == "skin" and "last order" in text.lower():
            product = ("a moisturiser", "a cleanser", "a serum")[p["slot"] % 3]
            lines.append((text, f"I ordered {product}. {a['place']}", "Product"))
        elif "how long did it last" in text.lower():
            lines.append((text, f"About {2 + p['slot'] % 5} weeks.", "Duration"))
        elif a["category"] == "skin" and "buy next" in text.lower():
            outcome = (
                "I returned to my usual brand at the chemist.",
                "I ordered the same bottle online.",
                "I chose the smaller pack online.",
                "Another brand from my local shop.",
                "I still have some left.",
                "I did not buy another one.",
            )
            lines.append((text, outcome[a["variant"]], "Next purchase"))
        elif re.search(r"how often|how many|frequency|7 days|seven days", text, re.I):
            lines.append((text, a["frequency"], "Weekly use"))
        elif re.search(r"when did|last time|last 30|last month|recent occasion", text, re.I):
            when = "Two weeks ago." if a["frequency"].startswith("0 ") else "Yesterday."
            lines.append((text, f"{when} {a['place']}", "Last occasion"))
        elif re.search(r"who paid|pay|cost|price|spend|paid|how much", text, re.I):
            lines.append((text, a["payment"] + " " + a["reason"], "Payment"))
        elif re.search(r"where|which store|which app|which shop", text, re.I):
            lines.append((text, a["place"], "Source"))
        elif re.search(r"alternative|instead|compare|consider", text, re.I):
            lines.append((text, f"I considered {a['alternative']}.", "Alternative"))
        else:
            variants = [
                a["reason"],
                f"I last tried {a['topic']} after a colleague mentioned it.",
                a["place"],
                f"I considered {a['alternative']}.",
                a["payment"],
                a["frequency"],
            ]
            recorded = {reply for _, reply, _ in lines}
            reply = next((example for example in variants if example not in recorded), "I don't recall.")
            lines.append((text, reply, f"Response {len(lines) + 1}"))
    if not any(a["reason"] in line[1] for line in lines):
        lines.append(("What influenced your choice the last time?", a["reason"], "Choice"))
    elif len({line[1] for line in lines}) == 1:
        lines.append(("Where did that happen?", a["place"], "Source"))
    if not p.get("probe") and a["free"]:
        lines.append(
            (
                "What do you eat on days you work from home?",
                "I have fruit instead. I rarely buy a bar myself.",
                "Home days",
            )
        )
    return lines


def _sim_script(s, p):
    lines = _guide_script(s, p) or _local_script(s, p)
    if p["attempt"] % 14 == 7:
        lines = [(question, "Skip", label) for question, _, label in lines]
        lines.append(("Could you clarify with a specific example?", "Skip", "Clarification"))
    return lines


def _advance(s, session, now):
    p = {**session, "transcript": list(session["transcript"]), "fields": dict(session["fields"])}
    lines = _sim_script(s, p)
    i, answering = divmod(len(p["transcript"]), 2)
    question, response, label = lines[i]
    if answering:
        p["transcript"].append(dict(role="user", text=response))
        if response != "Skip":
            p["fields"][label] = response
        if i == len(lines) - 1:
            reason = evaluate(p, s["questions"])
            p.update(status="rejected" if reason else "usable", ended=now, reason=reason)
    else:
        message = dict(role="assistant", text=question)
        if not any(q["text"] == question and q["kind"] != "conditional" for q in s["questions"]):
            reason = (
                "Test the comparison suggested by the previous batch."
                if label == "Comparison"
                else "Rehearse a follow-up outside the fixed questions."
            )
            message.update(adaptive=True, engine="Simulation", reason=reason)
        p["transcript"].append(message)
    return p


def _start(candidate, attempt, slot, group, decision, now, retry):
    p = {
        **candidate,
        "slot": slot,
        "batch": group,
        "attempt": attempt,
        "mode": "sim",
        "started": now,
        "ended": None,
        "reason": "",
        "status": "active",
        "fields": {},
        "transcript": [],
        "focus": decision.get("theme", ""),
        "probe": decision.get("probe", ""),
    }
    if retry:
        p["id"] += f"-r{attempt}"
        p["name"] = f"Replacement {attempt}"
    if attempt % 14 == 2:
        p.update(status="no_reply", reason="No reply to simulated invitation", ended=now)
    elif attempt % 14 == 5:
        p.update(status="screened_out", reason="Outside the recent-use window", ended=now)
    return p


def tick(s, now):
    """Advance a single simulation turn, filling only open slots in the current batch."""
    if s["status"] != "running" or s["mode"] == "live":
        return {}
    sessions = s["sessions"]
    target, size = s["target"], s["batch"]
    previous = _accepted(s, "sim")
    if len(previous) >= target:
        return {}
    group = len(previous) // size + 1
    limit = min(group * size, target)
    feed, decisions = list(s["feed"]), list(s["decisions"])
    next_sessions = []
    for p in sessions:
        if p["mode"] == "sim" and p["status"] == "active":
            p = _advance(s, p, now)
            if p["status"] == "rejected":
                feed.append(
                    dict(
                        title="Replacement requested",
                        text=f"{p['name']} · {p['reason']}",
                        mode="sim",
                        time=now,
                    )
                )
            elif p["status"] == "usable":
                quote = next((a for a in _answers(p) if "pantry" in a), _answers(p)[-1])
                feed.append(
                    dict(title=f"{p['name']} · Interview accepted", text=quote, mode="sim", time=now)
                )
        next_sessions.append(p)

    patch = dict(sessions=next_sessions, feed=feed, decisions=decisions, updated=now)
    sim = [p for p in next_sessions if p["mode"] == "sim"]
    filled = sum(p["status"] == "usable" for p in sim)
    if filled == limit:
        decision = review({**s, **patch}, "sim")
        decisions.append(decision)
        feed.append(dict(title=decision["title"], text=decision["reason"], mode="sim", time=now))
        if filled == target and (s["mode"] == "sim" or len(_accepted(s, "live")) >= target):
            patch["status"] = "complete"
        return patch

    decision = next((d for d in reversed(decisions) if d["mode"] == "sim"), {})
    roster = s.get("people") or []
    if len(roster) != target or not all(p["id"].startswith("sim-") for p in roster):
        roster = people(s)
    slots = {p["slot"] for p in sim if p["status"] in {"usable", "active"}}
    tried = {p["slot"] for p in sim}
    available = 4 - sum(p["status"] == "active" for p in sim)
    count = len(sim)
    if not sim:
        feed.append(
            dict(
                title="Simulation started",
                text="Fictional panel · no external outreach",
                mode="sim",
                time=now,
            )
        )
    for slot in range(limit):
        if not available:
            break
        if slot in slots:
            continue
        count += 1
        p = _start(roster[slot], count, slot, group, decision, now, slot in tried)
        p["cohortIndex"] = sum(person["cohort"] == p["cohort"] for person in roster[:slot])
        next_sessions.append(p)
        if p["status"] == "active":
            available -= 1
        else:
            feed.append(dict(title="Screening update", text=p["reason"], mode="sim", time=now))
    return patch
