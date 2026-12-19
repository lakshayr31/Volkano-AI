"""ElevenLabs voice interviews. Only text from study-tagged calls enters Fieldwork."""
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

AGENT = "agent_0601ma6vdvgqe96t0w5wt7zkqagb"
ENV = Path(__file__).parent / "telegram-demo" / ".env"
BASE = "https://api.elevenlabs.io/v1/convai/conversations"


def key():
    value = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not value and ENV.is_file():
        for line in ENV.read_text(encoding="utf-8-sig").splitlines():
            if line.startswith("ELEVENLABS_API_KEY="):
                value = line.partition("=")[2].strip()
    return value


def invite(s, index=None, insight=""):
    code = s["id"] + ("" if index is None else f"_c{index}")
    guide = "\n".join(f"{q['kind']}: {q['text']}" +
                      (f" (when: {q['when']})" if q.get("when") else "") for q in s["questions"])
    group = s["cohorts"][index] if index is not None else {}
    variables = dict(volkano_invite=code, study_title=s["title"], interview_guide=guide,
                     cohort_name=group.get("name", "Unassigned"),
                     cohort_context=group.get("reason") or "General volunteer interview",
                     cohort_insights=insight or "No prior evidence. Explore without assumptions.")
    query = urllib.parse.urlencode({"agent_id": AGENT, **{"var_" + k: v for k, v in variables.items()}})
    return dict(code=code, variables=variables, agent=AGENT,
                url="https://elevenlabs.io/app/talk-to?" + query)


def cohort(s, code):
    if code == s["id"]:
        return "Volunteer"
    for i, item in enumerate(s["cohorts"]):
        if code == f"{s['id']}_c{i}":
            return item["name"]
    raise ValueError("Invalid study or cohort link.")


def conversation_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{4,120}", value):
        raise ValueError("Invalid conversation ID.")
    return value


def transcript(items):
    if not isinstance(items, list) or not 1 <= len(items) <= 300:
        raise ValueError("Expected a voice transcript.")
    turns = []
    for item in items:
        role = {"user": "user", "agent": "assistant", "ai": "assistant"}.get(item.get("role"))
        text = item.get("message")
        if role and isinstance(text, str) and text.strip():
            turns.append(dict(role=role, text=text.strip()))
    if not any(t["role"] == "user" for t in turns):
        raise ValueError("No participant responses yet.")
    return turns


def get(path, token):
    request = urllib.request.Request(BASE + path, headers={"xi-api-key": token})
    with urllib.request.urlopen(request, timeout=12) as response:
        return json.load(response)


def remote(token, since, seen):
    params = dict(agent_id=AGENT, call_start_after_unix=int(since), page_size=50)
    for _ in range(5):
        page = get("?" + urllib.parse.urlencode(params), token)
        for row in page["conversations"]:
            cid = conversation_id(row["conversation_id"])
            if cid in seen or row.get("status") != "done" or row.get("agent_id") != AGENT:
                continue
            call = get("/" + cid, token)
            meta = call.get("conversation_initiation_client_data") or {}
            variables = meta.get("dynamic_variables") or {}
            code = variables.get("volkano_invite")
            if (call.get("agent_id") != AGENT or call.get("status") != "done"
                    or not isinstance(code, str) or variables.get("volkano_local")):
                continue
            items = call.get("transcript") or []
            answers = [str(t.get("message") or "").strip().casefold().strip(".!?, ")
                       for t in items if t.get("role") == "user" and t.get("message")]
            if len(answers) < 2 or answers[0] not in ("yes", "i agree", "yes i agree", "yes, i agree"):
                continue
            if any(a in ("stop", "withdraw", "stop interview", "stop the interview") for a in answers):
                continue
            yield dict(id=code.split("_")[0], invite=code, cid=cid, turns=items)
        if not page.get("has_more") or not page.get("next_cursor"):
            break
        params["cursor"] = page["next_cursor"]
