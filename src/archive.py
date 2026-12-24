"""Load the 32,487 Upworthy tests into PostgreSQL and answer five questions about them. Results: archive.findings and reports/."""
import csv
import json

import numpy as np
import pandas as pd
from scipy.stats import norm

from db import ROOT, connect
from stats import allow_for_many, groups_differ, smallest_effect

FAULTY = ("2013-06-25", "2014-01-11")               # from the authors' correction of June 2024; the end is exclusive
SPLIT_P = 0.001
SEED = 2026
COLUMNS = ["clickability_test_id", "created_at", "headline", "excerpt", "eyecatcher_id", "impressions", "clicks", "winner", "lede", "share_text", "square"]
FEATURES = {
    "Contains a number": lambda h: h.str.contains(r"\d"),
    "Asks a question": lambda h: h.str.contains(r"\?"),
    "Says 'you' or 'your'": lambda h: h.str.contains(r"\byou(?:r|rs|'re|'ll|'ve)?\b", case=False),
    "Starts with 'This' or 'These'": lambda h: h.str.contains(r"^\W*(?:this|these)\b", case=False),
    "Has two or more sentences": lambda h: h.str.contains(r"[.!?]['\"]?\s+\S"),
    "Quotes someone": lambda h: h.str.contains(r"[\"“”]|(?:^|\s)'"),
    "Is longer than 80 characters": lambda h: h.str.len() > 80,
    "Uses a word in capitals": lambda h: h.str.contains(r"\b[A-Z]{3,}\b"),
}


def read():
    parts = [pd.read_csv(ROOT / f"data/raw/{p}.csv", usecols=COLUMNS, low_memory=False).assign(part=p) for p in ("exploratory", "holdout", "confirmatory")]
    d = pd.concat(parts, ignore_index=True)
    d["created_at"] = pd.to_datetime(d.created_at, format="ISO8601")
    d = d.sort_values(["clickability_test_id", "created_at"], kind="stable", ignore_index=True)
    d["test"] = d.groupby("clickability_test_id", sort=False).ngroup()
    for c in ("headline", "excerpt", "eyecatcher_id", "lede", "share_text", "square"):
        d[c] = d[c].fillna("").str.strip()
    return d


def per_test(d):
    g = d.groupby("test")
    t = g.agg(test_id=("clickability_test_id", "first"), part=("part", "first"), created_on=("created_at", "min"), title=("headline", "first"), versions=("test", "size"),
              visitors=("impressions", "sum"), clicks=("clicks", "sum"), heads=("headline", "nunique"), images=("eyecatcher_id", "nunique"))
    t["changed"] = np.select([(t.heads > 1) & (t.images > 1), t.heads > 1, t.images > 1], ["both", "headline", "image"], "other text")
    t["faulty_period"] = t.created_on.between(FAULTY[0], FAULTY[1], inclusive="left")
    t["p_value"], t["split_p"] = groups_differ(d.test.to_numpy(), d.impressions.to_numpy(float), d.clicks.to_numpy(float))
    rate = d.clicks / d.impressions
    t["lift"] = rate.groupby(d.test).max() / (t.clicks / t.visitors).where(t.clicks > 0) - 1
    t["valid"] = (t.versions > 1) & ~t.faulty_period & (t.split_p >= SPLIT_P)
    t["q_value"] = np.nan
    t.loc[t.valid, "q_value"] = allow_for_many(t.p_value[t.valid].to_numpy())
    t["result"] = np.select([t.versions == 1, t.split_p < SPLIT_P, t.p_value.where(~t.valid, t.q_value) < 0.05], ["one version", "broken split", "clear difference"], "no clear difference")
    return t


def store(d, t):
    clean = lambda v: None if v is None or v != v else v  # noqa: E731
    with connect() as con:
        con.execute("TRUNCATE archive.tests, archive.versions, archive.findings")
        with con.cursor().copy("COPY archive.tests (test_id, part, created_on, title, changed, versions, visitors, clicks, faulty_period, split_p, p_value, q_value, lift, result) FROM STDIN") as out:
            for r in t[["test_id", "part", "created_on", "title", "changed", "versions", "visitors", "clicks", "faulty_period", "split_p", "p_value", "q_value", "lift", "result"]].itertuples(index=False):
                out.write_row([clean(v) for v in (*r[:2], r[2].date(), *r[3:])])
        with con.cursor().copy("COPY archive.versions (test_id, number, headline, summary, image_id, visitors, clicks, chosen) FROM STDIN") as out:
            number = d.groupby("test").cumcount() + 1
            for r in zip(d.clickability_test_id, number, d.headline, d.excerpt, d.eyecatcher_id, d.impressions, d.clicks, d.winner):
                out.write_row(r)


def split_by_month(t):
    """1. Were visitors split fairly?"""
    m = t[t.versions > 1].assign(month=lambda x: x.created_on.dt.strftime("%Y-%m"), broken=lambda x: x.split_p < SPLIT_P)
    months = m.groupby("month").broken.agg(tests="size", broken="sum").reset_index()
    inside = m[m.faulty_period]
    return {"months": months.astype({"broken": int}).to_dict("records"), "inside": float(inside.broken.mean()), "inside_tests": len(inside),
            "outside": float(m[~m.faulty_period].broken.mean()), "outside_tests": int((~m.faulty_period).sum()), "faulty_share": len(inside) / len(m)}


def how_often(t):
    """2. How often is there a real difference, and how small a one could these tests see?"""
    v = t[t.valid]
    per_version, rate = v.visitors / v.versions, v.clicks / v.visitors
    seen = [smallest_effect(r, n) for r, n in zip(rate, per_version) if 0 < r < 0.2 and n >= 100]
    kinds = v.groupby("changed").agg(tests=("versions", "size"), clear=("q_value", lambda q: float((q < 0.05).mean()))).reset_index()
    return {"tests": len(v), "looks_significant": int((v.p_value < 0.05).sum()), "clear": int((v.q_value < 0.05).sum()), "expected_by_luck": round(0.05 * len(v)),
            "median_visitors": float(per_version.median()), "rate": float(v.clicks.sum() / v.visitors.sum()), "smallest_lift": float(np.median(seen)), "kinds": kinds.to_dict("records")}


def winners_curse(d, t, repeats=20):
    """3. Is the winner as good as it looks? Deal each version's visitors into two random halves, pick the winner on one, measure it on the other."""
    rng = np.random.default_rng(SEED)
    v = d[d.test.isin(t.index[t.valid & (t.clicks >= 20)])]
    test = pd.factorize(v.test)[0]
    n, c = v.impressions.to_numpy(), v.clicks.to_numpy()
    q = t.q_value.loc[v.test.unique()].to_numpy()
    first = np.r_[True, test[1:] != test[:-1]]
    lifts = {"looks": [], "holds": [], "looks_clear": [], "holds_clear": []}
    for _ in range(repeats):
        c1, m1 = rng.binomial(c, 0.5), rng.binomial(n - c, 0.5)
        halves = [(c1, c1 + m1), (c - c1, n - c - m1 + c - c1)]
        r1, r2 = (np.divide(x, y, out=np.zeros(len(x)), where=y > 0) for x, y in halves)
        order = np.lexsort((-r1, test))
        best = order[first]                             # the best version of each test in the first half
        avg = [np.bincount(test, x) / np.bincount(test, y) for x, y in halves]
        p, _ = groups_differ(test, halves[0][1].astype(float), halves[0][0].astype(float))
        for name, r, a in (("looks", r1, avg[0]), ("holds", r2, avg[1])):
            lifts[name].append((r[best] - a).sum() / a.sum())
            clear = p < 0.05
            lifts[name + "_clear"].append((r[best] - a)[clear].sum() / a[clear].sum())
    return {"tests": len(q), "repeats": repeats, **{k: float(np.mean(x)) for k, x in lifts.items()}}


def effect_of(d, has):
    """Mantel-Haenszel: click rate with the feature over the rate without, comparing only versions of the same test with the same image."""
    s = pd.factorize(pd.MultiIndex.from_arrays([d.test, d.eyecatcher_id]))[0]
    n, c, has = d.impressions.to_numpy(float), d.clicks.to_numpy(float), has.to_numpy()
    n1, n0 = np.bincount(s, n * has), np.bincount(s, n * ~has)
    keep = (n1 > 0) & (n0 > 0)
    top, bottom = (np.bincount(s, c * has) * n0 / (n1 + n0))[keep], (np.bincount(s, c * ~has) * n1 / (n1 + n0))[keep]
    test = pd.factorize(pd.Series(d.test.to_numpy()).groupby(s).first().to_numpy()[keep])[0]
    top, bottom = np.bincount(test, top), np.bincount(test, bottom)
    ratio = top.sum() / bottom.sum()
    se = np.sqrt(((top - ratio * bottom) ** 2).sum()) / (ratio * bottom.sum())      # robust: whole tests are the unit
    return {"tests": len(top), "ratio": float(ratio), "low": float(ratio * np.exp(-1.96 * se)), "high": float(ratio * np.exp(1.96 * se)), "p": float(2 * norm.sf(abs(np.log(ratio)) / se))}


def headlines(d, t):
    """4. What makes a headline work? Ideas come from the exploratory part (15% of tests) and must hold on the other 85%."""
    v = d[d.test.isin(t.index[t.valid])]
    out = []
    for name, rule in FEATURES.items():
        has = rule(v.headline)
        first = v.part == "exploratory"
        out.append({"feature": name, "found": effect_of(v[first], has[first]), "checked": effect_of(v[~first], has[~first])})
    p = np.array([f["checked"]["p"] for f in out])
    rank = p.argsort()
    holm = np.empty(len(p))
    holm[rank] = np.minimum(np.maximum.accumulate(p[rank] * (len(p) - np.arange(len(p)))), 1)
    for f, h in zip(out, holm):
        same_side = (f["found"]["ratio"] > 1) == (f["checked"]["ratio"] > 1)
        f["holds"] = bool(f["found"]["p"] < 0.05 and h < 0.05 and same_side)
        f["checked"]["p_holm"] = float(h)
    return out


def twins(d, t):
    """5. Do the statistics hold on real people? Versions that are the same in every recorded text must differ only by luck."""
    v = d[d.test.isin(t.index[t.valid])]
    keys = ["test", "headline", "eyecatcher_id", "excerpt"]
    out = {}
    for name, k in {"same_but_share_text": keys, "identical": [*keys, "lede", "share_text", "square"]}.items():
        g = v.groupby(k, sort=False).ngroup().to_numpy()
        w = v.assign(g=g)
        a = w.groupby("g").agg(k=("g", "size"), c=("clicks", "sum"), first=("created_at", "min"), last=("created_at", "max"), shares=("share_text", "nunique"))
        p, _ = groups_differ(g, v.impressions.to_numpy(float), v.clicks.to_numpy(float))
        ok = (a.k > 1) & (a.c > 20) & ((a["last"] - a["first"]).dt.total_seconds() < 300) & ((a.shares > 1) if name != "identical" else True)
        out[name] = {"groups": int(ok.sum()), "differ": int((p[ok.to_numpy()] < 0.05).sum())}
    return out


def main():
    d = read()
    t = per_test(d)
    if (len(t), len(d), int(d.impressions.sum())) != (32_487, 150_817, 538_272_878):
        raise SystemExit("The files do not hold the numbers in the published paper. Delete data/raw and run this again.")
    store(d, t)
    findings = {"size": {"tests": len(t), "versions": len(d), "visitors": int(d.impressions.sum()), "from": str(t.created_on.min().date()), "to": str(t.created_on.max().date())},
                "split": split_by_month(t), "often": how_often(t), "curse": winners_curse(d, t), "headlines": headlines(d, t), "twins": twins(d, t)}
    with connect() as con:
        for name, value in findings.items():
            con.execute("INSERT INTO archive.findings VALUES (%s, %s)", (name, json.dumps(value)))
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports/archive.json").write_text(json.dumps(findings, indent=1), encoding="utf-8")
    with open(ROOT / "reports/headlines.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([("feature", "ratio_found", "p_found", "tests_checked", "ratio_checked", "low", "high", "p_holm", "holds"), *(
            (h["feature"], *(round(h["found"][k], 4) for k in ("ratio", "p")), h["checked"]["tests"], *(round(h["checked"][k], 4) for k in ("ratio", "low", "high", "p_holm")), h["holds"]) for h in findings["headlines"])])
    s, o = findings["split"], findings["often"]
    print(f"{len(t):,} tests loaded. Broken split: {s['inside']:.0%} in the faulty period, {s['outside']:.1%} outside. Clear difference: {o['clear']:,} of {o['tests']:,} valid tests.")


if __name__ == "__main__":
    main()
