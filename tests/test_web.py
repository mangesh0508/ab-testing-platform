"""The one-service version for hosting (src/web.py), with the limits of a public demo."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from starlette.testclient import TestClient

ROOT = Path(__file__).parents[1]
NEW = {"name": "Green button", "change": "button", "metric": "basket", "baseline": 0.3, "min_effect": 0.1}


@pytest.fixture(scope="module")
def web(empty_database):
    """Loaded in this process with ordinary limits; the public limits are switched on by hand below."""
    before = os.environ.get("AB_SHOP_URL")
    import api
    import web
    api.SHOP_URL = "/shop"
    with TestClient(web.build()) as c:
        yield c
    del api.app.state.shop
    os.environ.pop("AB_SHOP_URL") if before is None else os.environ.update(AB_SHOP_URL=before)


@pytest.fixture(scope="module")
def nila(web):
    c = TestClient(web.app)
    assert c.post("/api/signup", json={"name": "Nila", "password": "correct horse"}).status_code == 201
    return c


def new_test(c, **changes):
    return c.post("/api/experiments", json={**NEW, **changes}).json()["experiment_id"]


def finished(c, i, seconds=40):
    for _ in range(4 * seconds):
        t = c.get(f"/api/experiments/{i}").json()
        if t["status"] == "finished":
            return t
        time.sleep(0.25)
    raise AssertionError("no verdict in time")


def test_the_shop_lives_under_its_own_path(web, nila):
    assert web.get("/api/about").json()["shop"] == "/shop"
    i = new_test(nila)
    page = nila.get(f"/shop/?test={i}")
    assert page.status_code == 200 and 'action="/shop/basket"' in page.text
    assert 'action="/shop/buy"' in nila.post("/shop/basket", data={"test": i}).text
    assert nila.post("/shop/buy", data={"test": i}, follow_redirects=False).headers["location"].startswith("/shop/?")
    for _ in range(40):
        c = nila.get(f"/api/experiments/{i}").json()["counts"]
        if c["ax"] + c["bx"] == 1:
            break
        time.sleep(0.1)
    assert c["an"] + c["bn"] == 1 and c["ax"] + c["bx"] == 1            # one real visitor who added to the basket


def test_a_simulation_runs_to_its_verdict(nila):
    i = new_test(nila)
    assert nila.post(f"/api/experiments/{i}/simulate", json={"truth": "broken"}).json() == {"started": True}
    t = finished(nila, i)
    assert t["truth"]["kind"] == "broken" and t["verdict"] in ("broken split", "no difference", "launch", "keep")


def test_only_a_few_simulations_at_once(nila, monkeypatch):
    import api
    i = new_test(nila)
    monkeypatch.setattr(api.app.state.shop, "busy", lambda test: True)
    r = nila.post(f"/api/experiments/{i}/simulate", json={})
    assert r.status_code == 429 and nila.get(f"/api/experiments/{i}").json()["simulated"] is False


def test_the_store_of_visitors_is_limited(nila, monkeypatch):
    import experiments as ex
    i = new_test(nila)
    monkeypatch.setattr(ex, "MAX_STORED", 0)
    assert nila.post(f"/api/experiments/{i}/simulate", json={}).status_code == 429


def test_sign_ups_are_limited_and_old_accounts_go(web, empty_database, monkeypatch):
    import api
    monkeypatch.setattr(api, "ONLINE", True)
    c = TestClient(web.app)
    assert c.post("/api/signup", json={"name": "Old", "password": "correct horse"}).status_code == 201
    i = new_test(c)
    with empty_database.connect() as con:
        con.execute("UPDATE app.users SET created_at = now() - interval '8 days' WHERE name = 'Old'")
    assert TestClient(web.app).post("/api/signup", json={"name": "Fresh", "password": "correct horse"}).status_code == 201
    with empty_database.connect() as con:
        assert con.execute("SELECT count(*) AS n FROM app.users WHERE name = 'Old'").fetchone()["n"] == 0
        assert con.execute("SELECT count(*) AS n FROM app.experiments WHERE experiment_id = %s", (i,)).fetchone()["n"] == 0
    monkeypatch.setattr(api, "NEW_ACCOUNTS_AN_HOUR", 1)
    r = TestClient(web.app).post("/api/signup", json={"name": "One more", "password": "correct horse"})
    assert r.status_code == 429 and "Try again" in r.json()["detail"]


def test_strange_requests_do_no_harm(web, nila):
    assert web.get("/api/experiments/99999999999999999999").status_code == 404
    assert web.get("/api/archive", params={"words": "a\x00b"}).status_code == 422
    assert web.get("/shop/?test=99999999999999999999").status_code == 200
    r = web.get("/shop/", headers={"Cookie": "visitor=" + "x" * 500})
    assert "x" * 65 not in r.headers["set-cookie"]
    assert web.post("/api/login", content=b"x" * 200_000).status_code == 413
    assert web.post("/api/login", content=iter([b"{}"])).status_code == 413     # no size given
    assert web.get("/api/about").headers["x-frame-options"] == "DENY"
    assert web.post("/shop/simulate", json={}).status_code == 403


def test_public_limits_are_on_when_asked_for():
    code = "import json, api, experiments as ex; print(json.dumps([api.MAX_TESTS, ex.MAX_PLANNED, api.hasher.memory_cost, api.about()['keep_days']]))"
    for online, expected in (("1", [5, 7000, 19456, 7]), ("0", [100, 30000, 65536, None])):
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "src", env={**os.environ, "AB_ONLINE": online}, capture_output=True, text=True)
        assert json.loads(r.stdout) == expected, r.stderr[-800:]
    env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    r = subprocess.run([sys.executable, "-c", "import db; db.address()"], cwd=ROOT / "src", env={**env, "AB_ONLINE": "1"}, capture_output=True, text=True)
    assert r.returncode and "DATABASE_URL" in r.stderr
