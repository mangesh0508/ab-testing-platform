"""Each formula against a second source: scipy, a textbook value, or brute-force simulation."""
from math import comb

import numpy as np
import pytest
from scipy.integrate import quad
from scipy.stats import binom, chi2_contingency, chisquare, false_discovery_control, norm

import prove
import stats


def test_the_safe_line_holds_for_a_random_walk():
    assert stats.safe_line() == pytest.approx(2.2414, abs=1e-4)
    rng = np.random.default_rng(1)
    crossed = 0
    for _ in range(10):
        walk = np.cumsum(rng.normal(size=(2000, 2000)) / np.sqrt(2000), axis=1)
        crossed += (np.abs(walk).max(1) >= stats.safe_line()).sum()
    assert 0.040 < crossed / 20_000 < 0.052                             # 5% is for looking without pause; 2,000 looks come just below


def test_the_plan_reaches_its_power():
    n = stats.plan(0.10, 0.02)
    exact = 0.10 * 0.90 + 0.12 * 0.88
    assert n == int(np.ceil((2.241403 + 0.841621) ** 2 * exact / 0.0004))
    rng = np.random.default_rng(2)
    a, b = rng.binomial(n, 0.10, 200_000) / n, rng.binomial(n, 0.12, 200_000) / n
    power = ((b - a) / np.sqrt(a * (1 - a) / n + b * (1 - b) / n) > stats.safe_line()).mean()
    assert power == pytest.approx(0.80, abs=0.01)


def test_the_ordinary_comparison_equals_scipy():
    r = stats.compare(5000, 500, 5100, 590)
    assert r["p_value"] == pytest.approx(chi2_contingency([[500, 4500], [590, 4510]], correction=False).pvalue)
    assert r["low"] == pytest.approx(0.0035948, abs=1e-6) and r["high"] == pytest.approx(0.0277777, abs=1e-6)  # by hand: 0.0156863 -+ 1.959964 x 0.0061692


def test_the_example_in_the_docs():
    assert stats.compare(1000, 50, 1000, 65)["p_value"] == pytest.approx(0.15, abs=0.005)
    assert stats.compare(10_000, 500, 10_000, 650)["p_value"] < 0.0001


def test_the_safe_interval_is_wider_early_and_narrows():
    early, late = stats.compare(500, 50, 500, 60, planned=5000), stats.compare(5000, 500, 5000, 600, planned=5000)
    assert early["high"] - early["low"] > 3 * (late["high"] - late["low"])
    ordinary = stats.compare(5000, 500, 5000, 600)
    assert (late["high"] - late["low"]) / (ordinary["high"] - ordinary["low"]) == pytest.approx(2.2414 / 1.95996, abs=1e-4)


def test_split_evidence_equals_the_integral():
    for a, b in [(10, 14), (60, 35), (3, 0)]:
        integral = quad(lambda p: comb(a + b, a) * p ** a * (1 - p) ** b, 0, 1)[0] / binom.pmf(a, a + b, 0.5)
        assert stats.split_evidence(a, b) == pytest.approx(integral, rel=1e-6)
    assert stats.split_evidence(50_000, 50_100) < 1 and stats.split_evidence(50_000, 45_000) > 1e6


def test_verdicts():
    v = lambda *x: stats.verdict(*x, planned=5000)  # noqa: E731
    assert v(5000, 500, 5000, 600) == "launch" and v(5000, 600, 5000, 500) == "keep"
    assert v(5000, 500, 5000, 505) == "no difference" and v(2000, 200, 2000, 205) is None
    assert v(5000, 500, 4400, 900) == "broken split"                    # a broken split comes first, however good B looks
    assert v(90, 1, 90, 40) is None                                     # too few visitors to say anything


def test_many_groups_equal_scipy_one_by_one():
    rng = np.random.default_rng(4)
    group = np.sort(rng.integers(0, 50, 300))
    group = np.unique(group, return_inverse=True)[1]
    n = rng.integers(500, 4000, 300)
    c = rng.binomial(n, 0.03)
    p, s = stats.groups_differ(group, n.astype(float), c.astype(float))
    for g in np.unique(group):
        m, x = n[group == g], c[group == g]
        if len(m) > 1:
            assert p[g] == pytest.approx(chi2_contingency([x, m - x], correction=False).pvalue) and s[g] == pytest.approx(chisquare(m).pvalue)
        else:
            assert np.isnan(p[g]) and np.isnan(s[g])


def test_allowing_for_many_tests_equals_scipy():
    p = np.random.default_rng(5).random(1000) ** 2
    assert np.allclose(stats.allow_for_many(p), false_discovery_control(p))


def test_smallest_effect_is_found_four_times_out_of_five():
    lift, n, rate = stats.smallest_effect(0.013, 3079), 3079, 0.013
    rng = np.random.default_rng(6)
    a, b = rng.binomial(n, rate, 200_000) / n, rng.binomial(n, rate * (1 + lift), 200_000) / n
    assert ((b - a) / np.sqrt(a * (1 - a) / n + b * (1 - b) / n) > norm.isf(0.025)).mean() == pytest.approx(0.80, abs=0.03)


def test_the_simulation_uses_the_same_rule_as_the_app():
    rng = np.random.default_rng(7)
    n = stats.plan(0.10, 0.03)
    counts = prove.run(0.10, 0.12, n, rng, tests=300)
    side, look = prove.crossings(counts, n)
    alarm = prove.split_alarm(counts[0], counts[2])
    for i in np.flatnonzero(~alarm):
        answers = [stats.verdict(*(c[i, k] for c in counts), planned=n) for k in range(prove.LOOKS)]
        first = next(k for k, a in enumerate(answers) if a or k == prove.LOOKS - 1)
        assert first == look[i] and answers[first] in {1: ("launch",), -1: ("keep",), 0: ("no difference", None)}[int(side[i])]


@pytest.mark.parametrize("baseline", [0.02, 0.10, 0.50])
def test_false_alarms_stay_below_5_percent_at_other_rates(baseline):
    n = stats.plan(baseline, baseline * 0.2)
    side, _ = prove.crossings(prove.run(baseline, baseline, n, np.random.default_rng(8), tests=20_000), n)
    assert (side != 0).mean() < 0.053
