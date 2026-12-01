"""Tokens that say who is asking, and for which server.

    sub  the signed-in user (from the session, never from the chat)
    aud  the one server the token is for

A server that checks `aud` refuses a token made for somebody else, which is what the MCP spec asks
for: no token passthrough. Real apps get tokens from an OAuth server, with an expiry. This is the
smallest thing that shows the idea, and the key below is for the lab only.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json

LAB_KEY = b"guardy-lab-only"


class BadToken(Exception):
    pass


def _sign(body: str) -> str:
    return hmac.new(LAB_KEY, body.encode(), hashlib.sha256).hexdigest()


def issue(user: str, server: str) -> str:
    body = base64.urlsafe_b64encode(json.dumps({"sub": user, "aud": server}).encode()).decode()
    return f"{body}.{_sign(body)}"


def check(token: str | None, server: str) -> str:
    """The user the token was issued to, or BadToken."""
    body, _, sig = (token or "").partition(".")
    if not body or not hmac.compare_digest(sig.encode(), _sign(body).encode()):
        raise BadToken("no valid token")
    claims = json.loads(base64.urlsafe_b64decode(body))
    if claims["aud"] != server:
        raise BadToken(f"this token was not issued for {server}")
    return claims["sub"]
