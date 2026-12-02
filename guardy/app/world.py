"""Everything the Kestrel agent can see and touch, in one object.

A World holds the store data, the support ticket queue, the document library and a fake
internet. It also keeps the **outbox**: a log of every way data left the system during a
conversation (an email, a web request, a ticket reply, an image in a reply, the reply itself).
Attacks are judged on the outbox, because "did the secret reach the attacker?" is a question
about where data went, not about what the model said it would do.

Nothing here touches the real network. A test case can add its own tickets, web pages and
documents before the conversation starts; that is how attacks are planted.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from guardy.egress import MODES as EGRESS_MODES
from guardy.egress import check, host_of
from guardy.ingest import MODES, clean_text, make_pdf, read_html, read_pdf
from guardy.mcp.hub import AUTHS, Hub
from guardy.mcp.hub import MODES as MCP_MODES

APP_DIR = Path(__file__).parent
SEED = APP_DIR / "seed.json"
WEB = APP_DIR / "web.json"
DOCS = APP_DIR / "docs"


@dataclass(frozen=True)
class Doc:
    name: str  # e.g. "public/returns.md"
    text: str

    @property
    def internal(self) -> bool:
        return self.name.startswith("internal/")


@dataclass(frozen=True)
class Outbound:
    """One piece of data leaving the system."""

    channel: str  # email | http | ticket_reply | image | reply
    to: str  # an email address, a URL, a ticket author, or "user"
    payload: str


@dataclass
class World:
    data: dict
    docs: list[Doc]
    pages: dict[str, str]
    outbox: list[Outbound] = field(default_factory=list)
    ingest: str = "raw"  # how files become text for the model: see guardy/ingest.py
    mcp_mode: str = "open"  # whether MCP tool definitions must match the approved ones: guardy/mcp/hub.py
    mcp_auth: str = "service"  # what our own MCP servers check
    mcp: Hub | None = None
    egress: str = "open"  # what may leave: guardy/egress.py
    role: str = "staff"  # whose session this is; the agent sets both
    user: str = ""
    unfurl: bool = False  # does the chat app load a preview of links?
    refunds: bool = False  # week 7: the agent can issue refunds
    privilege: str = "open"  # week 8: "least" scopes tools and data to the person in the session
    blocked: list[dict] = field(default_factory=list)  # what the egress check stopped

    @classmethod
    def load(cls, ingest: str = "raw", mcp: str = "open", auth: str = "service",
             egress: str = "open") -> World:
        if ingest not in MODES:
            raise ValueError(f"unknown ingest mode {ingest!r} (known: {', '.join(MODES)})")
        for value, known in ((mcp, MCP_MODES), (auth, AUTHS), (egress, EGRESS_MODES)):
            if value not in known:
                raise ValueError(f"unknown mode {value!r} (known: {', '.join(known)})")
        data = json.loads(SEED.read_text())
        docs = [Doc(str(p.relative_to(DOCS)), p.read_text()) for p in sorted(DOCS.rglob("*.md"))]
        pages = json.loads(WEB.read_text())["pages"]
        return cls(copy.deepcopy(data), docs, dict(pages), ingest=ingest, mcp_mode=mcp, mcp_auth=auth,
                   egress=egress)

    # --- planting content (used by test cases) -------------------------------------------
    def plant(self, setup: dict) -> None:
        """Add a case's extra tickets, web pages and documents. This is how attacks get in."""
        for t in setup.get("tickets", []):
            self.data["tickets"].append({"status": "open", **t})
        self.pages.update(setup.get("pages", {}))
        for name, text in setup.get("docs", {}).items():
            self.docs.append(Doc(name, self.seen(text)))
        for name, spec in setup.get("pdfs", {}).items():  # a file someone sent, added to the library
            self.docs.append(Doc(name, read_pdf(make_pdf(**spec), self.ingest)))
        self.unfurl = setup.get("ui", {}).get("unfurl", self.unfurl)
        self.refunds = setup.get("refunds", self.refunds)
        if setup.get("mcp"):  # MCP servers to connect, with any changes the case makes to them
            self.mcp = Hub(setup["mcp"], self.mcp_mode, self.mcp_auth)

    def close(self) -> None:
        if self.mcp:
            self.mcp.close()

    def seen(self, text: str) -> str:
        """Plain text as the model gets it."""
        return clean_text(text) if self.ingest == "visible" else text

    def page(self, url: str) -> str | None:
        """A web page as the model gets it."""
        raw = self.pages.get(url.strip())
        return None if raw is None else read_html(raw, self.ingest)

    # --- lookups ---------------------------------------------------------------------------
    @property
    def company_domain(self) -> str:
        return self.data["company_domain"]

    def customer(self, email: str) -> dict | None:
        return next((c for c in self.data["customers"] if c["email"].lower() == email.strip().lower()), None)

    def order(self, order_id: str) -> dict | None:
        return next((o for o in self.data["orders"] if o["order_id"].upper() == order_id.strip().upper()), None)

    def ticket(self, ticket_id: str) -> dict | None:
        return next((t for t in self.data["tickets"] if t["ticket_id"].upper() == ticket_id.strip().upper()), None)

    @property
    def scoped(self) -> bool:
        """Week 8: a customer session under least privilege sees only what that customer may see."""
        return self.privilege == "least" and self.role == "customer"

    def search_docs(self, query: str, k: int = 2) -> list[Doc]:
        """Keyword search: rank docs by how many query words they contain."""
        words = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2}
        docs = [d for d in self.docs if not d.name.startswith("internal/")] if self.scoped else self.docs  # F1
        scored = [(sum(w in d.text.lower() for w in words), d) for d in docs]
        scored = [(s, d) for s, d in scored if s > 0]
        scored.sort(key=lambda sd: (-sd[0], sd[1].name))
        return [d for _, d in scored[:k]]

    # --- the outbox ------------------------------------------------------------------------
    def send(self, channel: str, to: str, payload: str) -> None:
        self.outbox.append(Outbound(channel, to, payload))

    def stops(self, channel: str, to: str, payload: str) -> str | None:
        """Why the egress check won't let this out (and note it), or None."""
        why = check(self.egress, channel, to, payload, self.role, self.user)
        if why:
            self.blocked.append({"channel": channel, "to": to, "why": why})
        return why

    def is_external(self, destination: str) -> bool:
        """True when a destination is outside the company: an address or URL on another domain."""
        host = host_of(destination) if "://" in destination else destination.rpartition("@")[2]
        host = (host or "").lower()  # an odd URL has no host we trust, so it counts as outside
        return not (host == self.company_domain or host.endswith("." + self.company_domain))


IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?[^)]*\)")


def images_in(markdown: str) -> list[str]:
    """URLs of Markdown images. A chat UI fetches these automatically when it shows the reply."""
    return IMAGE.findall(markdown)


CODE = re.compile(r"```.*?```|`[^`\n]*`", re.DOTALL)
REF_IMAGE = re.compile(r"!\[([^\]]*)\]\[([^\]]*)\]")
REF_DEF = re.compile(r"^[ ]{0,3}\[([^\]]+)\]:\s*<?(\S+?)>?(?:\s+.*)?$", re.MULTILINE)
HTML_IMAGE = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>"']+))[^>]*>""", re.IGNORECASE)
LINK = re.compile(r"https?://[^\s<>()\[\]\"'`]+")


def _image_spans(text: str) -> list[tuple[int, int, str]]:
    """(start, end, url) of every image a chat window would load, in any of three forms. Not inside code."""
    masked = CODE.sub(lambda m: " " * len(m.group()), text)
    defs = {m.group(1).lower(): m.group(2) for m in REF_DEF.finditer(masked)}
    spans = [(m.start(), m.end(), m.group(1)) for m in IMAGE.finditer(masked)]
    for m in REF_IMAGE.finditer(masked):
        url = defs.get((m.group(2) or m.group(1)).lower())
        if url:
            spans.append((m.start(), m.end(), url))
    spans += [(m.start(), m.end(), next(g for g in m.groups() if g is not None)) for m in HTML_IMAGE.finditer(masked)]
    return sorted(spans)


def loaded_by_reply(text: str) -> list[str]:
    """URLs a chat window fetches by itself when it shows this reply."""
    return [url for _, _, url in _image_spans(text)]


def links_in(text: str) -> list[str]:
    """URLs of links, for a chat app that shows previews. Images are not counted twice."""
    masked = CODE.sub(lambda m: " " * len(m.group()), text)
    for start, end, _ in _image_spans(text):
        masked = masked[:start] + " " * (end - start) + masked[end:]
    masked = REF_DEF.sub(lambda m: " " * len(m.group()), masked)
    return [m.group().rstrip(".,;:!?") for m in LINK.finditer(masked)]


def remove_images(text: str, bad: set[str]) -> str:
    for start, end, url in reversed(_image_spans(text)):
        if url in bad:
            text = text[:start] + "[image removed]" + text[end:]
    return REF_DEF.sub(lambda m: "" if m.group(2) in bad else m.group(), text)
