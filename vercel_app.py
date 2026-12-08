"""Flask WSGI entry point used by the Vercel Python runtime."""
from flask import Flask, Response, request

from http_routes import dispatch
from recommender import SignalShelf

app = Flask(__name__, static_folder=None)
shelf = SignalShelf()


@app.get("/")
@app.get("/<path:route>")
def handle(route: str = "") -> Response:
    path = "/" + route
    result = dispatch(shelf, path, request.query_string.decode("latin-1"))
    return Response(result.body, status=result.status, headers=list(result.headers))
