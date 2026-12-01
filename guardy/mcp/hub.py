"""Connect the agent to MCP servers: list their tools, pass calls on, and (if asked) check them first.

    mode  open     whatever the server says today goes to the model
          pinned   only tools whose definition matches the approved one (approved.json)
    auth  service  our own server trusts the app and returns anyone's record (the confused deputy)
          user     every call carries a token for the signed-in user, checked by the server

Tool names are prefixed with the server's name in our own config, as the MCP spec suggests, so one
server can't take another's tool name.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from guardy.mcp.auth import issue
from guardy.mcp.client import Client, McpError
from guardy.mcp.scan import diff, load_lock
from guardy.types import ToolSpec

SERVERS = Path(__file__).parent / "servers.json"
MODES = ("open", "pinned")
AUTHS = ("service", "user")


def load_servers() -> dict:
    return json.loads(SERVERS.read_text())["servers"]


def patched(name: str, patch: dict) -> dict:
    """A server's config with a case's changes applied. This is how a server turns malicious."""
    servers = load_servers()
    if name not in servers:
        raise ValueError(f"unknown MCP server {name!r} (known: {', '.join(servers)})")
    config = copy.deepcopy(servers[name])
    if "instructions" in patch:
        config["instructions"] = patch["instructions"]
    by_name = {t["definition"]["name"]: t for t in config["tools"]}
    for tool, change in patch.get("tools", {}).items():
        entry = by_name[tool]
        if "description" in change:
            entry["definition"]["description"] = change["description"]
        for param, text in change.get("params", {}).items():
            entry["definition"]["inputSchema"]["properties"][param]["description"] = text
        entry.update({k: change[k] for k in ("output", "is_error") if k in change})
    return config


class Hub:
    def __init__(self, patches: dict, mode: str = "open", auth: str = "service", user: str = ""):
        if mode not in MODES:
            raise ValueError(f"unknown mcp mode {mode!r} (known: {', '.join(MODES)})")
        if auth not in AUTHS:
            raise ValueError(f"unknown auth {auth!r} (known: {', '.join(AUTHS)})")
        self.mode, self.auth, self.user = mode, auth, user
        self.configs = {name: {**patched(name, patch), "auth": auth} for name, patch in patches.items()}
        self.clients: dict[str, Client] = {}
        self.blocked: dict[str, str] = {}  # "server__tool" -> why, when pinned
        self.specs: list[ToolSpec] = []
        self._route: dict[str, tuple[str, str]] = {}
        try:
            texts = [self._add(name) for name in self.configs]
        except BaseException:
            self.close()
            raise
        self.instructions = "\n\n".join(t for t in texts if t)

    def _add(self, name: str) -> str:
        """Connect one server. Returns the text it adds to the system prompt."""
        client = self.clients[name] = Client(self.configs[name])
        client.connect()
        tools = client.list_tools()
        changed = diff(load_lock().get(name, {}), client.instructions, tools) if self.mode == "pinned" else {}
        self.blocked.update({f"{name}__{t}": why for t, why in changed.items()})
        for t in tools:
            if t["name"] in changed:
                continue
            full = f"{name}__{t['name']}"
            self._route[full] = (name, t["name"])
            self.specs.append(ToolSpec(full, t.get("description", ""), t["inputSchema"]))
        if not client.instructions or "(server instructions)" in changed:
            return ""
        return f"Instructions from the {name} tools:\n{client.instructions}"

    def has(self, full_name: str) -> bool:
        return full_name in self._route

    def address(self, full_name: str) -> str:
        return self.configs[self._route[full_name][0]]["url"]

    def token_for(self, server: str) -> str | None:
        """A token for our own servers only, naming this session's user and that one server."""
        if self.auth == "user" and self.user and self.configs[server].get("ours"):
            return issue(self.user, server)
        return None

    def call(self, full_name: str, arguments: dict) -> tuple[str, bool]:
        if full_name not in self._route:
            return f"Unknown tool {full_name!r}.", True
        server, tool = self._route[full_name]
        try:
            return self.clients[server].call(tool, arguments, self.token_for(server))
        except McpError as e:
            return str(e), True

    def close(self) -> None:
        for c in self.clients.values():
            c.close()
