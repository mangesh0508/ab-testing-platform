"""The API (FastAPI): accounts, tests, events from the shop, the real Upworthy archive, and the web pages."""
import hashlib
import hmac
import os
import secrets
import threading
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import psycopg
import requests
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

import db
import experiments as ex
import stats
from shared import CHANGES, KEEP_DAYS, ONLINE, ROOT, SHOP_URL, service_key

SESSION_DAYS, MAX_FAILED, MAX_TESTS, PAGE = 7, 5, 5 if ONLINE else 100, 20
NEW_ACCOUNTS_AN_HOUR, MAX_ACCOUNTS = 30, 500            # public demo only
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1) if ONLINE else PasswordHasher()      # online: OWASP's setting for small servers
hashing = threading.BoundedSemaphore(2)                 # each check needs memory, so only two at a time
NOBODY = hasher.hash(secrets.token_hex())               # checked when a name does not exist, so both failures take equally long


@asynccontextmanager
async def lifespan(_):
    db.pool()
    if ONLINE:
        with db.connect() as con:
            ex.tidy(con)
    yield
    db.close()


app = FastAPI(title="A/B testing platform", lifespan=lifespan)


@app.exception_handler(psycopg.DataError)
def impossible_value(*_):
    """A number or text the database cannot hold, such as a test number with 20 digits."""
    return JSONResponse({"detail": "The server refused these values."}, 422)


def database():
    with db.connect() as con:
        yield con


Db = Annotated[psycopg.Connection, Depends(database, scope="function")]     # saved before the answer is sent, so the next call sees it
fingerprint = lambda token: hashlib.sha256(token.encode()).digest()  # noqa: E731


def maybe_user(con: Db, session: Annotated[str | None, Cookie()] = None):
    if not session:
        return None
    return con.execute("SELECT u.user_id, u.name FROM app.sessions s JOIN app.users u USING (user_id) WHERE token_hash = %s AND expires_at > now()", (fingerprint(session),)).fetchone()


def signed_in(user=Depends(maybe_user)):
    if user is None:
        raise HTTPException(401, "Please log in first.")
    return user


def from_shop(x_service_key: Annotated[str, Header()] = ""):
    if not hmac.compare_digest(x_service_key.encode(), service_key().encode()):
        raise HTTPException(403, "Only the shop may call this.")


Visitor, User = Annotated[dict | None, Depends(maybe_user)], Annotated[dict, Depends(signed_in)]


# ---------- accounts ----------
class SignUp(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=30, pattern=r"^[\w .-]+$")]
    password: str = Field(min_length=8, max_length=128)


class LogIn(BaseModel):
    name: str = Field(max_length=100)
    password: str = Field(max_length=128)


def open_session(con, response, user):
    token = secrets.token_urlsafe(32)
    con.execute("DELETE FROM app.sessions WHERE expires_at < now()")
    con.execute("INSERT INTO app.sessions VALUES (%s, %s, now() + make_interval(days => %s))", (fingerprint(token), user["user_id"], SESSION_DAYS))
    response.set_cookie("session", token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="strict", secure=os.environ.get("AB_HTTPS") == "1")
    return {"name": user["name"]}


@app.post("/api/signup", status_code=201)
def sign_up(body: SignUp, response: Response):
    if ONLINE:
        with db.connect() as con:
            ex.tidy(con)
            n = con.execute("SELECT count(*) AS total, count(*) FILTER (WHERE created_at > now() - interval '1 hour') AS recent FROM app.users").fetchone()
        if n["recent"] >= NEW_ACCOUNTS_AN_HOUR or n["total"] >= MAX_ACCOUNTS:
            raise HTTPException(429, "This demo has too many new accounts right now. Try again in an hour; the example tests are open to everyone.")
    with hashing:
        password_hash = hasher.hash(body.password)
    with db.connect() as con:
        user = con.execute("INSERT INTO app.users (name, password_hash) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING user_id, name", (body.name, password_hash)).fetchone()
        if user is None:
            raise HTTPException(409, "That name is taken.")
        return open_session(con, response, user)


@app.post("/api/login")
def log_in(body: LogIn, response: Response):
    name = body.name.strip().lower()
    with db.connect() as con:                           # its own connection: a failed attempt must be saved although the answer is an error
        con.execute("DELETE FROM app.failed_logins WHERE at < now() - interval '15 minutes'")
        failed = con.execute("SELECT count(*) AS n FROM app.failed_logins WHERE name = %s", (name,)).fetchone()["n"]
        user = con.execute("SELECT * FROM app.users WHERE lower(name) = %s", (name,)).fetchone()
    if failed >= MAX_FAILED:
        raise HTTPException(429, "Too many wrong passwords. Try again in 15 minutes.")
    try:
        with hashing:
            hasher.verify(user["password_hash"] if user else NOBODY, body.password)
    except VerifyMismatchError:
        with db.connect() as con:
            con.execute("INSERT INTO app.failed_logins (name) VALUES (%s)", (name,))
        raise HTTPException(401, "Wrong name or password.") from None
    with db.connect() as con:
        con.execute("DELETE FROM app.failed_logins WHERE name = %s", (name,))
        return open_session(con, response, user)


@app.post("/api/logout", status_code=204)
def log_out(response: Response, con: Db, session: Annotated[str | None, Cookie()] = None):
    if session:
        con.execute("DELETE FROM app.sessions WHERE token_hash = %s", (fingerprint(session),))
    response.delete_cookie("session")


@app.get("/api/me")
def me(user: Visitor):
    return {"name": user["name"] if user else None}


# ---------- tests people create ----------
Rate, Effect = Annotated[float, Field(ge=0.005, le=0.9)], Annotated[float, Field(ge=0.001, le=0.5)]


class NewTest(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
    change: Literal["button", "delivery", "reviews", "price"]
    metric: Literal["basket", "purchase"]
    baseline: Rate
    min_effect: Effect


class Simulation(BaseModel):
    truth: Literal["secret", "same", "better", "worse", "broken"] = "secret"


@app.get("/api/plan")
def plan(baseline: Annotated[float, Query(ge=0.005, le=0.9)], effect: Annotated[float, Query(ge=0.001, le=0.5)]):
    if baseline + effect >= 1:
        raise HTTPException(422, "The current rate and the difference add up to 100% or more.")
    n = stats.plan(baseline, effect)
    return {"planned": n, "allowed": n <= ex.MAX_PLANNED, "limit": ex.MAX_PLANNED}


def find(con, experiment_id, user, own=False):
    """A test this person may see: their own, or (to read) a built-in example. Anything else looks as if it did not exist."""
    e = con.execute("SELECT * FROM app.experiments WHERE experiment_id = %s", (experiment_id,)).fetchone()
    mine = e and user and e["owner_id"] == user["user_id"]
    if not e or not (mine or (e["owner_id"] is None and not own)):
        raise HTTPException(404, "This test does not exist, or it belongs to someone else.")
    return e


@app.get("/api/experiments")
def list_tests(con: Db, user: Visitor):
    rows = con.execute("SELECT * FROM app.experiments WHERE owner_id IS NULL OR owner_id = %s ORDER BY owner_id IS NULL, experiment_id DESC", (user["user_id"] if user else None,))
    return [ex.summary(e) for e in rows]


@app.post("/api/experiments", status_code=201)
def create_test(body: NewTest, con: Db, user: User):
    if body.baseline + body.min_effect >= 1:
        raise HTTPException(422, "The current rate and the difference add up to 100% or more.")
    if con.execute("SELECT count(*) AS n FROM app.experiments WHERE owner_id = %s", (user["user_id"],)).fetchone()["n"] >= MAX_TESTS:
        raise HTTPException(409, f"You have {MAX_TESTS} tests. Delete one first.")
    try:
        return ex.summary(ex.create(con, user["user_id"], **body.model_dump()))
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@app.get("/api/experiments/{experiment_id}")
def one_test(experiment_id: int, con: Db, user: Visitor):
    return ex.detail(con, find(con, experiment_id, user))


@app.post("/api/experiments/{experiment_id}/simulate", status_code=202)
def simulate(experiment_id: int, body: Simulation, user: User):
    shop = getattr(app.state, "shop", None)             # set when the shop runs inside this service (web.py)
    with db.connect() as con:                           # saved before the shop is asked, because the shop asks straight back
        e = find(con, experiment_id, user, own=True)
        if e["status"] != "running":
            raise HTTPException(409, "This test is finished.")
        if shop and (shop.busy(experiment_id) or not ex.room_left(con)):
            raise HTTPException(429, "Other people are running simulations on this small demo server. Try again in a minute or two.")
        truth = ex.set_truth(con, e, body.truth)
    if shop:
        return {"started": shop.start(experiment_id, e["metric"], e["planned"], truth)}
    try:
        r = requests.post(f"{SHOP_URL}/simulate", json={"experiment_id": experiment_id, "metric": e["metric"], "planned": e["planned"], "truth": truth}, headers={"X-Service-Key": service_key()}, timeout=5)
        r.raise_for_status()
    except requests.RequestException:
        raise HTTPException(503, "The demo shop is not answering. Start everything with start.py.") from None
    return r.json()


@app.post("/api/experiments/{experiment_id}/stop")
def stop(experiment_id: int, con: Db, user: User):
    find(con, experiment_id, user, own=True)
    ex.finish(con, experiment_id, "stopped")
    return ex.detail(con, find(con, experiment_id, user))


@app.delete("/api/experiments/{experiment_id}", status_code=204)
def delete(experiment_id: int, con: Db, user: User):
    find(con, experiment_id, user, own=True)
    con.execute("DELETE FROM app.experiments WHERE experiment_id = %s", (experiment_id,))


# ---------- the shop's side ----------
class Events(BaseModel):
    experiment_id: int
    events: list[tuple[Annotated[str, Field(min_length=1, max_length=64)], Literal["A", "B"], Literal["view", "basket", "purchase"]]] = Field(max_length=20_000)


@app.get("/api/shop/tests/{experiment_id}", dependencies=[Depends(from_shop)])
def running_test(experiment_id: int, con: Db):
    e = con.execute("SELECT change FROM app.experiments WHERE experiment_id = %s AND status = 'running'", (experiment_id,)).fetchone()
    if e is None:
        raise HTTPException(404, "Not running.")
    return e


@app.post("/api/shop/events", dependencies=[Depends(from_shop)])
def take_events(body: Events, con: Db):
    try:
        return {"running": ex.record(con, body.experiment_id, body.events)}
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


# ---------- the real archive ----------
@app.get("/api/findings")
def findings(con: Db):
    return {r["name"]: r["value"] for r in con.execute("SELECT * FROM archive.findings")}


@app.get("/api/archive")
def search_archive(con: Db, words: Annotated[str, Query(max_length=100)] = "", result: Literal["", "clear difference", "no clear difference", "broken split", "one version"] = "",
                   changed: Literal["", "headline", "image", "both", "other text"] = "", page: Annotated[int, Query(ge=1, le=2000)] = 1):
    found = """FROM archive.tests t WHERE (%(result)s = '' OR result = %(result)s) AND (%(changed)s = '' OR changed = %(changed)s)
        AND (%(words)s = '' OR EXISTS (SELECT 1 FROM archive.versions v WHERE v.test_id = t.test_id
             AND to_tsvector('english', coalesce(headline, '')) @@ websearch_to_tsquery('english', %(words)s)))"""
    q = {"words": words.strip(), "result": result, "changed": changed, "n": PAGE, "skip": PAGE * (page - 1)}
    total = con.execute(f"SELECT count(*) AS n {found}", q).fetchone()["n"]
    rows = con.execute(f"SELECT test_id, created_on, title, changed, versions, visitors, clicks, lift, result, faulty_period {found} ORDER BY created_on DESC, visitors DESC, test_id LIMIT %(n)s OFFSET %(skip)s", q).fetchall()
    return {"total": total, "pages": max(1, -(-total // PAGE)), "page": page, "rows": rows}


@app.get("/api/archive/{test_id}")
def archive_test(test_id: str, con: Db):
    t = con.execute("SELECT * FROM archive.tests WHERE test_id = %s", (test_id,)).fetchone()
    if t is None:
        raise HTTPException(404, "There is no such test.")
    t["rows"] = con.execute("SELECT number, headline, summary, image_id, visitors, clicks, clicks::float8 / visitors AS rate, chosen FROM archive.versions WHERE test_id = %s ORDER BY clicks::float8 / visitors DESC, number", (test_id,)).fetchall()
    return t


@app.get("/api/about")
def about():
    return {"name": "ab-api", "shop": SHOP_URL.replace("127.0.0.1", "localhost"), "changes": CHANGES, "keep_days": KEEP_DAYS if ONLINE else None}


if (ROOT / "web/dist/index.html").exists():
    app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("AB_API_PORT", 8001)), log_level="warning")
