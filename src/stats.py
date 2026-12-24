"""The statistics of an A/B test. Every formula is here, and tests/test_stats.py checks each one against a second source or by simulation."""
from math import exp, log, sqrt

import numpy as np
from scipy.optimize import brentq
from scipy.special import betaln
from scipy.stats import chi2, norm

ALPHA, POWER = 0.05, 0.80
SPLIT_LIMIT = 1000                  # evidence of 1,000 to 1 before a split is called broken
MIN_VISITORS, MIN_CONVERSIONS = 100, 10     # per version, and in total: with less, the normal approximation is poor


def safe_line(alpha=ALPHA):
    """How far a result may wander by luck at ANY moment of a test, in standard errors at the planned end.

    Without a real difference, the running result behaves like a random walk. The chance that such a walk ever crosses +-c before the
    planned end is 4 x P(Z > c) (reflection principle), so c = 2.24 keeps it at 5%. A single look at the end would need 1.96.
    """
    return norm.isf(alpha / 4)


def plan(baseline, effect, alpha=ALPHA, power=POWER):
    """Visitors per version needed to find an absolute increase of `effect` with the given power."""
    a, b = baseline, baseline + effect
    return int(np.ceil((safe_line(alpha) + norm.ppf(power)) ** 2 * (a * (1 - a) + b * (1 - b)) / effect ** 2))


def compare(an, ax, bn, bx, planned=None, alpha=ALPHA):
    """B minus A. With `planned`, the interval is safe to read at any moment; without, it is the ordinary 95% interval for one look at the end."""
    pa, pb = ax / an, bx / bn
    se = sqrt(pa * (1 - pa) / an + pb * (1 - pb) / bn)
    share = 1.0 if planned is None else min(1.0, (an + bn) / (2 * planned))
    width = (norm.isf(alpha / 2) if planned is None else safe_line(alpha) / sqrt(share)) * se
    pooled = (ax + bx) / (an + bn)
    se0 = sqrt(pooled * (1 - pooled) * (1 / an + 1 / bn))
    return {"rate_a": pa, "rate_b": pb, "difference": pb - pa, "low": pb - pa - width, "high": pb - pa + width,
            "p_value": float(2 * norm.sf(abs(pb - pa) / se0)) if se0 else 1.0, "share": share}


def split_evidence(an, bn):
    """How many times better 'the split is not 50:50' explains the counts than '50:50'. Safe to check at any moment (Ville's inequality)."""
    return exp(min(700.0, betaln(an + 1, bn + 1) + (an + bn) * log(2)))


def verdict(an, ax, bn, bx, planned):
    """launch | keep | no difference | broken split, or None: keep collecting."""
    if split_evidence(an, bn) >= SPLIT_LIMIT:
        return "broken split"
    if min(an, bn) < MIN_VISITORS or ax + bx < MIN_CONVERSIONS:
        return None
    r = compare(an, ax, bn, bx, planned)
    if r["low"] > 0:
        return "launch"
    if r["high"] < 0:
        return "keep"
    return "no difference" if an + bn >= 2 * planned else None


# ---------- many tests at once (the archive) ----------
def groups_differ(group, visitors, clicks):
    """Chi-square p-value per group: do its versions share one click rate? Also the p-value for equal numbers of visitors."""
    k = np.bincount(group)
    n, c = np.bincount(group, visitors), np.bincount(group, clicks)
    r, mean = (c / n)[group], (n / k)[group]
    with np.errstate(divide="ignore", invalid="ignore"):
        x = np.nan_to_num((clicks - visitors * r) ** 2 / (visitors * r * (1 - r)))
        p, s = chi2.sf(np.bincount(group, x), k - 1), chi2.sf(np.bincount(group, (visitors - mean) ** 2 / mean), k - 1)
    p[k == 1] = s[k == 1] = np.nan
    return p, s


def allow_for_many(p):
    """Benjamini-Hochberg: among the results with q below 5%, at most about 5% are expected to be luck."""
    order = np.argsort(p)
    q = np.minimum.accumulate((p[order] * len(p) / np.arange(1, len(p) + 1))[::-1])[::-1]
    out = np.empty(len(p))
    out[order] = np.minimum(q, 1)
    return out


def smallest_effect(rate, visitors, alpha=ALPHA, power=POWER):
    """The relative lift a test with this many visitors per version finds four times out of five."""
    def gap(lift):
        b = rate * (1 + lift)
        return lift * rate / sqrt((rate * (1 - rate) + b * (1 - b)) / visitors) - norm.isf(alpha / 2) - norm.ppf(power)
    return brentq(gap, 1e-6, 1 / rate - 1 - 1e-9)
