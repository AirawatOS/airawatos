"""Eligibility v1.1 (protocol amendment AM-1, frozen before any P1 data). A thin layer over the UNCHANGED v1.0
rules (eligibility.py, eligibility-rules-1.0.0):

1. Clipped PM2.5 hours are flagged at hour level by QA (qa.py) instead of restricting the sensor, so the v1.0
   restriction rule "at least 1 clipping-alarm hour" is switched off. The clipping evidence is still reported.
2. Network gain = reliability-weighted median of the pooled QA-ok (LC_t, CPCB_t+1) log-ratio pairs of the candidate
   anchors; each pair carries its anchor's reliability_weight (eligibility.reliability_weight, unchanged).
3. Hard gate: only anchors classed suspected_faulty or restricted that day are dropped.
4. Spatial inputs are NOT gated (all QA-ok sensors).
Weights are not probabilities."""
import numpy as np
import pandas as pd

from . import eligibility as E

VERSION = "eligibility-rules-1.1.0"
BASE_VERSION = E.VERSION
HARD_GATE = ("suspected_faulty", "restricted")


def classify(*args, **kw):
    """v1.0 classify with the clipping restriction rule disabled (clipped hours are QA-flagged instead)."""
    old = E.RULES["clip_restrict_h"]
    E.RULES["clip_restrict_h"] = np.inf
    try:
        df = E.classify(*args, **kw)
    finally:
        E.RULES["clip_restrict_h"] = old
    return df


def weighted_median(x, w):
    x = np.asarray(x, float); w = np.asarray(w, float)
    m = np.isfinite(x) & np.isfinite(w) & (w > 0)
    x, w = x[m], w[m]
    if not len(x):
        return np.nan
    o = np.argsort(x, kind="mergesort"); x, w = x[o], w[o]
    c = np.cumsum(w)
    return float(x[np.searchsorted(c, 0.5 * c[-1])])


def network_gain(LRH, d, anchors, weights):
    """log gain for day d from pairs available in [d-168 h, d). anchors: candidate ids (already hard-gated).
    Returns (log gain or nan, n_pairs used, details per anchor)."""
    w = E.per_anchor_medians(LRH, d, anchors)
    det = {}
    xs, ws = [], []
    for a in w.columns:
        v = w[a].dropna().to_numpy()
        wa = float(weights.get(a, 0.0))
        det[a] = {"weight": round(wa, 4), "n_pairs": int(len(v)), "median_log_ratio": (round(float(np.median(v)), 4) if len(v) else None)}
        if len(v) >= 12 and wa > 0:
            xs.append(v); ws.append(np.full(len(v), wa))
    n = int(sum(len(v) for v in xs))
    if n < E.RULES["gain_min_pairs"]:
        return np.nan, n, det
    return weighted_median(np.concatenate(xs), np.concatenate(ws)), n, det
