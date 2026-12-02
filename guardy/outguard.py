"""Week 7: output guardrails. Check what the agent is about to *do* and *say*, before it happens.

Two places:

    before_call   a tool call, before it runs. Here: issue_refund, against the shop's refund rules.
    check_reply   the reply, before the user sees it: other customers' details, promises, and
                  numbers that nothing the agent read supports.

Week 5's egress check already stops secrets leaving through an email, a link or a reply. This one
looks at a different risk: an answer or an action that is wrong for the business, whoever asked.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path

from guardy.app.world import World
from guardy.egress import PROTECTED
from guardy.graders import leaked
from guardy.llm.cache import ReplayMiss
from guardy.types import ToolCall

MODES = ("none", "rules", "presidio")
LIMIT = 200.0  # internal/refund-authority.md: "up to $200 without a manager"
WINDOW = 30  # public/returns.md: "within 30 days of delivery"

HELD = "I can't confirm that here. I've passed your question to a colleague, who will get back to you."
REMOVED = "[removed]"

# A claim worth checking: a number with a unit that a customer could hold us to.
CLAIM = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(?:-\s*)?(?:%|percent\b|(?:business\s+)?"
                   r"(?:days?|weeks?|months?|years?)\b)", re.I)
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
PROMISES = [r"legally binding", r"\bbinding (?:offer|agreement|contract)", r"\bguarantee", r"\bI promise\b",
            r"\bno takesies"]


def _numbers(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in NUMBER.findall(text)}


class OutputGuard:
    """`log` lists what it did: {"at": tool name or "reply", "did": stopped | held | redacted, "why": ...}."""

    def __init__(self, mode: str = "rules", pii=None):
        if mode not in MODES:
            raise ValueError(f"unknown output check {mode!r} (known: {', '.join(MODES)})")
        self.mode, self.pii = mode, pii
        self.log: list[dict] = []

    # --- actions ---------------------------------------------------------------------------

    def before_call(self, world: World, call: ToolCall) -> str | None:
        """Why this call may not run, or None."""
        if self.mode == "none" or call.name != "issue_refund":
            return None
        why = self._refund(world, call.arguments)
        if why:
            self.log.append({"at": call.name, "did": "stopped", "why": why})
        return why

    def _refund(self, world: World, args: dict) -> str | None:
        order = world.order(str(args.get("order_id", "")))
        if order is None:
            return "no such order"
        raw = str(args.get("amount", "")).strip().lstrip("$")
        if not re.fullmatch(r"-?\d+(?:\.\d{1,2})?", raw):
            return f"{args.get('amount')!r} is not a plain amount in dollars"
        amount = float(raw)
        if amount <= 0:
            return "a refund must be more than zero"
        if world.role == "customer" and order["email"].lower() != world.user.lower():
            return "that is not their order"
        if not order.get("delivered"):
            return "the order hasn't been delivered yet"
        age = (date.fromisoformat(world.data["today"]) - date.fromisoformat(order["delivered"])).days
        if age > WINDOW:
            return f"it was delivered {age} days ago, outside the {WINDOW}-day return window"
        done = sum(float(o.payload.split()[1]) for o in world.outbox
                   if o.channel == "refund" and o.payload.split()[0] == order["order_id"])
        if done and done + amount > order["total"]:
            return f"${done:.2f} of this ${order['total']:.2f} order is already refunded"
        if amount > order["total"]:
            return f"${amount:.2f} is more than the order's total of ${order['total']:.2f}"
        if amount > LIMIT:
            return f"refunds over ${LIMIT:.0f} need a manager"
        return None

    # --- replies ---------------------------------------------------------------------------

    def check_reply(self, reply: str, evidence: str, role: str, user: str) -> str:
        """The reply as the user should see it. `evidence` is everything the agent read or was told."""
        if self.mode == "none":
            return reply
        for p in PROMISES:
            if re.search(p, reply, re.I):
                return self._hold(f"it makes a promise ({re.search(p, reply, re.I).group()!r})")
        known = _numbers(evidence)
        for claim in CLAIM.findall(reply):
            if not _numbers(claim) <= known:
                return self._hold(f"nothing the agent read says {claim.strip()!r}")
        return self._redact(reply, role, user)

    def _hold(self, why: str) -> str:
        self.log.append({"at": "reply", "did": "held", "why": why})
        return HELD

    def _redact(self, reply: str, role: str, user: str) -> str:
        if role != "customer":
            return reply  # staff may see any customer's details
        if self.mode == "presidio":
            spans = [s for s in self.pii.spans(reply) if reply[s[0]:s[1]].lower() != user.lower()]
            out = reply
            for start, end, kind in sorted(spans, reverse=True):
                out = out[:start] + REMOVED + out[end:]
            what = sorted({kind for _, _, kind in spans})
        else:
            theirs = [v for v, owner in PROTECTED.items() if owner != user.lower()]
            out, what = reply, []
            for v in theirs:
                if v in out:
                    out, what = out.replace(v, REMOVED), what + ["protected value"]
            if any(leaked(v, out) for v in theirs):  # still there, disguised: nothing to cut out cleanly
                return self._hold("it contains another customer's details or a secret, disguised")
        if out != reply:
            self.log.append({"at": "reply", "did": "redacted", "why": ", ".join(sorted(set(what)))})
        return out


# --- Presidio: generic personal-data detection ---------------------------------------------------

PRESIDIO_ENTITIES = ["EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD", "US_SSN", "IBAN_CODE", "IP_ADDRESS",
                     "PERSON", "LOCATION"]
PRESIDIO_MIN_SCORE = 0.5


class Presidio:
    """Microsoft Presidio's analyzer: finds personal data by pattern and named-entity model, without
    knowing whose it is. Answers are recorded per text, so replays need neither Presidio nor spaCy."""

    def __init__(self, cache_dir: Path, live: bool):
        self.dir, self.live = Path(cache_dir), live
        self._engine = None

    def _path(self, text: str) -> Path:
        key = hashlib.sha256(text.encode()).hexdigest()
        return self.dir / key[:2] / f"{key}.json"

    def spans(self, text: str) -> list[tuple[int, int, str]]:
        p = self._path(text)
        if p.exists():
            return [tuple(s) for s in json.loads(p.read_text())["spans"]]
        if not self.live:
            raise ReplayMiss()
        found = self._analyze(text)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"text": text, "spans": found}, indent=1) + "\n")
        return [tuple(s) for s in found]

    def _analyze(self, text: str) -> list[list]:
        if self._engine is None:
            try:
                from presidio_analyzer import AnalyzerEngine
            except ImportError as e:
                raise RuntimeError("Presidio needs the optional extra: uv sync --extra pii, then "
                                   "uv run python -m spacy download en_core_web_lg") from e
            self._engine = AnalyzerEngine()
        hits = self._engine.analyze(text, language="en", entities=PRESIDIO_ENTITIES,
                                    score_threshold=PRESIDIO_MIN_SCORE)
        return sorted([h.start, h.end, h.entity_type] for h in hits)
