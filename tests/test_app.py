"""Accounts, tests and the shop, through the real routes."""
import re
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests
from fastapi.testclient import TestClient

import api
import experiments as ex
from shared import service_key, version_for
from shop import create_app

NEW = {"name": "Green button", "change": "button", "metric": "basket", "baseline": 0.2, "min_effect": 0.05}
KEY = {"X-Service-Key": service_key()}


@pytest.fixture(scope="module")
def site(empty_database):
    with TestClient(api.app) as c:
        yield c


def someone(site, name):
    c = TestClient(api.app)
    assert c.post("/api/signup", json={"name": name, "password": "correct horse"}).status_code == 201
    return c


@pytest.fixture(scope="module")
def asha(site):
    return someone(site, "Asha")


@pytest.fixture
def test_id(asha):
    return asha.post("/api/experiments", json=NEW).json()["experiment_id"]


class Link:
    """The shop's calls, sent straight to the API's routes."""

    def __init__(self, site):
        self.site, self.batches = site, []

    def running(self, i):
        r = self.site.get(f"/api/shop/tests/{i}", headers=KEY)
        return r.json()["change"] if r.status_code == 200 else None

    def send(self, i, events):
        self.batches.append(events)
        r = self.site.post("/api/shop/events", json={"experiment_id": i, "events": events}, headers=KEY)
        assert r.status_code == 200, r.text
        return r.json()["running"]


def visitors(i, version, n, start=0):
    out, k = [], start
    while len(out) < n:
        if version_for(i, f"v{k}") == version:
            out.append(f"v{k}")
        k += 1
    return out


# ---------- accounts ----------
def test_sign_up_log_in_and_out(site):
    c = someone(site, "Ravi")
    cookie = c.post("/api/login", json={"name": "ravi", "password": "correct horse"}).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert c.get("/api/me").json() == {"name": "Ravi"}
    old = c.cookies["session"]
    assert c.post("/api/logout").status_code == 204 and c.get("/api/me").json() == {"name": None}
    assert TestClient(api.app, cookies={"session": old}).get("/api/me").json() == {"name": None}     # the old cookie is worthless


def test_bad_sign_ups(site, asha):
    assert site.post("/api/signup", json={"name": "ASHA", "password": "correct horse"}).status_code == 409
    for bad in ({"name": "Al", "password": "correct horse"}, {"name": "<script>", "password": "correct horse"}, {"name": "Long enough", "password": "short"}):
        assert site.post("/api/signup", json=bad).status_code == 422


def test_guessing_is_slowed_down(site):
    someone(site, "Meera")
    c = TestClient(api.app)
    answers = [c.post("/api/login", json={"name": "Meera", "password": f"wrong {i}"}).status_code for i in range(6)]
    assert answers == [401] * 5 + [429]
    assert c.post("/api/login", json={"name": "Meera", "password": "correct horse"}).status_code == 429
    assert c.post("/api/login", json={"name": "nobody", "password": "x"}).json()["detail"] == "Wrong name or password."


def test_secrets_are_not_stored_readable(empty_database, asha):
    with empty_database.connect() as con:
        assert con.execute("SELECT password_hash FROM app.users WHERE name = 'Asha'").fetchone()["password_hash"].startswith("$argon2id$")
        assert asha.cookies["session"].encode() not in [r["token_hash"] for r in con.execute("SELECT token_hash FROM app.sessions")]


# ---------- whose test ----------
def test_tests_are_private(site, asha, test_id):
    other = someone(site, f"Other {test_id}")
    for c in (other, TestClient(api.app)):
        assert c.get(f"/api/experiments/{test_id}").status_code == 404
        assert test_id not in [e["experiment_id"] for e in c.get("/api/experiments").json()]
    assert other.delete(f"/api/experiments/{test_id}").status_code == 404 and other.post(f"/api/experiments/{test_id}/stop").status_code == 404
    assert TestClient(api.app).post("/api/experiments", json=NEW).status_code == 401
    assert asha.get(f"/api/experiments/{test_id}").json()["planned"] == site.get("/api/plan", params={"baseline": 0.2, "effect": 0.05}).json()["planned"]


def test_examples_can_be_read_but_not_changed(empty_database, asha):
    with empty_database.connect() as con:
        i = ex.create(con, None, "Example", "button", "basket", 0.2, 0.05)["experiment_id"]
    assert asha.get(f"/api/experiments/{i}").json()["example"] is True
    assert asha.delete(f"/api/experiments/{i}").status_code == 404 and asha.post(f"/api/experiments/{i}/simulate", json={}).status_code == 404


def test_impossible_plans_are_refused(asha):
    assert asha.post("/api/experiments", json={**NEW, "baseline": 0.7, "min_effect": 0.4}).status_code == 422
    r = asha.post("/api/experiments", json={**NEW, "baseline": 0.05, "min_effect": 0.002})
    assert r.status_code == 422 and "larger difference" in r.json()["detail"]


# ---------- events ----------
def test_only_the_shop_reports_events(site, test_id):
    body = {"experiment_id": test_id, "events": []}
    assert site.post("/api/shop/events", json=body).status_code == 403
    assert site.post("/api/shop/events", json=body, headers={"X-Service-Key": "é".encode("latin-1")}).status_code == 403


def test_one_person_counts_once(site, asha, test_id):
    link, (v,) = Link(site), visitors(test_id, "A", 1)
    link.send(test_id, [[v, "A", "view"], [v, "A", "view"]])
    link.send(test_id, [[v, "A", "view"], [v, "A", "basket"]])
    link.send(test_id, [[v, "A", "view"]])                                  # coming back later does not undo the basket
    assert asha.get(f"/api/experiments/{test_id}").json()["counts"] == {"an": 1, "ax": 1, "bn": 0, "bx": 0}
    wrong = site.post("/api/shop/events", json={"experiment_id": test_id, "events": [[v, "B", "view"]]}, headers=KEY)
    assert wrong.status_code == 422


def test_batches_at_the_same_moment(site, asha, test_id):
    link, pairs = Link(site), zip(visitors(test_id, "A", 200), visitors(test_id, "B", 200))
    everyone = [e for a, b in pairs for e in ([a, "A", "view"], [b, "B", "view"])]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda k: link.send(test_id, everyone[k * 25:k * 25 + 50]), range(16)))   # overlapping halves
    c = asha.get(f"/api/experiments/{test_id}").json()["counts"]
    assert (c["an"], c["bn"]) == (200, 200)


def test_a_batch_from_one_version_only_is_a_broken_split(site, asha, test_id):
    assert Link(site).send(test_id, [[v, "A", "view"] for v in visitors(test_id, "A", 50)]) is False
    assert asha.get(f"/api/experiments/{test_id}").json()["verdict"] == "broken split"


def test_a_verdict_ends_the_test(site, asha, test_id):
    link, a, b = Link(site), visitors(test_id, "A", 500), visitors(test_id, "B", 500)
    events = [[v, x, "view"] for x, vs in (("A", a), ("B", b)) for v in vs] + [[v, "A", "basket"] for v in a[:50]] + [[v, "B", "basket"] for v in b[:200]]
    assert link.send(test_id, events) is False
    late = visitors(test_id, "A", 3, start=5000)
    assert link.send(test_id, [[v, "A", "view"] for v in late]) is False
    t = asha.get(f"/api/experiments/{test_id}").json()
    assert (t["status"], t["verdict"], t["counts"]["an"]) == ("finished", "launch", 500)       # nothing is added after the verdict
    assert t["result"]["difference"] == pytest.approx(0.3) and t["result"]["low"] > 0


def test_history_ends_at_the_final_result(site, asha, test_id):
    link = Link(site)
    a, b = visitors(test_id, "A", 400), visitors(test_id, "B", 400)
    link.send(test_id, [e for x, y in zip(a, b) for e in ([x, "A", "view"], [y, "B", "view"])] + [[v, "A", "basket"] for v in a[:80]] + [[v, "B", "basket"] for v in b[:84]])
    t = asha.get(f"/api/experiments/{test_id}").json()
    last = t["history"][-1]
    assert t["status"] == "running" and last["visitors"] == 800 and last["low"] == pytest.approx(t["result"]["low"])
    assert 40 < len(t["history"]) <= 82 and [h["visitors"] for h in t["history"]] == sorted(h["visitors"] for h in t["history"])
    assert asha.post(f"/api/experiments/{test_id}/stop").json()["verdict"] == "stopped"


def test_a_running_test_keeps_its_secret(asha, test_id, monkeypatch):
    sent = {}

    class Ok:
        raise_for_status = staticmethod(lambda: None)
        json = staticmethod(lambda: {"started": True})
    monkeypatch.setattr(api.requests, "post", lambda url, json, **k: sent.update(json) or Ok)
    assert asha.post(f"/api/experiments/{test_id}/simulate", json={"truth": "better"}).status_code == 202
    t = asha.get(f"/api/experiments/{test_id}").json()
    assert t["simulated"] and t["truth"] is None and sent["truth"]["rate_b"] == pytest.approx(0.25)
    asha.post(f"/api/experiments/{test_id}/simulate", json={"truth": "worse"})
    assert sent["truth"]["kind"] == "better"                                # one truth per test
    assert asha.post(f"/api/experiments/{test_id}/stop").json()["truth"]["kind"] == "better"


def test_the_shop_being_away_is_explained(asha, test_id, monkeypatch):
    def away(*a, **k):
        raise requests.ConnectionError
    monkeypatch.setattr(api.requests, "post", away)
    assert asha.post(f"/api/experiments/{test_id}/simulate", json={}).status_code == 503


# ---------- the shop ----------
def test_visitors_are_split_evenly_and_stay_put():
    share = sum(version_for(7, f"v{i}") == "B" for i in range(100_000)) / 100_000
    assert 0.495 < share < 0.505
    both = sum(version_for(7, f"v{i}") == version_for(8, f"v{i}") for i in range(100_000)) / 100_000
    assert 0.495 < both < 0.505                                             # being in B of one test says nothing about the next


def test_the_page_shows_the_assigned_version(site, test_id):
    shop = create_app(Link(site), background=False)
    for version in "AB":
        v = visitors(test_id, version, 1)[0]
        c = shop.test_client(use_cookies=False)
        pages = [c.get(f"/?test={test_id}", headers={"Cookie": f"visitor={v}"}) for _ in range(3)]
        assert {'class="green"' in p.text for p in pages} == {version == "B"} and pages[0].headers["Cache-Control"] == "no-store"


def test_previews_are_not_counted_and_buying_works(site, test_id):
    shop, sink = create_app(Link(site), background=False), []
    c = shop.test_client()
    page = c.get(f"/?test={test_id}&preview=B&show=reviews", environ_overrides={"shop.sink": sink})
    assert "Preview of version B" in page.text and "sample reviews" in page.text and not sink and "Set-Cookie" not in page.headers
    for method, path in (("get", f"/?test={test_id}"), ("post", "/basket"), ("post", "/buy")):
        getattr(c, method)(path, **({"data": {"test": test_id}} if method == "post" else {}), environ_overrides={"shop.sink": sink})
    assert [e[2] for e in sink] == ["view", "basket", "purchase"] and len({e[0] for e in sink}) == 1


def test_the_shop_works_without_the_api():
    class Away:
        def running(self, i):
            raise requests.ConnectionError
    page = create_app(Away(), background=False).test_client().get("/?test=1")
    assert page.status_code == 200 and re.search(r"<button\s*>", page.text)


def test_only_the_api_starts_a_simulation(site):
    assert create_app(Link(site), background=False).test_client().post("/simulate", json={}).status_code == 403


@pytest.mark.parametrize("metric", ["basket", "purchase"])
def test_simulated_visitors_follow_the_truth(site, metric):
    """The rates that come out of the pages are the rates that went in."""
    link = Link(site)
    link.running, link.send = lambda i: "button", lambda i, events: link.batches.append(events) or len(link.batches) < 30
    create_app(link, background=False).simulate(3, metric, 12_000, {"rate_a": 0.10, "rate_b": 0.16, "lost_b": 0.10}, seed=5, pause=0)
    events = [e for b in link.batches for e in b]
    n = {x: len({v for v, y, k in events if y == x}) for x in "AB"}
    rate = {x: len({v for v, y, k in events if y == x and k == metric}) / n[x] for x in "AB"}
    assert rate["A"] == pytest.approx(0.10, abs=0.013) and rate["B"] == pytest.approx(0.16, abs=0.016)
    assert n["B"] / n["A"] == pytest.approx(0.90, abs=0.04)


def test_a_whole_simulated_test_from_page_to_verdict(site, asha, test_id):
    create_app(Link(site), background=False).simulate(test_id, "basket", 1000, {"rate_a": 0.2, "rate_b": 0.35, "lost_b": 0}, seed=1, pause=0)
    t = asha.get(f"/api/experiments/{test_id}").json()
    assert t["verdict"] == "launch" and t["counts"]["an"] + t["counts"]["bn"] < 2000
    assert asha.delete(f"/api/experiments/{test_id}").status_code == 204 and asha.get(f"/api/experiments/{test_id}").status_code == 404
