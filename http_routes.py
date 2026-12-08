"""Route responses shared by the local HTTP server and the Vercel WSGI app."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from urllib.parse import parse_qs

from recommender import MAX_FEEDBACK, MAX_TAGS, TOPICS, SignalShelf

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}


@dataclass(frozen=True)
class Response:
    body: bytes
    mime: str
    status: int = 200

    @property
    def headers(self) -> tuple[tuple[str, str], ...]:
        return (
            ("Content-Type", f"{self.mime}; charset=utf-8"),
            ("X-Content-Type-Options", "nosniff"),
            ("Cache-Control", "no-store"),
        )


def json_response(body: dict, status: int = 200) -> Response:
    return Response(json.dumps(body, ensure_ascii=False).encode(), "application/json", status)


def dispatch(shelf: SignalShelf, path: str, query_string: str = "") -> Response:
    if path in ASSETS:
        name, mime = ASSETS[path]
        return Response((WEB / name).read_bytes(), mime)
    if path == "/api/health":
        return json_response({"status": "ok", "catalog_items": len(shelf.items)})
    if path == "/api/meta":
        return json_response({
            "topics": [{"id": key, "label": value[0], "code": value[1]} for key, value in TOPICS.items()],
            "max_tags": MAX_TAGS, "max_feedback": MAX_FEEDBACK, "metrics": shelf.metrics,
        })
    if path != "/api/recommendations":
        return json_response({"error": "Not found"}, 404)

    try:
        query = parse_qs(query_string, strict_parsing=True, max_num_fields=16, keep_blank_values=True)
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
                or any(item not in shelf.by_id for item in liked + hidden)):
            raise ValueError
    except ValueError:
        return json_response({"error": "Invalid ranking request. Check interest tags, feedback IDs and options."}, 400)
    requested_method = methods[0]
    personal = requested_method == "personalized"
    method = "personalized" if personal and (tags or liked) else "popular"
    return json_response({
        "tags": tags, "method": method, "requested_method": requested_method,
        "applied_feedback": {"liked": len(liked) if personal else 0,
                             "hidden": len(hidden) if personal else 0,
                             "diverse": diversity == ["1"] and personal},
        "items": shelf.recommendations(tags, requested_method, liked=liked, hidden=hidden, diverse=diversity == ["1"]),
    })
