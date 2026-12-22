"""QA for P1 (qa-basic 0.1.0 as frozen in p1_models.json, re-implemented on the as-stored readings, plus the v1.1
hour-level clipping flag of amendment AM-1). Operates on wide hourly frames (index = regular UTC hours, columns =
sensors). The flags are as-of: they use only the values in the frame (data stored by the run's data cut)."""
import numpy as np
import pandas as pd


def frozen_mask(X, min_run):
    """True for every hour belonging to a run of >= min_run consecutive identical values (as seen so far)."""
    out = np.zeros(X.shape, bool)
    A = X.to_numpy()
    for j in range(A.shape[1]):
        a = A[:, j]
        fin = np.isfinite(a)
        same = np.zeros(len(a), bool)
        same[1:] = fin[1:] & fin[:-1] & (a[1:] == a[:-1])
        start = ~same
        rid = np.cumsum(start)
        cnt = np.bincount(rid)
        out[:, j] = fin & (cnt[rid] >= min_run)
    return pd.DataFrame(out, index=X.index, columns=X.columns)


def clip_mask(X, exact_values, plateau_min, plateau_hours, plateau_max_ratio):
    """Hour-level clipping flags: value exactly at a known ceiling, or part of a >= plateau_hours stretch of
    consecutive hours all >= plateau_min whose max/min <= plateau_max_ratio."""
    m = np.zeros(X.shape, bool)
    A = X.to_numpy()
    for v in exact_values:
        m |= (A == v)
    k = int(plateau_hours)
    if len(A) >= k:
        from numpy.lib.stride_tricks import sliding_window_view
        W = sliding_window_view(A, k, axis=0)          # (T-k+1, S, k): window starting at row i
        with np.errstate(invalid="ignore", divide="ignore"):
            ok = np.isfinite(W).all(axis=2) & (W >= plateau_min).all(axis=2) & (W.max(axis=2) / W.min(axis=2) <= plateau_max_ratio)
        for o in range(k):
            m[o:o + ok.shape[0]] |= ok
    return pd.DataFrame(m, index=X.index, columns=X.columns)


def qa_ok(X, net, cfg):
    """Returns (ok mask, flags dict of masks). net: Series sensor -> network."""
    lo, hi = cfg["pm25_range"]
    rng = X.notna() & ((X < lo) | (X > hi))
    fz = frozen_mask(X, cfg["frozen_min_run_h"])
    clip = pd.DataFrame(False, index=X.index, columns=X.columns)
    cc = cfg["clip"]
    cols = [c for c in X.columns if net.get(c) in cc["networks"]]
    if cols:
        clip[cols] = clip_mask(X[cols], cc["exact_values"], cc["plateau_min"], cc["plateau_min_hours"], cc["plateau_max_ratio"])
    ok = X.notna() & ~rng & ~fz & ~clip
    return ok, {"out_of_range": rng, "frozen": fz, "clipped": clip}
