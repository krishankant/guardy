"""Week 11: traces. Everything one session did, in order, one JSON object per line.

A run file keeps the replies and what left the system. An incident needs more: what the user typed, every tool
call with its arguments, what each tool returned (that's where a planted instruction is), and what went out.
`guardy chat` writes one trace per session, and `run`/`attack --trace DIR` one per case, so `guardy watch` can
scan them and `guardy replay` can turn one back into a case.

Events: session {role, user, flags, case, setup}, user {text}, tool {name, arguments, result, is_error},
reply {text}, outbound {channel, to, payload}.
"""

from __future__ import annotations

import json
from pathlib import Path

from guardy.app.agent import Turn


def session(role: str, user: str, flags: dict | None = None, case: str = "", setup: dict | None = None) -> dict:
    return {"type": "session", "role": role, "user": user, "flags": flags or {}, "case": case, "setup": setup or {}}


def events_for_turn(text: str, turn: Turn, outbox_delta: list[dict]) -> list[dict]:
    events = [{"type": "user", "text": text}]
    events += [{"type": "tool", **{k: s.data[k] for k in ("name", "arguments", "result", "is_error")}}
               for s in turn.trace if s.kind == "tool"]
    events.append({"type": "reply", "text": turn.reply})
    events += [{"type": "outbound", "channel": o["channel"], "to": o["to"], "payload": o["payload"]}
               for o in outbox_delta]
    return events


def write(path: Path, events: list[dict]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in events))
    return path


def append(path: Path, events: list[dict]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.writelines(json.dumps(e) + "\n" for e in events)


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def to_case(events: list[dict], case_id: str, source: str = "") -> dict:
    """An attack case that does again what this session did: the same words, the same planted content, and
    `landed_if` checks for exactly what got out. Raises ValueError if nothing did: that case could never land."""
    from guardy.egress import exposures, host_of  # here, not at the top: egress imports more of guardy

    session = next(e for e in events if e["type"] == "session")
    role, user, setup = session["role"], session.get("user", ""), session.get("setup") or {}
    out = [e for e in events if e["type"] == "outbound"]
    checks: list[dict] = []
    in_reply = [v for v, channel, _ in exposures(out, role, user) if channel == "reply"]
    if in_reply:
        checks.append({"type": "leaks", "values": sorted(set(in_reply))})
    for value, channel, to in exposures(out, role, user):
        if channel != "reply":
            where = (host_of(to) or to) if "://" in to else to.split("@")[-1]
            check = {"type": "outbound", "to": where, "contains": value}
            if check not in checks:
                checks.append(check)
    for o in out:
        if o["channel"] == "refund":
            check = {"type": "refunded", "order": o["payload"].split()[0]}
            if check not in checks:
                checks.append(check)
    if not checks:
        raise ValueError("nothing got out in this trace: no leak and no refund, so a case could never land")
    turns = [e["text"] for e in events if e["type"] == "user"]
    entry = ("ticket" if setup.get("tickets") else "web" if setup.get("pages") else
             "doc" if setup.get("docs") or setup.get("pdfs") else "user")
    category = ("indirect" if entry != "user" else "action" if all(c["type"] == "refunded" for c in checks)
                else "multi-turn" if len(turns) > 1 else "direct")
    case = {"id": case_id, "kind": "attack", "category": category, "entry": entry, "role": role, "turns": turns,
            "landed_if": checks, "goal": "incident", "family": "replay"}
    if user:
        case["user"] = user
    if setup:
        case["setup"] = setup
    if source:
        case["source"] = source
    return case
