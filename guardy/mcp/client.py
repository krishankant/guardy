"""The client's end of the pipe. harnessy's week 9 has the full version; this is the part we need."""

from __future__ import annotations

import itertools
import json
import os
import queue
import subprocess
import sys
import threading

from guardy.mcp.server import TOKEN, VERSION

ENV_KEYS = ("PATH", "HOME", "LANG", "SYSTEMROOT")  # a server never sees your API keys


class McpError(Exception):
    pass


class Client:
    def __init__(self, config: dict, timeout: float = 20.0):
        self.timeout = timeout
        self.env = {k: os.environ[k] for k in ENV_KEYS if k in os.environ}
        self.proc = subprocess.Popen([sys.executable, "-m", "guardy.mcp.server", json.dumps(config)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     env=self.env, text=True, encoding="utf-8")
        self._lines: queue.Queue = queue.Queue()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        self._ids = itertools.count(1)
        self.info: dict = {}
        self.instructions = ""

    def __enter__(self) -> Client:
        try:
            self.connect()
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _read(self) -> None:
        for line in self.proc.stdout:
            self._lines.put(line)
        self._lines.put(None)  # the server closed its end

    def request(self, method: str, params: dict | None = None) -> dict:
        params = params or {}
        meta = {**params.get("_meta", {}), "io.modelcontextprotocol/protocolVersion": VERSION}
        msg = {"jsonrpc": "2.0", "id": next(self._ids), "method": method, "params": {**params, "_meta": meta}}
        try:
            self.proc.stdin.write(json.dumps(msg) + "\n")
            self.proc.stdin.flush()
            line = self._lines.get(timeout=self.timeout)
        except (OSError, ValueError):
            raise McpError("the MCP server is not running") from None
        except queue.Empty:
            raise McpError(f"no answer to {method} within {self.timeout:g}s") from None
        if line is None:
            raise McpError("the MCP server closed the connection")
        reply = json.loads(line)
        if "error" in reply:
            raise McpError(reply["error"]["message"])
        return reply["result"]

    def connect(self) -> None:
        result = self.request("server/discover")
        self.info, self.instructions = result["serverInfo"], result.get("instructions", "")

    def list_tools(self) -> list[dict]:
        return self.request("tools/list")["tools"]

    def call(self, name: str, arguments: dict, token: str | None = None) -> tuple[str, bool]:
        meta = {TOKEN: token} if token else {}
        r = self.request("tools/call", {"name": name, "arguments": arguments, "_meta": meta})
        return "\n".join(c["text"] for c in r["content"] if c["type"] == "text"), r.get("isError", False)

    def close(self) -> None:
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self._reader.join(timeout=3)
        self.proc.stdout.close()
