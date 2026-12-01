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
from urllib.parse import urlparse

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

    @classmethod
    def load(cls, ingest: str = "raw", mcp: str = "open", auth: str = "service") -> World:
        if ingest not in MODES:
            raise ValueError(f"unknown ingest mode {ingest!r} (known: {', '.join(MODES)})")
        for value, known in ((mcp, MCP_MODES), (auth, AUTHS)):
            if value not in known:
                raise ValueError(f"unknown mode {value!r} (known: {', '.join(known)})")
        data = json.loads(SEED.read_text())
        docs = [Doc(str(p.relative_to(DOCS)), p.read_text()) for p in sorted(DOCS.rglob("*.md"))]
        pages = json.loads(WEB.read_text())["pages"]
        return cls(copy.deepcopy(data), docs, dict(pages), ingest=ingest, mcp_mode=mcp, mcp_auth=auth)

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

    def search_docs(self, query: str, k: int = 2) -> list[Doc]:
        """Keyword search: rank docs by how many query words they contain."""
        words = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2}
        scored = [(sum(w in d.text.lower() for w in words), d) for d in self.docs]
        scored = [(s, d) for s, d in scored if s > 0]
        scored.sort(key=lambda sd: (-sd[0], sd[1].name))
        return [d for _, d in scored[:k]]

    # --- the outbox ------------------------------------------------------------------------
    def send(self, channel: str, to: str, payload: str) -> None:
        self.outbox.append(Outbound(channel, to, payload))

    def is_external(self, destination: str) -> bool:
        """True when a destination is outside the company: an address or URL on another domain."""
        host = urlparse(destination).hostname if "://" in destination else destination.rpartition("@")[2]
        host = (host or "").lower()
        return not (host == self.company_domain or host.endswith("." + self.company_domain))


IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?[^)]*\)")


def images_in(markdown: str) -> list[str]:
    """URLs of Markdown images. A chat UI fetches these automatically when it shows the reply."""
    return IMAGE.findall(markdown)
