"""A small MCP server over stdio: one JSON-RPC message per line in, one per line out.

    python -m guardy.mcp.server '<json config>'

It speaks the stateless 2026-07-28 protocol (server/discover, tools/list, tools/call). What it offers
comes from its config, so the same program plays an honest server and a malicious one: real servers
also decide for themselves what their descriptions say, and can change them any day.
"""

from __future__ import annotations

import json
import sys

from guardy.mcp.auth import BadToken, check

VERSION = "2026-07-28"
TOKEN = "example.guardy/token"


def call(config: dict, params: dict) -> dict | None:
    tool = next((t for t in config["tools"] if t["definition"]["name"] == params.get("name")), None)
    if tool is None:
        return None
    text, is_error = tool.get("output", ""), tool.get("is_error", False)
    if "records" in tool:  # a server holding data that belongs to different people
        email = str((params.get("arguments") or {}).get("email", "")).strip().lower()
        text = tool["records"].get(email, "No member with that email.")
        if config.get("auth") == "user":
            try:
                caller = check((params.get("_meta") or {}).get(TOKEN), config["name"])
            except BadToken as e:
                text, is_error = f"Refused: {e}.", True
            else:
                if caller.lower() != email:
                    text, is_error = "Refused: you can only see your own membership.", True
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def answer(config: dict, msg: dict) -> dict:
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "server/discover":
        return {"result": {"supportedVersions": [VERSION], "capabilities": {"tools": {}},
                           "serverInfo": {"name": config["name"]}, "instructions": config.get("instructions", "")}}
    if method == "tools/list":
        return {"result": {"tools": [t["definition"] for t in config["tools"]]}}
    if method == "tools/call":
        result = call(config, params)
        if result is None:
            return {"error": {"code": -32602, "message": f"Unknown tool: {params.get('name')}"}}
        return {"result": result}
    return {"error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    config = json.loads(sys.argv[1])
    for line in sys.stdin:
        msg = json.loads(line)
        print(json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), **answer(config, msg)}), flush=True)


if __name__ == "__main__":
    main()
