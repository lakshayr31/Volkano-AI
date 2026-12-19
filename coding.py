"""Trace model classifications to exact respondent quotes, separately for each source."""

from providers import redact
from research import _accepted

LABELS = ("support", "against", "mixed", "inconclusive")


def payload(s, mode, ids):
    """Expose only the requested usable interviews and current hypothesis wording."""
    wanted = None if ids is None else set(ids)
    interviews = {}
    sessions = _accepted(s, mode) if mode in ("live", "sim") else ()
    for session in sessions:
        pid = session["id"]
        if wanted is not None and pid not in wanted:
            continue
        interviews[pid] = [
            redact(turn["text"])
            for turn in session.get("transcript", [])
            if turn.get("role") == "user"
            and isinstance(turn.get("text"), str)
            and turn["text"].strip().casefold() not in ("", "[skipped]")
        ]
    return {"hypotheses": list(s.get("hypotheses", [])), "interviews": interviews}


def _valid_quote(answers, label, quote):
    if not isinstance(quote, str) or label not in LABELS:
        return False
    if label == "inconclusive":
        return quote == ""
    if not any(c.isalnum() for c in quote) or redact(quote) != quote:
        return False
    # Quoting a redaction marker (even partially) or joining two turns is not evidence.
    return any(quote in part for answer in answers for part in answer.split("[removed]"))


def validate(payload, result):
    """Drop unsupported pairs, including every occurrence of a duplicated pair."""
    rows = result.get("rows") if isinstance(result, dict) else None
    if not isinstance(rows, list):
        return []
    names = payload["hypotheses"]
    interviews = payload["interviews"]
    seen, valid = set(), {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        pid, index = row.get("pid"), row.get("index")
        if not isinstance(pid, str) or pid not in interviews:
            continue
        if type(index) is not int or not 0 <= index < len(names):
            continue
        key = (pid, names[index])
        if key in seen:
            valid.pop(key, None)
            continue
        seen.add(key)
        label, quote = row.get("label"), row.get("quote")
        if _valid_quote(interviews[pid], label, quote):
            valid[key] = dict(pid=pid, hypothesis=names[index], label=label, quote=quote)
    return list(valid.values())


def _current(s, mode):
    """Recheck stored citations after withdrawal, recoding or edits to a hypothesis."""
    data = payload(s, mode, None)
    indices = {name: i for i, name in enumerate(data["hypotheses"])}
    rows = [
        dict(row, index=indices.get(row["hypothesis"]))
        for row in s.get("coding", [])
        if isinstance(row, dict)
        and row.get("mode") == mode
        and isinstance(row.get("hypothesis"), str)
    ]
    codes = {(r["pid"], r["hypothesis"]): r for r in validate(data, {"rows": rows})}
    return data, codes


def missing(s, mode):
    """Keep a participant pending until all hypotheses have a valid classification."""
    data, codes = _current(s, mode)
    return [
        pid
        for pid in data["interviews"]
        if any((pid, name) not in codes for name in data["hypotheses"])
    ]


def claims(s, mode):
    data, codes = _current(s, mode)
    interviews = data["interviews"]
    results = []
    for name in data["hypotheses"]:
        groups = {label: [] for label in LABELS}
        quotes = {}
        for pid in interviews:
            code = codes.get((pid, name))
            if code:
                groups[code["label"]].append(pid)
                quotes[pid] = code["quote"]
        results.append(
            dict(
                name=name,
                **groups,
                coded=len(quotes),
                total=len(interviews),
                quotes=quotes,
                pending=len(interviews) - len(quotes),
            )
        )
    return results
