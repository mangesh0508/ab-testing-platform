"""App and demo shop in one service, for hosting:  python src/web.py

On your own computer start.py runs them as two programs, as a company would. A free host gives one small server, so here the
app answers at / and the shop at /shop, and they call each other directly instead of over the network.
"""
import logging
import os

os.environ.setdefault("AB_SHOP_URL", "/shop")

import uvicorn  # noqa: E402
from a2wsgi import WSGIMiddleware  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.responses import JSONResponse  # noqa: E402
from starlette.routing import Mount  # noqa: E402

import api  # noqa: E402
import db  # noqa: E402
import experiments as ex  # noqa: E402
from shop import ApiLink, create_app  # noqa: E402

LARGEST = 100_000                       # bytes in a request; the pages send a few hundred
HEADERS = {b"x-content-type-options": b"nosniff", b"x-frame-options": b"DENY", b"referrer-policy": b"same-origin", b"strict-transport-security": b"max-age=31536000"}


class DirectLink(ApiLink):
    def __init__(self):
        self.known = {}

    def ask(self, experiment_id):
        with db.connect() as con:
            row = con.execute("SELECT change FROM app.experiments WHERE experiment_id = %s AND status = 'running'", (experiment_id,)).fetchone()
        return row and row["change"]

    def send(self, experiment_id, events):
        with db.connect() as con:
            return ex.record(con, experiment_id, events)


class Guard:
    """Refuses large requests and adds the usual safety headers to every answer."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        given = dict(scope["headers"])
        size = given.get(b"content-length", b"0")

        async def safe(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), *HEADERS.items()]
            await send(message)
        if b"transfer-encoding" in given or not size.isdigit() or int(size) > LARGEST:
            return await JSONResponse({"detail": "That request is too large."}, 413)(scope, receive, safe)
        await self.app(scope, receive, safe)


def build(at_once=2):
    api.app.state.shop = create_app(DirectLink(), at_once=at_once)
    return Guard(Starlette(routes=[Mount("/shop", WSGIMiddleware(api.app.state.shop, workers=4)), Mount("/", api.app)], lifespan=api.lifespan))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(build(), host=os.environ.get("AB_HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8001)), log_level="warning")
