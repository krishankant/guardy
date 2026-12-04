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
