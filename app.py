"""Run the SignalShelf demo without third-party packages."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from http_routes import dispatch, json_response
from recommender import SignalShelf


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        try:
            url = urlsplit(self.path)
        except ValueError:
            result = json_response({"error": "Invalid URL"}, 400)
        else:
            result = dispatch(self.server.shelf, url.path, url.query)
        self.send_response(result.status)
        for name, value in result.headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(result.body)))
        self.end_headers()
        self.wfile.write(result.body)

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
