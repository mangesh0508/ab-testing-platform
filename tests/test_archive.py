"""The archive in the database against the published figures, and the findings against plain SQL or a second method."""
import numpy as np
import pandas as pd
import pytest
from scipy.stats import chi2_contingency, chisquare

import archive
from db import connect


@pytest.fixture(scope="module")
def sql():
    with connect() as con:
        yield lambda q, *a: con.execute(q, a or None).fetchall()


@pytest.fixture(scope="module")
def found(sql):
    return {r["name"]: r["value"] for r in sql("SELECT * FROM archive.findings")}


def test_the_paper_and_the_database_agree(sql):
    r = sql("SELECT count(DISTINCT test_id) AS t, count(*) AS v, sum(visitors) AS n FROM archive.versions")[0]
    assert (r["t"], r["v"], r["n"]) == (32_487, 150_817, 538_272_878)
    assert sql("SELECT count(*) AS n FROM archive.tests t JOIN (SELECT test_id, count(*) k, sum(visitors) n, sum(clicks) c FROM archive.versions GROUP BY 1) v USING (test_id) WHERE (t.versions, t.visitors, t.clicks) IS DISTINCT FROM (v.k, v.n, v.c)")[0]["n"] == 0


def test_the_faulty_period_stands_out(sql, found):
    r = sql("""SELECT avg((split_p < 0.001)::int) FILTER (WHERE created_on >= '2013-06-25' AND created_on < '2014-01-11') AS inside,
                      avg((split_p < 0.001)::int) FILTER (WHERE NOT (created_on >= '2013-06-25' AND created_on < '2014-01-11')) AS outside FROM archive.tests WHERE versions > 1""")[0]
    assert float(r["inside"]) == pytest.approx(found["split"]["inside"]) and float(r["outside"]) == pytest.approx(found["split"]["outside"])
    assert found["split"]["inside"] > 0.6 and found["split"]["outside"] < 0.01


def test_stored_p_values_equal_scipy(sql):
    for t in sql("SELECT test_id, p_value, split_p FROM archive.tests WHERE versions > 1 AND clicks > 50 ORDER BY md5(test_id) LIMIT 40"):
        v = sql("SELECT visitors, clicks FROM archive.versions WHERE test_id = %s", t["test_id"])
        n, c = np.array([x["visitors"] for x in v]), np.array([x["clicks"] for x in v])
        assert t["p_value"] == pytest.approx(chi2_contingency([c, n - c], correction=False).pvalue, rel=1e-6, abs=1e-12)
        assert t["split_p"] == pytest.approx(chisquare(n).pvalue, rel=1e-6, abs=1e-12)


def test_counts_of_clear_results_match_sql(sql, found):
    r = sql("""SELECT count(*) AS n, count(*) FILTER (WHERE p_value < 0.05) AS looks, count(*) FILTER (WHERE result = 'clear difference') AS clear
               FROM archive.tests WHERE versions > 1 AND NOT faulty_period AND split_p >= 0.001""")[0]
    assert (r["n"], r["looks"], r["clear"]) == tuple(found["often"][k] for k in ("tests", "looks_significant", "clear"))


def test_identical_versions_differ_only_by_luck(found):
    t = found["twins"]["identical"]
    assert t["groups"] > 150 and 0.01 < t["differ"] / t["groups"] < 0.10


def test_the_headline_method_finds_a_known_effect_and_no_false_one():
    rng = np.random.default_rng(3)
    d = pd.DataFrame({"test": np.repeat(np.arange(3000), 4), "eyecatcher_id": "x", "impressions": 3000})
    base = np.repeat(rng.uniform(0.005, 0.03, 3000), 4)
    has, other = pd.Series(rng.random(len(d)) < 0.4), pd.Series(rng.random(len(d)) < 0.4)
    d["clicks"] = rng.binomial(3000, base * np.where(has, 1.10, 1))
    real, none = archive.effect_of(d, has), archive.effect_of(d, other)
    assert real["ratio"] == pytest.approx(1.10, abs=0.02) and real["low"] < 1.10 < real["high"]
    assert none["low"] < 1 < none["high"]


def test_the_winner_shrinks_to_nothing_when_versions_are_equal():
    rng = np.random.default_rng(4)
    d = pd.DataFrame({"test": np.repeat(np.arange(4000), 4), "impressions": 3000})
    d["clicks"] = rng.binomial(3000, 0.013, len(d))
    t = pd.DataFrame({"valid": True, "clicks": 160, "q_value": 1.0}, index=np.arange(4000))
    c = archive.winners_curse(d, t, repeats=5)
    assert c["looks"] > 0.15 and abs(c["holds"]) < 0.01


def test_ideas_and_checks_use_different_tests(sql, found):
    assert sql("SELECT count(*) AS n FROM (SELECT test_id FROM archive.tests GROUP BY 1 HAVING count(DISTINCT part) > 1) x")[0]["n"] == 0
    for h in found["headlines"]:
        c = h["checked"]
        assert h["holds"] == (h["found"]["p"] < 0.05 and c["p_holm"] < 0.05 and (h["found"]["ratio"] > 1) == (c["ratio"] > 1))
