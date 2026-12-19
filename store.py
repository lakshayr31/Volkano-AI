"""Append-only local research history. The HTTP layer serialises read/modify/write."""

import csv
import json
import math
import os
import time
import uuid
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl


def _lock(handle, exclusive):
    # Closing the file releases the lock. Windows readers serialize with writers.
    if os.name == "nt":
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
    else:
        fcntl.flock(handle, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)


FIELDS = [
    "event_id",
    "timestamp_utc",
    "workspace_id",
    "experiment_id",
    "cohort_id",
    "participant_id",
    "mode",
    "kind",
    "payload_json",
]
# A single session-list patch can contain several dozen multiline interviews.
csv.field_size_limit(128 * 1024 * 1024)


def _row(event):
    kind, data = event["kind"], event["data"]
    stamp = float(event.get("time", time.time()))
    study_id = event.get("id", "")
    if not kind or not isinstance(data, dict) or not math.isfinite(stamp):
        raise ValueError("Expected event kind, object payload and finite time")
    if kind in {"create", "patch"} and (not study_id or data.get("id", study_id) != study_id):
        raise ValueError("A study needs a consistent ID")
    participant_id = event.get("participant_id", "")
    if kind == "session":
        if not study_id or not data.get("id") or participant_id not in ("", data["id"]):
            raise ValueError("A session needs consistent study and participant IDs")
        participant_id = data["id"]
    return [
        str(event.get("event_id") or uuid.uuid4().hex),
        stamp,
        event.get("workspace_id", "local"),
        study_id,
        event.get("cohort_id", ""),
        participant_id,
        event.get("mode", data.get("mode", "") if kind == "session" else ""),
        kind,
        json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
    ]


def _reader(handle):
    handle.seek(0)
    reader = csv.reader(handle, strict=True)
    if next(reader, FIELDS) != FIELDS:
        raise ValueError("Unexpected CSV header. Check the selected Fieldwork ledger.")
    return reader


def append(path, events):
    """Return newly committed event IDs. Explicit IDs allow idempotent retries."""
    events = list(events)
    rows = [_row(event) for event in events]
    if not rows:
        return []
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a+", encoding="utf-8", newline="") as handle:
        _lock(handle, exclusive=True)
        reader = _reader(handle)
        seen = set()
        if any(event.get("event_id") for event in events):
            seen.update(row[0] for row in reader if row)
        handle.seek(0, os.SEEK_END)
        writer = csv.writer(handle)
        if not handle.tell():
            writer.writerow(FIELDS)
        written = []
        for row in rows:
            if row[0] not in seen:
                writer.writerow(row)
                written.append(row[0])
                seen.add(row[0])
        handle.flush()
        os.fsync(handle.fileno())
        return written


def read(path):
    """Read events in commit order. Never silently skip damaged research history."""
    if not Path(path).exists():
        return []
    events = []
    with Path(path).open(encoding="utf-8", newline="") as handle:
        _lock(handle, exclusive=False)
        reader = _reader(handle)
        try:
            for row in reader:
                eid, stamp, workspace, sid, cohort, pid, mode, kind, payload = row
                data = json.loads(payload)
                if not eid or not kind or not math.isfinite(float(stamp)) or not isinstance(data, dict):
                    raise ValueError("Invalid event")
                events.append(
                    dict(
                        event_id=eid,
                        time=float(stamp),
                        workspace_id=workspace,
                        id=sid,
                        cohort_id=cohort,
                        participant_id=pid,
                        mode=mode,
                        kind=kind,
                        data=data,
                    )
                )
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"Invalid Fieldwork CSV record at line {reader.line_num}") from exc
    return events


def materialize(events):
    """Fold patches by study, retaining audit events only in the original ledger."""
    workspace = {"brand": "", "context": ""}
    studies = {}
    for event in events:
        kind, data, sid = event["kind"], event["data"], event.get("id", "")
        if kind == "context":
            workspace.update({key: data[key] for key in ("brand", "context") if key in data})
        elif kind == "create":
            if not sid or sid in studies or data.get("id", sid) != sid:
                raise ValueError("Invalid or duplicate study ID in CSV")
            studies[sid] = {**data, "id": sid}
        elif kind == "patch":
            if sid not in studies or data.get("id", sid) != sid:
                raise ValueError("Missing or inconsistent study ID in CSV patch")
            studies[sid].update(data)
        elif kind == "session":
            if sid not in studies or not data.get("id"):
                raise ValueError("Session is missing a study or participant")
            sessions = list(studies[sid].get("sessions", []))
            index = next((i for i, p in enumerate(sessions) if p["id"] == data["id"]), None)
            if index is None:
                sessions.append(data)
            else:
                sessions[index] = data
            studies[sid]["sessions"] = sessions
    return {**workspace, "studies": list(studies.values())}
