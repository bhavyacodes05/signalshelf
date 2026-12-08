"""Run the SignalShelf demo: python app.py --port 8082."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from recommender import MAX_FEEDBACK, MAX_TAGS, TOPICS, SignalShelf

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
                       "max_tags": MAX_TAGS, "max_feedback": MAX_FEEDBACK,
                       "metrics": self.server.shelf.metrics})
        elif url.path == "/api/recommendations":
            try:
                query = parse_qs(url.query, strict_parsing=True, max_num_fields=16, keep_blank_values=True)
                tags = tuple(dict.fromkeys(query.get("tag", [])))
                liked = tuple(dict.fromkeys(query.get("like", [])))
                hidden = tuple(dict.fromkeys(query.get("hide", [])))
                methods = query.get("method", ["personalized"])
                diversity = query.get("diverse", ["0"])
                if (set(query) - {"tag", "method", "like", "hide", "diverse"}
                        or len(methods) != 1 or len(tags) > MAX_TAGS
                        or any(tag not in TOPICS for tag in tags)
                        or methods[0] not in {"personalized", "popular"}
                        or diversity not in (["0"], ["1"])
                        or len(liked) + len(hidden) > MAX_FEEDBACK or set(liked) & set(hidden)
                        or any(item not in self.server.shelf.by_id for item in liked + hidden)):
                    raise ValueError
            except ValueError:
                self.json({"error": "Invalid ranking request. Check interest tags, feedback IDs and options."}, 400)
                return
            requested_method = methods[0]
            personal = requested_method == "personalized"
            method = "personalized" if personal and (tags or liked) else "popular"
            self.json({"tags": tags, "method": method, "requested_method": requested_method,
                       "applied_feedback": {"liked": len(liked) if personal else 0,
                                            "hidden": len(hidden) if personal else 0,
                                            "diverse": diversity == ["1"] and personal},
                       "items": self.server.shelf.recommendations(
                           tags, requested_method, liked=liked, hidden=hidden, diverse=diversity == ["1"])})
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
