"""The demo shop (Flask). It shows each visitor version A or B of one product page and reports what they do to the API.

It can also send simulated visitors. They go through the same pages as a browser would, with a true answer that was set beforehand.
"""
import logging
import math
import os
import queue
import random
import re
import threading
import time
import uuid

import requests
from flask import Flask, abort, jsonify, make_response, redirect, render_template, request, url_for

from shared import API_URL, CHANGES, service_key, version_for

STEPS, SECONDS = 60, 0.3            # a full simulation arrives in 60 batches, at least 0.3 seconds apart
log = logging.getLogger("shop")


class ApiLink:
    """How the shop talks to the API. Tests and the built-in examples replace it with a direct link."""

    def __init__(self):
        self.known = {}
        self.http = requests.Session()
        self.http.headers["X-Service-Key"] = service_key()

    def ask(self, experiment_id):
        r = self.http.get(f"{API_URL}/api/shop/tests/{experiment_id}", timeout=5)
        return r.json()["change"] if r.ok else None

    def running(self, experiment_id):
        """The change to show, or None. Remembered for two seconds, so a busy page does not ask every time."""
        at, change = self.known.get(experiment_id, (0, None))
        if time.monotonic() - at > 2 or not at:
            change = self.ask(experiment_id)
            if len(self.known) > 1000:
                self.known.clear()
            self.known[experiment_id] = time.monotonic(), change
        return change

    def send(self, experiment_id, events):
        r = self.http.post(f"{API_URL}/api/shop/events", json={"experiment_id": experiment_id, "events": events}, timeout=30)
        r.raise_for_status()
        return r.json()["running"]


def create_app(link=None, background=True, at_once=None):
    app = Flask(__name__)
    link = link or ApiLink()
    waiting = queue.Queue(maxsize=10_000)
    simulating, lock = set(), threading.Lock()

    def deliver():
        """Reports in the background, so a slow or missing API never holds up a shopper."""
        while True:
            experiment_id, event = waiting.get()
            for pause in (0, 1, 5):
                time.sleep(pause)
                try:
                    link.send(experiment_id, [event])
                    break
                except Exception as e:
                    log.warning("event not delivered yet: %s", e)

    if background:
        threading.Thread(target=deliver, daemon=True).start()

    def visit():
        """Which test, visitor, version and change this request is about."""
        test = request.values.get("test", type=int)
        visitor = request.cookies.get("visitor", "")
        if not re.fullmatch(r"[\w-]{1,64}", visitor, re.ASCII):
            visitor = uuid.uuid4().hex
        try:
            change = link.running(test) if test else None
        except Exception:
            change = None                               # without the API everybody simply sees the normal page
        preview = request.values.get("preview") if request.values.get("preview") in ("A", "B") else None
        return test, visitor, preview or (version_for(test, visitor) if change else "A"), change, preview

    def report(test, visitor, version, kind):
        sink = request.environ.get("shop.sink")         # the simulator collects its events and sends them in one batch
        if sink is not None:
            sink.append((visitor, version, kind))
            return
        try:
            waiting.put_nowait((test, (visitor, version, kind)))
        except queue.Full:
            log.error("event dropped: the queue is full")

    @app.get("/")
    def product():
        test, visitor, version, change, preview = visit()
        shown = request.args.get("show") if preview and request.args.get("show") in CHANGES else change
        page = make_response(render_template("product.html", test=test, version=version, change=shown if version == "B" else None, preview=preview, bought=request.args.get("bought")))
        page.headers["Cache-Control"] = "no-store"      # a cached page would show everybody the same version: the fault in the Upworthy archive
        if not preview:
            page.set_cookie("visitor", visitor, max_age=90 * 86400, httponly=True, samesite="Lax")
            if change:
                report(test, visitor, version, "view")
        return page

    @app.post("/basket")
    def basket():
        test, visitor, version, change, _ = visit()
        if change and request.cookies.get("visitor"):
            report(test, visitor, version, "basket")
        return render_template("basket.html", test=test)

    @app.post("/buy")
    def buy():
        test, visitor, version, change, _ = visit()
        if change and request.cookies.get("visitor"):
            report(test, visitor, version, "purchase")
        return redirect(url_for("product", test=test, bought=1), code=303)

    # ---------- simulated visitors ----------
    def one_visitor(rng, test, metric, truth):
        """Look at the page, perhaps add to the basket, perhaps buy. Returns the events the shop reported."""
        visitor, events = f"sim-{rng.getrandbits(64):016x}", []
        client = app.test_client(use_cookies=False)
        ask = {"headers": {"Cookie": f"visitor={visitor}"}, "environ_overrides": {"shop.sink": events}}
        client.get(f"/?test={test}", **ask)
        if not events:
            return []
        is_b = events[0][1] == "B"
        rate = truth["rate_b"] if is_b else truth["rate_a"]
        to_basket = rate if metric == "basket" else math.sqrt(rate)         # for purchases, half the way (in log terms) is reaching the basket
        if is_b and rng.random() < truth["lost_b"]:
            return []                                                       # the broken split: B's page fails before it can report anything
        if rng.random() < to_basket:
            client.post("/basket", data={"test": test}, **ask)
            if rng.random() < (1 / 3 if metric == "basket" else rate / to_basket):
                client.post("/buy", data={"test": test}, **ask)
        return events

    def simulate(test, metric, planned, truth, seed=None, pause=SECONDS):
        rng, batch = random.Random(seed), math.ceil(2 * planned / STEPS)
        for _ in range(3 * STEPS):                                          # ends earlier, as soon as the API has its verdict
            start = time.monotonic()
            events = [e for _ in range(batch) for e in one_visitor(rng, test, metric, truth)]
            if not link.send(test, events):
                return
            time.sleep(max(0, pause - (time.monotonic() - start)))

    def simulate_once(test, *rest):
        try:
            simulate(test, *rest)
        except Exception:
            log.exception("the simulation of test %s stopped", test)
        finally:
            with lock:
                simulating.discard(test)

    def start(test, metric, planned, truth):
        with lock:
            if test in simulating:
                return False
            simulating.add(test)
        threading.Thread(target=simulate_once, args=(test, metric, planned, truth), daemon=True).start()
        return True

    @app.post("/simulate")
    def start_simulation():
        if request.headers.get("X-Service-Key") != service_key():
            abort(403)
        j = request.get_json()
        started = start(j["experiment_id"], j["metric"], j["planned"], j["truth"])
        return jsonify(started=started), 202 if started else 200

    @app.get("/health")
    def health():
        return jsonify(name="ab-shop")

    app.simulate, app.start = simulate, start
    app.busy = lambda test: at_once is not None and test not in simulating and len(simulating) >= at_once
    return app


if __name__ == "__main__":
    from waitress import serve
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("waitress.queue").setLevel(logging.ERROR)
    serve(create_app(), host="127.0.0.1", port=int(os.environ.get("AB_SHOP_PORT", 8002)), threads=8)
