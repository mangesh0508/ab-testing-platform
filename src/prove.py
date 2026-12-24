"""Run tens of thousands of made-up A/B tests with a known answer, to show what the app's rule gets right and what common habits get wrong.

Every made-up test is looked at 100 times while visitors arrive. Results: archive.findings ('proof') and reports/proof.json.
"""
import json

import numpy as np
from scipy.special import betaln
from scipy.stats import norm

from db import ROOT, connect
from stats import ALPHA, MIN_CONVERSIONS, MIN_VISITORS, SPLIT_LIMIT, plan, safe_line

TESTS, LOOKS, SEED = 20_000, 100, 2026
BASELINE, EFFECT = 0.10, 0.02
HABITS = (1, 2, 5, 10, 20, 50, 100)


def run(rate_a, rate_b, per_version, rng, tests=TESTS, lost_b=0.0):
    """Counts after each look, one row per test."""
    total = np.diff(np.linspace(0, 2 * per_version, LOOKS + 1).round().astype(int))
    a = rng.binomial(total, 0.5, (tests, LOOKS))
    b = rng.binomial(total - a, 1 - lost_b)
    ax, bx = rng.binomial(a, rate_a), rng.binomial(b, rate_b)
    return tuple(np.cumsum(x, axis=1).astype(float) for x in (a, ax, b, bx))


def signal(an, ax, bn, bx):
    """The difference in standard errors at every look."""
    pa, pb = ax / an, bx / bn
    se = np.sqrt(pa * (1 - pa) / an + pb * (1 - pb) / bn)
    return np.divide(pb - pa, se, out=np.zeros_like(se), where=se > 0)


def crossings(counts, per_version):
    """Where the app's rule first decides: +1 for B, -1 for A, 0 never; and at which look."""
    an, ax, bn, bx = counts
    share = np.minimum(1, (an + bn) / (2 * per_version))
    ready = (np.minimum(an, bn) >= MIN_VISITORS) & (ax + bx >= MIN_CONVERSIONS)
    z = signal(*counts) * ready
    hit = np.abs(z) * np.sqrt(share) >= safe_line()
    look = np.where(hit.any(1), hit.argmax(1), LOOKS - 1)
    row = np.arange(len(z))
    return np.where(hit.any(1), np.sign(z[row, look]), 0), look


def split_alarm(an, bn):
    return (betaln(an + 1, bn + 1) + (an + bn) * np.log(2) >= np.log(SPLIT_LIMIT)).any(1)


def main():
    rng = np.random.default_rng(SEED)
    n = plan(BASELINE, EFFECT)
    fixed = int(np.ceil(n * ((norm.isf(ALPHA / 2) + norm.ppf(0.8)) / (safe_line() + norm.ppf(0.8))) ** 2))
    same, real = run(BASELINE, BASELINE, n, rng), run(BASELINE, BASELINE + EFFECT, n, rng)
    z = np.abs(signal(*same))
    peeking = [{"looks": k, "ordinary": float((z[:, [round(LOOKS * (i + 1) / k) - 1 for i in range(k)]] > norm.isf(ALPHA / 2)).any(1).mean())} for k in HABITS]
    wrong, _ = crossings(same, n)
    found, look = crossings(real, n)
    an, ax, bn, bx = real
    row = np.arange(TESTS)
    observed = (bx / bn - ax / an)[row, look]
    early = (found > 0) & (look < LOOKS // 2)
    broken = run(BASELINE, BASELINE, n, rng, lost_b=0.10)
    proof = {"tests": TESTS, "looks": LOOKS, "baseline": BASELINE, "effect": EFFECT, "planned": n, "planned_ordinary": fixed, "peeking": peeking, "app_false_alarm": float((wrong != 0).mean()),
             "app_finds": float((found > 0).mean()), "app_wrong_way": float((found < 0).mean()), "average_share": float(((look + 1) / LOOKS).mean()),
             "observed_when_found": float(observed[found > 0].mean()), "observed_when_early": float(observed[early].mean()), "early": float(early.mean()),
             "split_false_alarm": float(split_alarm(same[0], same[2]).mean()), "split_finds": float(split_alarm(broken[0], broken[2]).mean())}
    with connect() as con:
        con.execute("INSERT INTO archive.findings VALUES ('proof', %s) ON CONFLICT (name) DO UPDATE SET value = excluded.value", (json.dumps(proof),))
    (ROOT / "reports/proof.json").write_text(json.dumps(proof, indent=1), encoding="utf-8")
    print(json.dumps(proof, indent=1))


if __name__ == "__main__":
    main()
