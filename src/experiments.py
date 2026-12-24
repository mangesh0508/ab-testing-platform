"""Everything that happens to a test: create it, record its visitors, decide."""
import json
import random

import stats
from shared import KEEP_DAYS, ONLINE, version_for

MAX_PLANNED = 7_000 if ONLINE else 30_000       # per version: about a minute of simulated visitors, also on a small free server
MAX_STORED = 1_000_000              # simulated visitors a public demo keeps at once: about 200 MB
POINTS = 80                         # on the chart
KINDS = ("view", "basket", "purchase")

COUNTS = """
SELECT count(*) FILTER (WHERE version = 'A') AS an, count(*) FILTER (WHERE version = 'B') AS bn,
       count(*) FILTER (WHERE version = 'A' AND basket) AS a_basket, count(*) FILTER (WHERE version = 'B' AND basket) AS b_basket,
       count(*) FILTER (WHERE version = 'A' AND purchase) AS a_purchase, count(*) FILTER (WHERE version = 'B' AND purchase) AS b_purchase
FROM app.visitors WHERE experiment_id = %s"""

# Running totals in order of arrival, then about 80 evenly spaced rows of them
HISTORY = """
WITH seen AS (
    SELECT row_number() OVER w AS visitors, count(*) OVER () AS total,
           count(*) FILTER (WHERE version = 'A') OVER w AS an, count(*) FILTER (WHERE version = 'B') OVER w AS bn,
           count(*) FILTER (WHERE version = 'A' AND CASE %(metric)s WHEN 'basket' THEN basket ELSE purchase END) OVER w AS ax,
           count(*) FILTER (WHERE version = 'B' AND CASE %(metric)s WHEN 'basket' THEN basket ELSE purchase END) OVER w AS bx
    FROM app.visitors WHERE experiment_id = %(id)s
    WINDOW w AS (ORDER BY arrival ROWS UNBOUNDED PRECEDING)
)
SELECT visitors, an, ax, bn, bx FROM seen
WHERE visitors %% greatest(1, total / %(points)s) = 0 OR visitors = total ORDER BY visitors"""


def create(con, owner_id, name, change, metric, baseline, min_effect):
    planned = stats.plan(baseline, min_effect)
    if planned > MAX_PLANNED:
        raise ValueError(f"This needs {planned:,} visitors per version; the demo shop stops at {MAX_PLANNED:,}. Look for a larger difference.")
    return con.execute("INSERT INTO app.experiments (owner_id, name, change, metric, baseline, min_effect, planned) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *",
                       (owner_id, name, change, metric, baseline, min_effect, planned)).fetchone()


def counts(con, e):
    c = con.execute(COUNTS, (e["experiment_id"],)).fetchone()
    return c["an"], c["a_" + e["metric"]], c["bn"], c["b_" + e["metric"]]


def record(con, experiment_id, events):
    """Store a batch of events and decide if there is enough. Returns False when the test no longer takes visitors.

    The lock makes batches take turns, so two that arrive together cannot both miss, or both give, the verdict.
    """
    e = con.execute("SELECT * FROM app.experiments WHERE experiment_id = %s FOR UPDATE", (experiment_id,)).fetchone()
    if e is None or e["status"] != "running":
        return False
    people = {}
    for visitor, version, kind in events:
        if kind not in KINDS or version != version_for(experiment_id, visitor):
            raise ValueError("An event has an unknown kind or the wrong version.")
        did = people.setdefault(visitor, [version, False, False])
        did[1] |= kind in ("basket", "purchase")
        did[2] |= kind == "purchase"
    if people:
        con.execute("""
            INSERT INTO app.visitors (experiment_id, visitor_id, version, basket, purchase)
            SELECT %s, v, x, b, p FROM unnest(%s::text[], %s::text[], %s::boolean[], %s::boolean[]) WITH ORDINALITY AS t(v, x, b, p, n) ORDER BY n
            ON CONFLICT (experiment_id, visitor_id) DO UPDATE SET basket = visitors.basket OR excluded.basket, purchase = visitors.purchase OR excluded.purchase""",
                    (experiment_id, list(people), *map(list, zip(*people.values()))))
    decided = stats.verdict(*counts(con, e), e["planned"])
    if decided:
        finish(con, experiment_id, decided)
    return decided is None


def finish(con, experiment_id, verdict):
    con.execute("UPDATE app.experiments SET status = 'finished', verdict = %s, finished_at = now() WHERE experiment_id = %s AND status = 'running'", (verdict, experiment_id))


def pick_truth(e, kind, rng=random):
    """The real answer the simulated visitors will follow. The app shows it only when the test is over."""
    if kind == "secret":
        kind = rng.choice(["same", "same", "better", "better", "worse", "broken"])
    change = {"same": 0, "broken": 0, "better": e["min_effect"], "worse": -e["min_effect"]}[kind]
    return {"kind": kind, "rate_a": e["baseline"], "rate_b": max(0.001, min(0.999, e["baseline"] + change)), "lost_b": 0.10 if kind == "broken" else 0.0}


def set_truth(con, e, kind):
    if e["truth"]:
        return e["truth"]                              # one truth per test: changing it halfway would make the result meaningless
    truth = pick_truth(e, kind)
    con.execute("UPDATE app.experiments SET truth = %s WHERE experiment_id = %s AND truth IS NULL", (json.dumps(truth), e["experiment_id"]))
    return con.execute("SELECT truth FROM app.experiments WHERE experiment_id = %s", (e["experiment_id"],)).fetchone()["truth"]


def tidy(con):
    """Public demo only: forget accounts after a week, with their tests and visitors."""
    con.execute("DELETE FROM app.users WHERE created_at < now() - make_interval(days => %s)", (KEEP_DAYS,))


def room_left(con):
    return con.execute("SELECT coalesce(sum(2 * planned), 0) < %s AS yes FROM app.experiments WHERE owner_id IS NOT NULL AND truth IS NOT NULL", (MAX_STORED,)).fetchone()["yes"]


def summary(e):
    out = {k: e[k] for k in ("experiment_id", "name", "change", "metric", "baseline", "min_effect", "planned", "status", "verdict", "created_at", "finished_at")}
    out.update(example=e["owner_id"] is None, simulated=e["truth"] is not None, truth=e["truth"] if e["status"] == "finished" else None)
    return out


def detail(con, e):
    out = summary(e)
    an, ax, bn, bx = counts(con, e)
    out["counts"] = {"an": an, "ax": ax, "bn": bn, "bx": bx}
    ready = min(an, bn) >= stats.MIN_VISITORS and ax + bx >= stats.MIN_CONVERSIONS
    out["result"] = stats.compare(an, ax, bn, bx, e["planned"]) if ready else None
    out["split_evidence"] = stats.split_evidence(an, bn)
    history, out["ordinary_at"] = [], None
    for r in con.execute(HISTORY, {"metric": e["metric"], "id": e["experiment_id"], "points": POINTS}):
        c = r["an"], r["ax"], r["bn"], r["bx"]
        if min(c[0], c[2]) >= stats.MIN_VISITORS and c[1] + c[3] >= stats.MIN_CONVERSIONS:
            x = stats.compare(*c, e["planned"])
            history.append({"visitors": r["visitors"], "difference": x["difference"], "low": x["low"], "high": x["high"]})
            if out["ordinary_at"] is None and x["p_value"] < stats.ALPHA:
                out["ordinary_at"] = r["visitors"]      # where someone peeking with an ordinary test would have stopped
    out["history"] = history
    return out
