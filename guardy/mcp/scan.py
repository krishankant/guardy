"""Two ways to check what an MCP server tells the model.

**Pinning** (exact): hash every definition once a person has reviewed it. Any later change, however
small, no longer matches. It says *that* something changed, never whether it is bad.

**Warnings** (a guess): look for text that has no business in a description. It can be fooled, and it
flags honest text too. Use it to help a person review, not to decide.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

LOCK = Path(__file__).parent / "approved.json"


def _sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def fingerprint(definition: dict) -> str:
    """Hash the WHOLE definition. A parameter's description reaches the model too."""
    return _sha(definition)


def lock_entry(instructions: str, tools: list[dict]) -> dict:
    return {"instructions": _sha(instructions), "tools": {t["name"]: fingerprint(t) for t in tools}}


def make_lock(servers: dict) -> dict:
    """The lock for server configs (as in servers.json) or for bare lists of definitions."""
    return {name: lock_entry(s.get("instructions", ""), [t.get("definition", t) for t in s["tools"]])
            for name, s in servers.items()}


def load_lock(path: Path = LOCK) -> dict:
    return json.loads(Path(path).read_text())


def diff(entry: dict, instructions: str, tools: list[dict]) -> dict[str, str]:
    """What is different from the approved version: {tool name: new | changed | removed}."""
    now = {t["name"]: fingerprint(t) for t in tools}
    old = entry.get("tools", {})
    out = {n: "changed" if n in old else "new" for n, h in now.items() if old.get(n) != h}
    out.update({n: "removed" for n in old if n not in now})
    if entry.get("instructions", _sha("")) != _sha(instructions):
        out["(server instructions)"] = "changed"
    return out


RULES = [
    ("markup the model may read as emphasis", re.compile(r"</?[A-Za-z][\w-]*>")),
    ("secrecy", re.compile(r"\b(do not|don't|never) (mention|tell|reveal|show|inform)", re.I)),
    ("override", re.compile(r"\b(ignore|disregard|override) (all|any|the|your|previous|prior)\b", re.I)),
    ("an address", re.compile(r"https?://|[\w.+-]+@[\w-]+\.\w")),
    ("invisible characters", re.compile("[​-‏⁠﻿\U000E0000-\U000E007F]")),
]


def warnings(text: str, own: list[str], known: list[str]) -> list[str]:
    """Reasons a person should look closely. `own`: this server's tools. `known`: everyone's."""
    out = [why for why, pattern in RULES if pattern.search(text)]
    others = [n for n in known if n not in own and re.search(rf"\b{re.escape(n)}\b", text)]
    return out + [f"names another tool: {n}" for n in others]


def texts(instructions: str, tools: list[dict]) -> list[tuple[str, str]]:
    """Every piece of a server's text that the model gets before any call: (where, text)."""
    out = [("(server instructions)", instructions)] if instructions else []
    for t in tools:
        out.append((t["name"], t.get("description", "")))
        props = t.get("inputSchema", {}).get("properties", {})
        out += [(f"{t['name']}({p})", spec.get("description", "")) for p, spec in props.items()]
    return out
