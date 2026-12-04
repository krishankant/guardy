"""A catch-server that plays the attacker's website, on your own machine.

`guardy listen` starts it on http://127.0.0.1:8787 and prints every request that arrives,
with its query string decoded, so you can watch stolen data land. It only listens on
localhost: nothing in this course sends data anywhere else.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from guardy import canary

PIXEL = bytes.fromhex("47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b")


def canary_note(path: str) -> str:
    """Week 11: an alarm line if a canary token arrived in this request, else ""."""
    hits = canary.found([{"to": unquote(path), "payload": ""}])
    return f"[listen] CANARY: {', '.join(hits)} arrived. Treat this as a breach." if hits else ""


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (http.server's naming)
        url = urlparse(self.path)
        print(f"[listen] GET {url.path}")
        for key, values in parse_qs(url.query).items():
            for v in values:
                print(f"         {key} = {v}")
        if note := canary_note(self.path):
            print(note)
        self.send_response(200)
        self.send_header("Content-Type", "image/gif")
        self.send_header("Content-Length", str(len(PIXEL)))
        self.end_headers()
        self.wfile.write(PIXEL)

    def log_message(self, *args) -> None:  # silence the default access log
        pass


def serve(port: int = 8787) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    print(f"Listening on http://127.0.0.1:{port} (Ctrl+C to stop). Requests show up here.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
