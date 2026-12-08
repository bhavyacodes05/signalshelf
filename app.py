"""Run the SignalShelf demo: python app.py --port 8082."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from recommender import MAX_TAGS, TOPICS, SignalShelf

WEB = Path(__file__).parent / "web"
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}


class Handler(BaseHTTPRequestHandler):
    def response(self, status: int, body: bytes, mime: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def json(self, value: dict, status: int = 200) -> None:
        self.response(status, json.dumps(value, ensure_ascii=False).encode(), "application/json")

    def do_GET(self) -> None:
        try:
            url = urlsplit(self.path)
        except ValueError:
            self.json({"error": "Invalid URL"}, 400)
            return
        if url.path in ASSETS:
            name, mime = ASSETS[url.path]
            self.response(200, (WEB / name).read_bytes(), mime)
        elif url.path == "/api/meta":
            self.json({"topics": [{"id": key, "label": value[0], "code": value[1]}
                                  for key, value in TOPICS.items()],
                       "max_tags": MAX_TAGS, "metrics": self.server.shelf.metrics})
        elif url.path == "/api/recommendations":
            try:
                query = parse_qs(url.query, strict_parsing=True, max_num_fields=5, keep_blank_values=True)
                tags = tuple(dict.fromkeys(query.get("tag", [])))
                methods = query.get("method", ["personalized"])
                if (set(query) - {"tag", "method"} or len(methods) != 1 or len(tags) > MAX_TAGS
                        or any(tag not in TOPICS for tag in tags)
                        or methods[0] not in {"personalized", "popular"}):
                    raise ValueError
            except ValueError:
                self.json({"error": "Choose up to three known tags and one valid ranking method."}, 400)
                return
            method = methods[0] if tags else "popular"
            self.json({"tags": tags, "method": method,
                       "items": self.server.shelf.recommendations(tags, method)})
        else:
            self.json({"error": "Not found"}, 404)

    def log_message(self, format: str, *args: object) -> None:
        pass


def make_server(host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    shelf = SignalShelf()
    server = ThreadingHTTPServer((host, port), Handler)
    server.shelf = shelf
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8082)
    options = parser.parse_args()
    with make_server(port=options.port) as service:
        print(f"SignalShelf is running at http://127.0.0.1:{service.server_port}", flush=True)
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass
