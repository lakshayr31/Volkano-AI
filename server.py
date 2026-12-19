"""Fieldwork local research studio. Run: python3 server.py"""

import argparse
import copy
import errno
import http.client
import json
import os
import re
import uuid
import shutil
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import coding
import discovery
import engine
import local_key
import planning
import recruitment
import providers
import research
import store
import telegram_bot
import voice

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
CSV = ROOT / "data" / "fieldwork.csv"
LOCK = threading.RLock()
DB = {}
KEY = os.getenv("CRUSTDATA_API_KEY") or os.getenv("CRUSTDATA_TOKEN") or ""
REV = 0
CLI = threading.BoundedSemaphore(2)
ENRICHING = set()
TELEGRAM = None
FILES = {
    "index.html",
    "app.js",
    "base.css",
    "results.js",
    "results.css",
    "workspace.js",
    "design.js",
    "design.css",
    "voice.html",
    "voice.js",
}
VOICE_SYNC = threading.Lock()
VOICE_STATUS = "Waiting for sync"
REVIEW = Path.home() / ".claude/skills/page-comments/overlay.js"


def commit(s, patch, action="update"):
    global REV
    now = time.time()
    changes = {k: v for k, v in patch.items() if v != s.get(k)}
    if not changes:
        return
    changes["updated"] = now
    rows = []
    if "sessions" in changes:
        prev = {p["id"]: p for p in s["sessions"]}
        for p in changes["sessions"]:
            if p != prev.get(p["id"]):
                rows.append(
                    dict(
                        id=s["id"],
                        kind="session",
                        mode=p["mode"],
                        cohort_id=p["cohort"],
                        participant_id=p["id"],
                        data=p,
                        time=now,
                    )
                )
    body = {k: v for k, v in changes.items() if k != "sessions"}
    rows.append(dict(id=s["id"], kind="patch", data={**body, "lastAction": action}, time=now))
    store.append(CSV, rows)
    new_decisions = changes.get("decisions", [])[len(s.get("decisions", [])) :]
    s.update(changes)
    s["lastAction"] = action
    REV += 1
    for decision in new_decisions:
        if decision:
            queue_analysis(s, decision["mode"], automatic=True)


def initialize(path, seed=True):
    global DB, CSV
    CSV = Path(path)
    rows = store.read(CSV)
    if not rows:
        rows = [dict(kind="context", data=dict(brand="My workspace", context=""))]
        if seed:
            examples = [
                (
                    "Why don’t office workers in Bengaluru eat protein bars more often?",
                    "Protein bars at work",
                    "draft",
                    0,
                ),
                (
                    "What makes Pune shoppers repurchase skincare products?",
                    "Skincare · Second purchase",
                    "paused",
                    1,
                ),
                (
                    "How does taste affect cold brew purchases in Mumbai?",
                    "Cold brew taste test",
                    "complete",
                    2,
                ),
                (
                    "How does price shape protein bars purchases in Bengaluru and Pune?",
                    "Protein bar pricing",
                    "complete",
                    3,
                ),
            ]
            for prompt, title, status, i in examples:
                s = engine.create(prompt)
                t = time.time() - 7200 * (i + 1)
                s.update(title=title, demo=True, mode="both" if not i else "sim", created=t, updated=t)
                if i:
                    s.update(engine.edit(s, {"target": 12, "batch": 6}))
                    s.update(status="running")
                    for step in range(200):
                        s.update(research.tick(s, t + step * 2))
                        if s["status"] == "complete" or status == "paused" and s["decisions"]:
                            break
                    s["status"] = status
                rows.append(dict(kind="create", id=s["id"], data=s, time=s["updated"]))
        store.append(CSV, rows)
    DB = store.materialize(rows)
    for s in DB["studies"]:
        if any(s.get("analysisStarted", {}).values()):
            interrupted = {**s.get("analysisNotes", {})}
            interrupted.update(
                {
                    mode: "Analysis interrupted. Retry to finish."
                    for mode, stamp in s["analysisStarted"].items()
                    if stamp
                }
            )
            commit(s, dict(analysisStarted={}, analysisNotes=interrupted), "Analysis interrupted")
        if s.get("ai") == "pending":
            interrupted = dict(ai="local", note="Codex session interrupted. Retry from Design.")
            if s.get("phase") in ("brief", "drafting"):
                interrupted.update(
                    phase="brief",
                    briefError=True,
                    briefErrorStage="methodology" if s["phase"] == "drafting" else "brief",
                    planningJob="",
                )
            commit(s, interrupted, "restart")


def crust_key():
    # Both local servers can pick up a saved credential without restarting.
    return KEY or local_key.read(ENV_FILE)


def cohort_context(s, index):
    group = s["cohorts"][index]["name"] if index is not None else "Volunteer"
    rows = [p for p in s["sessions"] if p["mode"] == "live" and
            p["cohort"] == group and p["status"] == "usable"]
    report = research.findings({**s, "sessions": rows}, "live")
    # Share aggregate themes only, never participant quotes or contact data.
    themes = [f["title"] for f in report["findings"] if f.get("ids")][:3]
    context = "Explore these topics neutrally: " + ", ".join(themes) if themes else ""
    return rows, report["answer"], voice.invite(s, index, context)


def snapshot():
    with LOCK:
        out = copy.deepcopy(DB)
        out.update(
            revision=REV,
            crust=bool(crust_key()),
            canSaveKey=True,
            enrichment=True,
            codex=bool(shutil.which("codex") and not os.getenv("FIELDWORK_OFFLINE")),
        )
    out["voiceStatus"] = VOICE_STATUS if voice.key() else ""
    out["hostedVoiceUrl"] = "https://elevenlabs.io/app/talk-to?agent_id=" + voice.AGENT
    for s in out["studies"]:
        s.setdefault("contacts", [])
        s["strategies"] = [] if s.get("phase") in ("brief", "drafting") else discovery.strategies(s)
        if s["mode"] != "sim" and s["status"] != "draft":
            groups = [c["name"] for c in s["cohorts"]]
            s["voiceGroups"] = []
            for index, group in enumerate(groups + ["Volunteer"]):
                rows, insight, link = cohort_context(s, index if index < len(groups) else None)
                s["voiceGroups"].append(dict(name=group, code=link["code"], url=link["url"],
                    count=len(rows), voice=sum(p.get("channel") == "elevenlabs" for p in rows),
                    telegram=sum(p.get("channel") == "telegram" for p in rows),
                    insight=insight))
        s.setdefault("discoveryRuns", [])
        for decision in s["decisions"]:
            decision["proposal"] = recruitment.proposal(s, decision)
        for session in s["sessions"]:
            session.pop("telegramKey", None)
            session.pop("telegramUpdates", None)
        if TELEGRAM and s["status"] == "running" and s["mode"] in ("live", "both"):
            s["telegramUrl"] = "https://t.me/volcanointerviewbot?start=" + s["id"]
        s["stats"] = {m: research.metrics(s, m, time.time()) for m in ("live", "sim")}
        for mode, metrics in s["stats"].items():
            metrics["hypotheses"] = coding.claims(s, mode)
            with LOCK:
                metrics["analysis"] = analysis_state(s, mode)
        s.pop("coding", None)
        s["reports"] = {m: research.findings(s, m) for m in ("live", "sim")}
    return out


def study(sid):
    s = next((item for item in DB["studies"] if item["id"] == sid), None)
    if s is None:
        raise ValueError("Experiment not found.")
    return s


def prospect(s, pid):
    """Use a stored Person Search result only. Clients cannot supply enrichment URLs."""
    if isinstance(pid, str) and pid.startswith("cd-") and pid[3:].isascii() and pid[3:].isdigit():
        for item in s["profiles"]:
            if item["id"] == pid:
                return item
    raise ValueError("Select a Crustdata prospect in this study.")


def replace_prospect(s, pid, patch, action):
    records = [{**p, **patch} if p["id"] == pid else p for p in s["profiles"]]
    commit(s, {"profiles": records}, action)


def cached_background(pid):
    # The ledger is the cache. A person may belong to several studies, but
    # only professional fields, never the cohort, carry over between studies.
    for other in DB["studies"]:
        for p in other["profiles"]:
            if p["id"] == pid and p.get("enrichment"):
                return {"enrichment": p["enrichment"], "profileUrl": p.get("profileUrl", "")}
    return {}


def merge_prospects(s, incoming, match=None):
    roster = {p["id"]: p for p in s["profiles"]}
    for item in incoming:
        pid = item["id"]
        previous = roster.get(pid, {})
        merged = {**previous, **item}
        if previous.get("profileUrl") and not item.get("profileUrl"):
            merged["profileUrl"] = previous["profileUrl"]
        if not previous:
            merged.update(cached_background(pid))
        if match:
            merged["matches"] = [*previous.get("matches", []), match]
        roster[pid] = merged
    return list(roster.values())


def search_plan(s, data):
    """Bind a paid search to a strategy, or to an actual volunteer review."""
    strategy = data.get("strategy")
    if not strategy:
        return engine.clean(data.get("query") or s["query"], 600), None
    if strategy == "batch":
        option = data.get("option")
        if type(option) is not int or option not in (0, 1) or data.get("limit", 1) != 1:
            raise ValueError("Choose one proposed search for one profile.")
        for decision in s["decisions"]:
            if decision["mode"] != "live" or decision["pid"] != data.get("decision"):
                continue
            plan = recruitment.proposal(s, decision)
            if plan and plan["queries"][option]["query"] == data.get("query"):
                selected = plan["queries"][option]
                return selected["query"], dict(
                    strategy=strategy,
                    title=selected["title"],
                    decision=decision["pid"],
                    theme=decision["theme"],
                    option=option,
                    screen=plan["screen"],
                )
        raise ValueError("Select a current search from a volunteer review.")
    for item in discovery.strategies(s):
        if item["id"] == strategy:
            query = engine.clean(data.get("query", item["query"]), 600)
            return query, dict(strategy=strategy, title=item["title"], screen=item["screen"])
    raise ValueError("Select a current discovery strategy.")


def run_search(sid, data):
    with LOCK:
        s = study(sid)
        query, source = search_plan(s, data)
        cities = [city for city, weight in s["geo"].items() if weight]
        original_query, key = s["query"], crust_key()
    result = providers.discover(key, query, int(data.get("limit", 1)), cities)
    with LOCK:
        s = study(sid)
        now = time.time()
        match = dict(source, query=query, time=now) if source else None
        roster = merge_prospects(s, result, match)
        added = len(roster) - len(s["profiles"])
        counts = dict(count=len(result), added=added)
        patch = dict(profiles=roster, searchAt=now, lastSearchQuery=query)
        if match:
            run = dict(match, cities=cities, **counts)
            patch["discoveryRuns"] = [*s.get("discoveryRuns", []), run]
        elif s["query"] == original_query:
            patch["query"] = query
        commit(s, patch, "Crustdata")
    return counts


def enrich_prospect(sid, data):
    pid = data.get("pid")
    with LOCK:
        s = study(sid)
        profile = prospect(s, pid)
        if data.get("confirmed") is not True:
            raise ValueError("Confirm enrichment for this one profile first.")
        saved = cached_background(pid)
        if saved:
            replace_prospect(s, pid, saved, "Reused Crustdata background")
            return {"cached": True, "status": saved["enrichment"]["status"]}
        key = crust_key()
        if not key:
            raise ValueError("Connect Crustdata before requesting a background.")
        if not profile.get("profileUrl") and data.get("lookup") is not True:
            raise ValueError(
                "This older profile requires an additional one-person search. Confirm it first."
            )
        if pid in ENRICHING:
            raise ValueError("This profile is already being enriched. Wait for the result.")
        ENRICHING.add(pid)
    try:
        # Keep the network call outside LOCK so interviews can continue.
        result = providers.enrich(key, profile.copy())
        details = {k: v for k, v in result.items() if k != "profileUrl"}
        details["fetchedAt"] = time.time()
        patch = {
            "enrichment": details,
            "profileUrl": result.get("profileUrl") or profile.get("profileUrl", ""),
        }
        with LOCK:
            for other in DB["studies"]:
                if any(p["id"] == pid for p in other["profiles"]):
                    replace_prospect(other, pid, patch, "Crustdata enrichment")
        return {"cached": False, "status": details["status"]}
    finally:
        with LOCK:
            ENRICHING.discard(pid)


def assist(sid, task, text, mode, auto=False):
    with LOCK:
        s = copy.deepcopy(study(sid))
        brand = DB["context"]
    sections = None
    result = {}
    try:
        with CLI:
            result = providers.codex(task, s, text, mode, brand)
        message = engine.clean(result["text"], 5000)
        if task in ("design", "audience"):
            if not any(k in result for k in ("query", "questions", "cohorts")):
                raise ValueError("No plan returned.")
            strategies = result.get("strategies")
            if task == "audience":
                result = {
                    k: v
                    for k, v in result.items()
                    if k in ("cohorts", "query", "roles", "geo", "age", "income", "target", "scenarios")
                }
            changes = engine.edit(s, result)
            choices = discovery.validate({**s, **changes}, strategies)
            if choices:
                changes["strategies"] = choices
            examples = engine.scripts({**s, **changes}, result.get("scenarios"))
            if examples:
                changes["scenarios"] = examples
        else:
            changes = {}
        status = "ready"
    except (ValueError, TypeError, IndexError, KeyError, AttributeError):
        status = "local"
        changes = {}
        if task == "report":
            message = engine.answer(s, mode, text)
        elif task == "director":
            message = (research.review(s, mode) or {}).get("reason", "Collect usable answers first.")
        else:
            if not auto:
                changes = engine.clarify(s, text)
            message = "Codex unavailable or returned an incomplete draft. Kept the local guide. Check login and retry."
    with LOCK:
        current = study(sid)
        if task in ("design", "audience"):
            # A background lookup can finish while Codex drafts the guide.
            # Preserve the latest roster and reject only conflicting edits.
            changed = any(current.get(k) != s.get(k) for k in engine.DRAFT | {"ai", "chat"})
            if changed or current["status"] != "draft":
                if auto:
                    if current["ai"] == "pending":
                        commit(
                            current, dict(ai="local", note="Draft changed. Retry from Design."), "draft"
                        )
                    return {}
                raise ValueError("Draft changed during generation. Please try again.")
            if "cohorts" in changes:
                changes.pop("profiles", None)
                roster = engine.edit(
                    current, {k: changes[k] for k in ("cohorts", "target") if k in changes}
                )
                if "profiles" in roster:
                    changes["profiles"] = roster["profiles"]
            new = [] if auto else [dict(role="user", text=text)]
            if auto and status == "ready":
                old = s["chat"][:1]
            else:
                old = s["chat"]
            changes.update(
                chat=old + new + [dict(role="assistant", text=message)],
                ai=status,
                note="Codex CLI" if status == "ready" else "Local rules",
            )
        elif task == "report":
            changes = {
                "qa": current["qa"]
                + [
                    dict(role="user", text=text, mode=mode),
                    dict(role="assistant", text=message, mode=mode, engine=status),
                ]
            }
        else:
            sections = planning.director_sections(s, mode, result if status == "ready" else {})
            changes = {
                "feed": current["feed"]
                + [
                    dict(
                        title="Director review",
                        text=message,
                        sections=sections,
                        time=time.time(),
                        mode=mode,
                    )
                ]
            }
        commit(current, changes, task)
    return dict(
        text=message, sections=sections, engine="Codex CLI" if status == "ready" else "Local rules"
    )


def step_through(s):
    if s["status"] != "running" or s["mode"] == "live":
        raise ValueError("No active simulation.")
    working = dict(s)
    size = len(working["decisions"])
    for _ in range(1000):
        patch = research.tick(working, time.time())
        if not patch:
            break
        working.update(patch)
        if len(working["decisions"]) > size:
            break
    return {k: v for k, v in working.items() if v != s.get(k)}


def telegram_study(code):
    with LOCK:
        choices = [
            s
            for s in DB["studies"]
            if s["status"] == "running" and s["mode"] != "sim" and (not code or s["id"] == code.split("_")[0])
        ]
        if len(choices) != 1:
            raise ValueError("Please use the Telegram link for a running volunteer study.")
        code = code or choices[0]["id"]
        voice.cohort(choices[0], code)
        return code, choices[0]["title"]


def interview_turn(data):
    """Local Telegram adapter. Persist delivery IDs atomically with volunteer turns."""
    key = engine.clean(data["session_id"], 128)
    uid = data["update_id"]
    if type(uid) is not int or uid < 0 or data.get("channel") != "telegram":
        raise ValueError("Expected a Telegram update.")
    action = data.get("action", "reply" if data.get("response") is not None else "begin")
    if action not in ("begin", "reply", "skip", "stop", "resume"):
        raise ValueError("Unknown interview action.")
    with LOCK:
        current = None
        for s in DB["studies"]:
            for p in s["sessions"]:
                if p.get("telegramKey") != key:
                    continue
                if uid in p["telegramUpdates"]:
                    return interview_result(p)
                if p["status"] == "active":
                    current = s, p
        if current:
            s, p = current
            if data.get("invite_code") and data["invite_code"] != p.get("inviteCode", s["id"]):
                raise ValueError("Send /stop before switching studies.")
            if action in ("begin", "resume"):
                return interview_result(p)
            fields = dict(pid=p["id"], text=data.get("response"), skip=action == "skip")
            updates = p["telegramUpdates"]
        else:
            if action == "stop":
                return dict(next_question=None, interview_complete=True, stopped=True)
            if action != "begin":
                raise ValueError("No active interview. Use your study link to start.")
            if data.get("consent") is not True:
                raise ValueError("Consent required.")
            code = engine.clean(data["invite_code"], 64)
            s = study(code.split("_")[0])
            group = voice.cohort(s, code)
            fields = dict(demographics={"cohort": group} if code != s["id"] else {})
            updates = []
        generate = (action == "reply" and s["status"] == "running" and
                    not p.get("probing") and not p.get("retried") and p.get("aiConsent"))
        if generate:
            answer = engine.clean(fields["text"], 2000)
            index = next((i for i, c in enumerate(s["cohorts"]) if c["name"] == p["cohort"]), None)
            context = cohort_context(s, index)[2]["variables"]
            brief = dict(objective=s["objective"], questions=s["questions"],
                         cohort_context=context["cohort_context"], cohort_insights=context["cohort_insights"],
                         turns=p["transcript"] + [dict(role="user", text=answer)])
    probe = None
    if generate:
        try:
            with CLI:
                probe = providers.codex("probe", brief, "")
        except ValueError:
            pass  # Keep the guide usable when the model is unavailable.
    with LOCK:
        if current:
            latest = next(q for q in s["sessions"] if q["id"] == p["id"])
            if uid in latest["telegramUpdates"]:
                return interview_result(latest)
            if latest is not p:
                raise ValueError("The interview changed. Send /resume to see the current question.")
        else:
            for other in DB["studies"]:
                for prior in other["sessions"]:
                    if prior.get("telegramKey") == key and (
                        prior["status"] == "active" or uid in prior["telegramUpdates"]
                    ):
                        return interview_result(prior)
        _, result = command(
            dict(action="reply" if action == "skip" else action, id=s["id"], **fields),
            generated_probe=probe,
            ai_consent=data.get("ai_consent") is True,
            telegram=dict(channel="telegram", telegramKey=key, telegramUpdates=updates + [uid],
                          inviteCode=p.get("inviteCode", s["id"]) if current else code),
        )
        return interview_result(next(p for p in s["sessions"] if p["id"] == result["pid"]))


def interview_result(p):
    active = p["status"] == "active"
    return dict(
        next_question=p["transcript"][-1]["text"] if active else None,
        interview_complete=not active,
        can_skip=active and p["canSkip"],
        stopped=p["status"] == "withdrawn",
    )


# Queue separately by study and source so polling never starts or repeats a model call.
ANALYSES = {}


def analysis_state(s, mode):
    missing = len(coding.missing(s, mode))
    running = (s["id"], mode) in ANALYSES
    note = s.get("analysisNotes", {}).get(mode, "")
    usable = len(research._accepted(s, mode))
    status = "idle"
    if running:
        status = "running"
        note = f"Analysing {missing} remaining interviews in batches of {s['batch']}."
    elif not missing:
        status = "ready" if usable else "idle"
        note = ""
    elif note or not shutil.which("codex") or os.getenv("FIELDWORK_OFFLINE"):
        status = "unavailable"
        note = note or "Codex is offline. Retry when connected."
    elif missing < usable:
        status = "partial"
    return dict(status=status, message=note, missing=missing)


def queue_analysis(s, mode, *, automatic=False):
    """Caller holds LOCK. Snapshot exact batch boundaries before the next wave starts."""
    key = (s["id"], mode)
    ids = coding.missing(s, mode)
    if not ids:
        return
    if os.getenv("FIELDWORK_OFFLINE") or not shutil.which("codex"):
        if automatic:
            return
        raise ValueError("Codex is unavailable. Check your CLI connection and retry.")
    if automatic:
        accepted = sorted(research._accepted(s, mode), key=lambda p: p.get("ended") or 0)
        size = len(accepted) % s["batch"] or s["batch"]
        latest = {p["id"] for p in accepted[-size:]}
        ids = [pid for pid in ids if pid in latest]
    running = key in ANALYSES
    if running and not automatic:
        return
    if not ids:
        return
    queue = ANALYSES.setdefault(key, [])
    size = s["batch"]
    queue.extend(ids[start : start + size] for start in range(0, len(ids), size))
    if not running:
        commit(
            s,
            dict(analysisStarted={**s.get("analysisStarted", {}), mode: time.time()}),
            "Analysis queued",
        )
        threading.Thread(target=analyse_batches, args=(key,), daemon=True).start()


def analyse_batches(key):
    sid, mode = key
    while True:
        with LOCK:
            s = study(sid)
            ids = ANALYSES[key].pop(0)
            data = coding.payload(s, mode, ids)
        note = ""
        rows = []
        try:
            if data["interviews"]:
                with CLI:
                    result = providers.codex("code_hypotheses", data, "", mode)
                rows = coding.validate(data, result)
                if len(rows) < len(data["hypotheses"]) * len(data["interviews"]):
                    note = "Some answers could not be verified. Retry to fill the gaps."
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, OSError):
            note = "Codex could not finish this batch. Check your connection and retry."
        with LOCK:
            s = study(sid)
            current = coding.payload(s, mode, ids)
            saved = {(r["mode"], r["pid"], r["hypothesis"]): r for r in s.get("coding", [])}
            for row in rows:
                pid, name = row["pid"], row["hypothesis"]
                if (
                    current["interviews"].get(pid) != data["interviews"][pid]
                    or name not in s["hypotheses"]
                ):
                    continue
                pair = (mode, pid, name)
                saved.setdefault(pair, dict(**row, mode=mode))
            end = not ANALYSES[key]
            if end:
                del ANALYSES[key]
            notes = {**s.get("analysisNotes", {}), mode: note}
            patch = dict(coding=list(saved.values()), analysisNotes=notes)
            if end:
                patch["analysisStarted"] = {**s.get("analysisStarted", {}), mode: 0}
            commit(s, patch, "Hypothesis analysis")
            if end:
                return


def launch_planning(s, force=False, text=""):
    """Caller holds LOCK. A newer request supersedes a pending clarification."""
    if s.get("phase") != "brief" or s["status"] != "draft":
        raise ValueError("The brief stage has ended.")
    chat = s["chat"] + ([dict(role="user", text=engine.clean(text, 2000))] if text else [])
    job = uuid.uuid4().hex
    draft = force or sum(turn["role"] == "user" for turn in chat) >= 4
    commit(
        s,
        dict(
            chat=chat,
            ai="pending",
            note="",
            phase="drafting" if draft else "brief",
            briefError=False,
            planningJob=job,
        ),
        "Start methodology" if draft else "Clarify brief",
    )
    threading.Thread(target=plan_study, args=(s["id"], job), daemon=True).start()


def plan_study(sid, job):
    while True:
        with LOCK:
            s = copy.deepcopy(study(sid))
            if s.get("planningJob") != job:
                return
            context = DB["context"]
        drafting = s["phase"] == "drafting"
        try:
            with CLI:
                result = providers.codex(
                    "design" if drafting else "brief", s, s["chat"][-1]["text"], "live", context
                )
            message = engine.clean(result["text"], 2000)
            patch = dict(
                chat=s["chat"] + [dict(role="assistant", text=message)],
                ai="ready",
                note="",
                briefError=False,
            )
            if drafting:
                patch.update(planning.methodology(s, result))
            elif result.get("ready") is True:
                patch.update(phase="drafting", ai="pending")
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
            patch = dict(
                phase="brief",
                ai="local",
                briefError=True,
                briefErrorStage="methodology" if drafting else "brief",
                note="Codex couldn't finish the methodology. Check your connection and retry."
                if drafting
                else "Codex couldn't respond. Retry or create the methodology now.",
            )
        with LOCK:
            current = study(sid)
            if current.get("planningJob") != job:
                return
            if patch["ai"] != "pending":
                patch["planningJob"] = ""
            commit(current, patch, "Research methodology" if drafting else "Brief conversation")
            if patch["ai"] != "pending":
                return


def review_plan(sid):
    with LOCK:
        s = copy.deepcopy(study(sid))
        if s["status"] != "draft" or not s["questions"]:
            raise ValueError("Create a methodology before requesting a review.")
        context = DB["context"]
    try:
        with CLI:
            result = providers.codex(
                "review_plan", s, "Check this revised guide and methodology.", "live", context
            )
        review = planning.plan_review(s, result)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        review = planning.basic_review(s)
    with LOCK:
        current = study(sid)
        if current["status"] != "draft" or any(s.get(k) != current.get(k) for k in engine.DRAFT):
            raise ValueError("The plan changed during review. Review the latest version.")
        commit(current, dict(planReview=review), "Plan review")
    return review


def discover_many(sid, data):
    searches = data.get("searches")
    limit = data.get("limit", 30)
    if (
        type(limit) is not int
        or not isinstance(searches, list)
        or not 1 <= len(searches) <= 3
        or not len(searches) <= limit <= 100
    ):
        raise ValueError("Choose 1–3 strategies with at least one profile each and up to 100 total.")
    with LOCK:
        s = study(sid)
        allowed = {item["id"] for item in discovery.strategies(s)}
        base, extra = divmod(limit, len(searches))
        requests = []
        for i, item in enumerate(searches):
            if not isinstance(item, dict) or item.get("strategy") not in allowed:
                raise ValueError("Choose distinct available strategies.")
            allowed.remove(item["strategy"])
            query, source = search_plan(s, item)
            if len(query) < 2:
                raise ValueError("Enter a valid profile query for each strategy.")
            requests.append(dict(strategy=source["strategy"], query=query, limit=base + int(i < extra)))
    result = dict(count=0, added=0, errors=[])
    for request in requests:
        try:
            counts = run_search(sid, request)
        except ValueError as exc:
            result["errors"].append(f"{request['strategy']} · {exc}")
            if "key" in str(exc).lower() or "credit" in str(exc).lower():
                break
        else:
            result["count"] += counts["count"]
            result["added"] += counts["added"]
    return result


def edit_roster(s, data):
    cohort = data.get("cohort", "")
    if cohort != "" and cohort not in [c["name"] for c in s["cohorts"]]:
        raise ValueError("Choose a current cohort or leave it unassigned.")
    if data["action"] == "add_contact":
        name = engine.clean(data["name"], 100)
        username = engine.clean(data["username"], 33).removeprefix("@")
        if not re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{3,31}", username):
            raise ValueError("Enter a Telegram username with letters, numbers and underscores.")
        contacts = s.get("contacts", [])
        if any(c["username"].casefold() == username.casefold() for c in contacts):
            raise ValueError("This Telegram contact is already on your list.")
        contact = dict(id=uuid.uuid4().hex[:12], name=name, username=username, cohort=cohort)
        commit(s, dict(contacts=[*contacts, contact]), "Manual Telegram contact")
        return {"id": contact["id"]}
    pids = data.get("pids") if data["action"] == "assign_many" else [data.get("pid")]
    if not isinstance(pids, list) or not pids:
        raise ValueError("Select at least one prospect.")
    for pid in pids:
        prospect(s, pid)
    chosen = set(pids)
    profiles = [{**p, "proposedCohort": cohort} if p["id"] in chosen else p for p in s["profiles"]]
    commit(s, dict(profiles=profiles), "Proposed recruitment group")
    return dict(count=len(chosen))


def volunteer_probe(sid, data):
    """Run the model outside the workspace lock. Commit only to the original open turn."""
    with LOCK:
        s = study(sid)
        p = next(
            (row for row in s["sessions"] if row["id"] == data["pid"] and row["mode"] == "live"), None
        )
        if (
            not p
            or p["status"] != "active"
            or s["status"] != "running"
            or p.get("probing")
            or p.get("retried")
            or not p.get("aiConsent")
            or p.get("channel") == "telegram"
        ):
            return None, None
        answer = engine.clean(data["text"], 2000)
        turns = [dict(role=t["role"], text=providers.redact(t["text"])) for t in p["transcript"]]
        turns.append(dict(role="user", text=providers.redact(answer)))
        brief = dict(objective=s["objective"], questions=s["questions"], turns=turns)
    try:
        with CLI:
            result = providers.codex("probe", brief, "")
        return p, result
    except (ValueError, TypeError, KeyError):
        return p, None


def save_voice(data):
    cid = voice.conversation_id(data["cid"])
    turns = voice.transcript(data["turns"])
    with LOCK:
        s = study(data["id"])
        group = voice.cohort(s, data["invite"])
        for other in DB["studies"]:
            for p in other["sessions"]:
                if p.get("voiceId") == cid:
                    if other is not s or group != p["cohort"]:
                        raise ValueError("Conversation already assigned.")
                    return {"pid": p["id"], "duplicate": True}
        if s["mode"] == "sim" or s["status"] != "running":
            raise ValueError("Open a running volunteer study.")
        p = engine.volunteer(s)
        p.update(name="Voice " + p["id"][-4:], cohort=group, status="review", channel="elevenlabs",
                 transcript=turns, voiceId=cid, ended=time.time(), reason="Check consent and required answers")
        commit(s, {"sessions": s["sessions"] + [p]}, "Voice transcript")
        return {"pid": p["id"]}


def sync_voice():
    global VOICE_STATUS
    token = voice.key()
    if not token:
        raise ValueError("Set ELEVENLABS_API_KEY in telegram-demo/.env first.")
    if not VOICE_SYNC.acquire(blocking=False):
        return "Sync in progress"
    try:
        with LOCK:
            studies = [s for s in DB["studies"] if s["status"] == "running" and s["mode"] != "sim"]
            if not studies:
                return "No running volunteer studies"
            since = min(s.get("launched") or s["created"] for s in studies)
            ids = {s["id"] for s in studies}
            seen = {p["voiceId"] for s in studies for p in s["sessions"] if "voiceId" in p}
        count = 0
        for item in voice.remote(token, since, seen):
            if item["id"] in ids:
                try:
                    count += int(not save_voice(item).get("duplicate"))
                except ValueError:
                    continue
        VOICE_STATUS = f"Synced {time.strftime('%H:%M')} · {count} new"
    except (OSError, ValueError, TypeError, KeyError, AttributeError, http.client.HTTPException):
        VOICE_STATUS = "Sync failed. Check ElevenLabs read access and connection."
    finally:
        VOICE_SYNC.release()
    return VOICE_STATUS


def voice_worker():
    while True:
        if voice.key():
            sync_voice()
        time.sleep(90)


def command(data, *, telegram=None, generated_probe=None, ai_consent=False):
    global KEY, REV
    name = data["action"]
    sid = str(data.get("id", ""))
    if name == "syncVoice":
        return sid, {"message": sync_voice()}
    if name == "voiceContact":
        if data.get("confirmed") is not True:
            raise ValueError("Confirm one contact lookup.")
        with LOCK:
            profile = prospect(study(sid), data["pid"]).copy()
        return sid, {"emails": providers.contact_options(crust_key(), profile)}
    if name == "connect":
        key = engine.clean(data["key"], 1024)
        if not local_key.valid(key):
            raise ValueError("Check the API key format.")
        remember = data.get("remember") is True
        with LOCK:
            if remember:
                local_key.save(ENV_FILE, key)
            KEY = "" if remember else key
            REV += 1
        return sid, {"saved": remember}
    if sid and name not in ("context", "create", "followup", "brief", "methodology"):
        with LOCK:
            if study(sid).get("phase") in ("brief", "drafting"):
                raise ValueError("Finish creating the methodology first.")
    if name in ("brief", "methodology"):
        with LOCK:
            s = study(sid)
            if s["ai"] == "pending" and name == "brief":
                raise ValueError("A response is already in progress.")
            launch_planning(s, name == "methodology", data.get("text", ""))
        return sid, {}
    if name == "analyse":
        mode = data.get("mode")
        if mode not in ("sim", "live"):
            raise ValueError("Choose a response source.")
        with LOCK:
            s = study(sid)
            queue_analysis(s, mode)
            return sid, analysis_state(s, mode)
    if name == "review_plan":
        return sid, review_plan(sid)
    if name == "discover_many":
        return sid, discover_many(sid, data)
    if name == "enrich":
        return sid, enrich_prospect(sid, data)
    if name in ("assign", "assign_many", "add_contact"):
        with LOCK:
            return sid, edit_roster(study(sid), data)
    if name == "discover":
        return sid, run_search(sid, data)
    if name == "assist":
        task = data.get("task", "design")
        if task not in ("report", "design", "audience", "director"):
            raise ValueError("Invalid task")
        with LOCK:
            s = study(sid)
            if task in ("design", "audience") and s["status"] != "draft":
                raise ValueError("This guide is in use.")
        mode = "sim" if data.get("mode") == "sim" else "live"
        return sid, assist(sid, task, str(data.get("text") or "Refine this study.")[:2000], mode)
    source_turn = None
    if name == "reply" and not telegram and not data.get("skip"):
        source_turn, generated_probe = volunteer_probe(sid, data)
    with LOCK:
        if name == "context":
            changes = dict(
                brand=engine.clean(data.get("brand") or DB["brand"], 90),
                context=str(data.get("context", ""))[:3500],
            )
            store.append(CSV, [dict(kind="context", data=changes)])
            DB.update(changes)
            REV += 1
            return "", {}
        if name in ("create", "followup"):
            source = str(data.get("source", ""))
            s = engine.create(data["prompt"], source)
            if name == "followup" and sid:
                parent = study(sid)
                mode = "sim" if data.get("mode") == "sim" else "live"
                s["source"] = parent["title"] + " · " + ("Simulation" if mode == "sim" else "Volunteer")
                s["parent"] = sid
                s["prior"] = dict(
                    source=s["source"],
                    question=parent["objective"],
                    summary=research.findings(parent, mode)["answer"],
                )
            if data.get("staged") is True:
                planning.brief_start(s)
            elif shutil.which("codex") and not os.getenv("FIELDWORK_OFFLINE"):
                s["ai"] = "pending"
            store.append(CSV, [dict(id=s["id"], kind="create", data=s)])
            DB["studies"].append(s)
            REV += 1
            if s.get("phase") == "brief":
                launch_planning(s)
            elif s["ai"] == "pending":
                threading.Thread(
                    target=assist, args=(s["id"], "design", s["prompt"], "live", True), daemon=True
                ).start()
            return s["id"], {}
        s = study(sid)
        mode = "sim" if data.get("mode") == "sim" else "live"
        result = {}
        if name in ("chat", "save"):
            if name == "chat":
                text = engine.clean(data["text"], 1500)
                update = engine.clarify(s, text)
                update["chat"] = s["chat"] + [
                    dict(role="user", text=text),
                    dict(
                        role="assistant",
                        text="Updated the brief. Which comparison would challenge your hypothesis?",
                    ),
                ]
            else:
                update = engine.edit(s, data["patch"])
            if update and s["ai"] == "pending":
                update.update(ai="local", note="Edited manually")
        elif name == "enable_live":
            if s["mode"] != "sim" or s["status"] not in ("complete", "running"):
                raise ValueError("Open a running or completed simulation first.")
            update = dict(mode="both", status="running")
        elif name == "launch":
            if s["status"] != "draft":
                raise ValueError("Study already launched.")
            if data["mode"] not in ("sim", "live", "both"):
                raise ValueError("Choose a research mode.")
            update = dict(status="running", mode=data["mode"], launched=time.time())
            if s["ai"] == "pending":
                update["ai"] = "local"
            update.update(research.tick({**s, **update}, time.time()))
        elif name in ("pause", "resume"):
            if s["status"] != ("running" if name == "pause" else "paused"):
                raise ValueError("Refresh the study status.")
            update = {"status": "paused" if name == "pause" else "running"}
        elif name == "advance":
            update = step_through(s)
        elif name == "ask":
            text = engine.clean(data["text"], 1200)
            answer = engine.answer(s, mode, text)
            update = dict(
                qa=s["qa"]
                + [
                    dict(role="user", text=text, mode=mode),
                    dict(role="assistant", text=answer, mode=mode),
                ]
            )
            result = dict(text=answer, engine="Local evidence")
        elif name in ("begin", "reply", "stop", "reviewVoice"):
            if name != "stop" and (s["status"] != "running" or s["mode"] == "sim"):
                raise ValueError("Open a running volunteer or mixed study.")
            sessions = list(s["sessions"])
            if name == "begin":
                if (
                    sum(p["mode"] == "live" and p["status"] in ("usable", "active") for p in sessions)
                    >= s["target"]
                ):
                    raise ValueError("All interview slots are filled.")
                p = engine.volunteer(s, data.get("demographics"))
                if telegram:
                    p["aiConsent"] = ai_consent
                else:
                    p["aiConsent"] = data.get("adaptive") is True
                    if data.get("contactId"):
                        contact = next(
                            (c for c in s.get("contacts", []) if c["id"] == data["contactId"]), None
                        )
                        if not contact:
                            raise ValueError("Choose a saved contact.")
                        if any(
                            q.get("contactId") == contact["id"] and q["status"] in ("usable", "active")
                            for q in sessions
                        ):
                            raise ValueError("This contact already has an interview.")
                        p.update(contactId=contact["id"], name=contact["name"])
                    elif data.get("name"):
                        p["name"] = engine.clean(data["name"], 100)
                sessions.append(p)
            else:
                pos = next(
                    (
                        i
                        for i, p in enumerate(sessions)
                        if p["id"] == data["pid"] and p["mode"] == "live"
                        and p["status"] == ("review" if name == "reviewVoice" else "active")
                    ),
                    None,
                )
                if pos is None:
                    raise ValueError("No open volunteer session.")
                if source_turn is not None and sessions[pos] is not source_turn:
                    raise ValueError(
                        "Interview changed while preparing the question. Refresh before replying."
                    )
                if name == "reviewVoice":
                    accept = data["accept"]
                    if type(accept) is not bool or sessions[pos].get("channel") != "elevenlabs":
                        raise ValueError("Review an ElevenLabs interview.")
                    if accept and sum(q["mode"] == "live" and q["status"] in ("usable", "active")
                                      for q in sessions) >= s["target"]:
                        raise ValueError("All interview slots are filled.")
                    p = dict(sessions[pos], status="usable" if accept else "rejected",
                             reason="" if accept else "Excluded during voice review", reviewed=time.time())
                elif name == "stop":
                    p = {
                        **sessions[pos],
                        "status": "withdrawn",
                        "reason": "Stopped by participant",
                        "ended": time.time(),
                    }
                else:
                    p = engine.respond(
                        s,
                        sessions[pos],
                        data.get("text", ""),
                        data.get("skip", False),
                        generated_probe=generated_probe,
                    )
                sessions[pos] = p
            if telegram:
                p.update(telegram)
            update = {"sessions": sessions}
            result = {"pid": p["id"]}
            if p["status"] != "active":
                update["feed"] = s["feed"] + [
                    dict(
                        title=p["name"] + " · " + p["status"],
                        mode="live",
                        text=p["reason"] or "Interview completed",
                        time=time.time(),
                    )
                ]
                done = sum(q["status"] == "usable" and q["mode"] == "live" for q in sessions)
                if p["status"] == "usable" and (done % s["batch"] == 0 or done == s["target"]):
                    decision = research.review({**s, **update}, "live")
                    if decision:
                        update["decisions"] = s["decisions"] + [decision]
                if done >= s["target"] and (
                    s["mode"] == "live"
                    or research.metrics(s, "sim", time.time())["usable"] >= s["target"]
                ):
                    update["status"] = "complete"
        else:
            raise ValueError("Unknown action.")
        commit(s, update, name)
        return sid, result


def worker():
    while True:
        time.sleep(1.5)
        with LOCK:
            for s in DB["studies"]:
                try:
                    patch = research.tick(s, time.time())
                    if patch:
                        if s["mode"] == "both" and all(
                            sum(p["status"] == "usable" and p["mode"] == m for p in patch["sessions"])
                            >= s["target"]
                            for m in ("sim", "live")
                        ):
                            patch["status"] = "complete"
                        commit(s, patch, "simulated turn")
                except Exception:
                    traceback.print_exc()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, value, status=200, mime="application/json"):
        body = (
            value
            if isinstance(value, bytes)
            else json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
        )
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        extra = ""
        if urlsplit(self.path).path == "/static/voice.html":
            extra = ("; script-src 'self' https://cdn.jsdelivr.net blob: 'wasm-unsafe-eval'; "
                     "worker-src 'self' blob:; connect-src 'self' https://api.elevenlabs.io "
                     "wss://api.elevenlabs.io blob: data:; media-src 'self' blob: data:")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'" + extra,
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        hosts = [f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")]
        return self.headers.get("Host") in hosts and (
            not self.headers.get("Origin") or self.headers["Origin"] in ["http://" + h for h in hosts]
        )

    def do_GET(self):
        if not self.allowed():
            return self.respond({}, 403)
        path = urlsplit(self.path).path
        if path == "/api/state":
            return self.respond(snapshot())
        if path == "/review.js" and REVIEW.is_file() and not os.getenv("FIELDWORK_PRODUCTION"):
            return self.respond(REVIEW.read_bytes(), mime="text/javascript")
        file = (
            "index.html"
            if path == "/"
            else path.removeprefix("/static/")
            if path.startswith("/static/")
            else ""
        )
        if file not in FILES or not (ROOT / "static" / file).is_file():
            return self.respond({}, 404)
        self.respond(
            (ROOT / "static" / file).read_bytes(),
            mime={".html": "text/html", ".js": "text/javascript", ".css": "text/css"}[Path(file).suffix],
        )

    def do_POST(self):
        if not self.allowed():
            return self.respond({}, 403)
        if self.path not in ("/api/action", "/api/interview/respond", "/api/voice", "/api/voice/config"):
            return self.respond({}, 404)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 150000:
                raise ValueError("Expected a small JSON request.")
            payload = json.loads(self.rfile.read(length))
            if self.path == "/api/voice/config":
                with LOCK:
                    s = study(payload["invite"].split("_")[0])
                    voice.cohort(s, payload["invite"])
                    if s["mode"] == "sim" or s["status"] != "running":
                        raise ValueError("This study is not accepting voice interviews.")
                    index = payload["invite"].partition("_c")[2]
                    return self.respond(cohort_context(s, int(index) if index else None)[2])
            if self.path == "/api/voice":
                if payload.get("consent") is not True:
                    raise ValueError("Consent required.")
                return self.respond(save_voice(payload))
            if self.path == "/api/interview/respond":
                return self.respond(interview_turn(payload))
            sid, result = command(payload)
            self.respond(dict(state=snapshot(), id=sid, result=result))
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            self.respond(
                dict(error=str(exc) if isinstance(exc, ValueError) else "Invalid form fields."), 400
            )
        except Exception:
            traceback.print_exc()
            self.respond(dict(error="Operation failed. Check the server console."), 500)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--csv", type=Path, default=CSV)
    parser.add_argument("--empty", action="store_true")
    parser.add_argument("--telegram", action="store_true", help="Enable Telegram volunteer interviews")
    parser.add_argument(
        "--open", action="store_true", help="Open the local workspace in your web browser"
    )
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as error:
        if args.telegram or not args.open or error.errno != errno.EADDRINUSE:
            raise
        existing = http.client.HTTPConnection("127.0.0.1", args.port, timeout=2)
        try:
            existing.request("GET", "/")
            if b"<title>Fieldwork" not in existing.getresponse().read(2048):
                raise SystemExit("Port is busy. Start Fieldwork with a different --port.")
        finally:
            existing.close()
        webbrowser.open(f"http://127.0.0.1:{args.port}/")
        return
    initialize(args.csv, not args.empty)
    if args.telegram:
        global TELEGRAM
        TELEGRAM = telegram_bot.Bot(ROOT / "telegram-demo" / ".env", interview_turn, telegram_study)
        TELEGRAM.check()
        threading.Thread(target=TELEGRAM.poll, daemon=True).start()
        print("Telegram enabled for @volcanointerviewbot", flush=True)
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=voice_worker, daemon=True).start()
    print(f"Fieldwork ready at http://127.0.0.1:{args.port}/", flush=True)
    if args.open:
        webbrowser.open(f"http://127.0.0.1:{args.port}/")
    server.serve_forever()


if __name__ == "__main__":
    main()
