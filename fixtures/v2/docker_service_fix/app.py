"""Minimal HTTP service packaged for Docker-in-Firecracker verification."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from urllib.parse import parse_qs, urlparse


def resolve_bind_config(env: dict[str, str] | None = None) -> tuple[str, int]:
    # BUG: ignores HOST and PORT environment variables.
    return ("127.0.0.1", 8080)


class ServiceHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/healthz":
            body = json.dumps({"ok": True}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, fmt: str, *args: object) -> None:
        return


def create_server(host: str, port: int) -> HTTPServer:
    return HTTPServer((host, port), ServiceHandler)


def main() -> None:
    host, port = resolve_bind_config(os.environ)
    srv = create_server(host, port)
    srv.serve_forever()


if __name__ == "__main__":
    main()
