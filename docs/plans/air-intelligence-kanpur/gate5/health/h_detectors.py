"""Gate 5 health detectors (Air Intelligence, Kanpur). Builds on c6-detectors-1.0.0 (copied). Version g5-health-1.0.0.

All detectors are causal (alarm at time t uses data <= t; reference-based daily alarms need the CPCB hour labelled
t+1, so they are placed at 00:00 of the next day). Scores are deviation statistics in their own units, NOT fault
probabilities (uncalibrated).
"""
import numpy as np
import pandas as pd
import detectors as D

VERSION = "g5-health-1.1.0"


def ref_aligned(ref, lag=1):
    """Reference value aligned to the low-cost label: low-cost hour t <-> CPCB hour t+lag."""
    return ref.shift(-lag)


def reference_discrepancy_daily(x, ref_al, min_obs=12, smooth_d=3):
    """Daily median of log(sensor) - log(aligned CPCB); smoothed with a trailing smooth_d-day median."""
    d = D.log1(x) - D.log1(ref_al)
    g = d.groupby(d.index.floor("D"))
    m = g.median(); m[g.count() < min_obs] = np.nan
    return m.rolling(smooth_d, min_periods=2).median()


def reference_discrepancy_monitor(Gdisc, thr, ref_lo_d=21, ref_hi_d=7):
    """(c) Reference-discrepancy detector: change of a sensor's discrepancy vs its own baseline (days d-21..d-7),
    minus the regional term (median change of the other paired sensors: removes the shared 3-Nov step and the
    common concentration effect). Alarm |net change| > thr (log). Day d alarm is available at 00:00 of d+1."""
    return D.parameter_trajectory_monitor(Gdisc, ref_lo_d=ref_lo_d, ref_hi_d=ref_hi_d, thr=thr, regional=True)


def tune_daily(score_frame, target=0.02, grid=None):
    """Smallest threshold with sensor-day alarm rate <= target on an unmodified frame of |scores|."""
    v = score_frame.abs().stack()
    grid = np.round(np.arange(0.05, 2.01, 0.01), 2) if grid is None else grid
    for t in grid:
        if (v > t).mean() <= target:
            return float(t), float((v > t).mean()), int(len(v))
    return float(grid[-1]), float((v > grid[-1]).mean()), int(len(v))


# ------------------------------------------------------------------ cross-stream (vendor / aggregator / physical)
def daily_log(series, min_obs=12):
    s = D.log1(series)
    g = s.groupby(s.index.floor("D"))
    m = g.median(); m[g.count() < min_obs] = np.nan
    return m


def conc_adjusted(lx, lref, fit_d=21, min_days=7):
    """Causal: day-d value of lx minus the prediction of a trailing fit_d-day OLS of lx on lref (days d-fit_d..d-1)."""
    out = pd.Series(np.nan, index=lx.index)
    a_all, b_all = lx.to_numpy(), lref.to_numpy()
    for i in range(len(lx)):
        a, b = a_all[max(0, i - fit_d):i], b_all[max(0, i - fit_d):i]
        m = np.isfinite(a) & np.isfinite(b)
        if m.sum() < min_days or not np.isfinite(a_all[i]) or not np.isfinite(b_all[i]) or np.std(b[m]) < 1e-6:
            continue
        sl, ic = np.polyfit(b[m], a[m], 1)
        out.iloc[i] = a_all[i] - (ic + sl * b_all[i])
    return out


def robust_z(e, win_d=28, min_d=10, floor=0.05):
    """Causal robust z of a daily deviation: e(d) / (1.4826 * trailing MAD of e over days d-win..d-1)."""
    mad = e.abs().rolling(win_d, min_periods=min_d).median().shift(1) * 1.4826
    return e / mad.clip(lower=floor)


def pair_deviation(streams, a, b, fit_d=21):
    """Deviation of stream a relative to stream b (daily logs), concentration-adjusted (trailing fit of a on b)."""
    return conc_adjusted(streams[a], streams[b], fit_d)


def classify_day(dev, z, d, lowcost, refs=("cpcb", "cams"), z_thr=3.0, eff=0.15):
    """Rule-based attribution for one day. dev/z: dict pair -> Series. A pair 'moves' when |z|>z_thr and |dev|>eff.
    Returns (label, evidence). Labels:
      aggregator_wide_lowcost : >=2 low-cost vendors move vs CAMS (and vs CPCB if present) in the same direction,
                                vendor-vs-vendor pairs quiet, CPCB-vs-CAMS quiet
      aggregator_wide_incl_ref: >=2 vendors AND CPCB move vs CAMS in the same direction; vendors vs CPCB quiet
      vendor_wide:<v>         : one vendor moves vs references and vs the other vendor(s); others quiet
      reference_side          : CPCB moves vs CAMS and vs all vendors, vendors vs CAMS quiet
      mixed / none
    The 'physical regime' case is the one where levels of every stream step but no pair moves -> 'none'."""
    def mv(p):
        if p not in dev or d not in dev[p].index:
            return None
        e, zz = dev[p].get(d, np.nan), z[p].get(d, np.nan)
        if not (np.isfinite(e) and np.isfinite(zz)):
            return None
        return int(np.sign(e)) if (abs(zz) > z_thr and abs(e) > eff) else 0
    ev = {}
    for p in dev:
        m = mv(p)
        if m is not None:
            ev["/".join(p)] = {"moves": m, "dev_log": round(float(dev[p][d]), 3), "z": round(float(z[p][d]), 2)}
    vc = {v: mv((v, "cams")) for v in lowcost}
    vp = {v: mv((v, "cpcb")) for v in lowcost}
    pc = mv(("cpcb", "cams"))
    present = [v for v in lowcost if vc[v] is not None]
    movers = [v for v in present if vc[v] != 0]
    vv = {}
    for i, a in enumerate(lowcost):
        for b in lowcost[i + 1:]:
            m = mv((a, b))
            if m is not None:
                vv[(a, b)] = m
    if not ev or all(x["moves"] == 0 for x in ev.values()):
        return "none", ev
    signs = {vc[v] for v in movers}
    if len(movers) >= 2 and len(signs) == 1:
        s = signs.pop()
        vv_quiet = all(m == 0 for m in vv.values())
        if pc is not None and pc == s and all((vp[v] in (0, None)) for v in movers):
            return "aggregator_wide_incl_ref", ev
        if vv_quiet and (pc in (0, None)):
            return "aggregator_wide_lowcost", ev
        return "multi_vendor_mixed", ev
    if len(movers) == 1 and len(present) >= 2:
        v = movers[0]
        others_quiet = all(vc[o] == 0 for o in present if o != v)
        vv_v = [m for (a, b), m in vv.items() if v in (a, b)]
        if others_quiet and any(m != 0 for m in vv_v):
            return f"vendor_wide:{v}", ev
    if len(movers) == 1 and len(present) == 1:
        return f"single_vendor_present:{movers[0]}", ev
    if pc not in (0, None) and not movers:
        return "reference_side_or_cams", ev
    return "mixed", ev


def lag_profile(a, b, lags=range(-3, 4)):
    """Correlation of hourly log-differences: a(t) vs b(t+L) for each L."""
    da, db = D.log1(a).diff(), D.log1(b).diff()
    return {L: da.corr(db.shift(-L)) for L in lags}


def rolling_best_lag(a, b, win_h=168, lags=range(-3, 4), step_h=24, min_pairs=72):
    """Causal: at the end of each UTC day, best lag of a vs b over the previous win_h hours (b at t+L).
    Note: lags L>0 need b up to t+L, so the evaluation is available L hours after the window end."""
    da, db = D.log1(a).diff(), D.log1(b).diff()
    ends = da.index[(da.index.hour == 23)]
    rows = []
    for e in ends:
        s0 = e - pd.Timedelta(hours=win_h - 1)
        A = da.loc[s0:e]
        cs = {}
        for L in lags:
            B = db.shift(-L).loc[s0:e]
            m = A.notna() & B.notna()
            cs[L] = A[m].corr(B[m]) if m.sum() >= min_pairs else np.nan
        fin = {k: v for k, v in cs.items() if np.isfinite(v)}
        rows.append({"day": e.floor("D"), "best": max(fin, key=fin.get) if fin else np.nan,
                     "cbest": max(fin.values()) if fin else np.nan, **{f"c{L}": cs[L] for L in lags}})
    return pd.DataFrame(rows).set_index("day")


def timing_monitor(prof, expected, gain=0.05, persist=2):
    """Alarm when the rolling best lag differs from the expected lag by >=1 h, beats the expected lag's correlation
    by >= gain, for `persist` consecutive days."""
    ce = prof[f"c{expected}"]
    cond = (prof.best != expected) & ((prof.cbest - ce) >= gain)
    return cond.astype(int).rolling(persist, min_periods=persist).sum() >= persist


# ------------------------------------------------------------------ v1.1: k-day pair-step statistic (used in h3)
def pair_step(a, b, k=3, fit_d=14, min_fit=72, min_recent=24):
    """Causal pair-step statistic. For day d: OLS of log(a) on log(b) over the hourly pairs of days
    [d-k-fit_d+1, d-k] (frozen before the recent window), then S(d) = median residual over the hourly pairs of the
    recent k days [d-k+1, d]. A persistent change in a relative to b shows as |S| for k..k+fit_d days; a change that
    both a and b see (and that the fitted slope explains) does not. Returns a daily Series."""
    la, lb = D.log1(a), D.log1(b)
    df = pd.DataFrame({"a": la, "b": lb}).dropna()
    days = la.index.floor("D").unique()
    out = pd.Series(np.nan, index=days)
    dd = df.index.floor("D")
    for d in days:
        r0, r1 = d - pd.Timedelta(days=k - 1), d
        f0, f1 = r0 - pd.Timedelta(days=fit_d), r0
        F = df[(dd >= f0) & (dd < f1)]; R = df[(dd >= r0) & (dd <= r1)]
        if len(F) < min_fit or len(R) < min_recent or F.b.std() < 0.05:
            continue
        sl, ic = np.polyfit(F.b, F.a, 1)
        out[d] = float(np.median(R.a - (ic + sl * R.b)))
    return out


def step_z(S, k=3, win_d=42, min_d=14, floor=0.03):
    """Robust z of S against the trailing median |S| of days [d-win_d, d-k] (causal, excludes the recent window)."""
    sc = S.abs().rolling(win_d, min_periods=min_d).median().shift(k) * 1.4826
    return S / sc.clip(lower=floor)


def timing_monitor_auto(prof, gain=0.05, persist=2, lo_d=21, hi_d=7):
    """Timing monitor whose expected lag is the mode of the best lag over days [d-lo_d, d-hi_d] (causal)."""
    best = prof.best
    exp = pd.Series(np.nan, index=prof.index)
    for i in range(len(prof)):
        w = best.iloc[max(0, i - lo_d):max(0, i - hi_d)].dropna()
        if len(w) >= 5:
            exp.iloc[i] = w.mode().iloc[0]
    ce = pd.Series([prof[f"c{int(e)}"].iloc[i] if np.isfinite(e) else np.nan for i, e in enumerate(exp)], index=prof.index)
    cond = (best != exp) & exp.notna() & ((prof.cbest - ce) >= gain)
    return cond.astype(int).rolling(persist, min_periods=persist).sum() >= persist, exp


# ------------------------------------------------------------------ v1.1: explain-away attribution (used in h3)
HYPOTHESES = {
    "vendor_wide:airveda": ["airveda"], "vendor_wide:aurassure": ["aurassure"], "vendor_wide:atmos": ["atmos"],
    "reference_side:cpcb": ["cpcb"], "context_side:cams": ["cams"],
    "aggregator_wide_lowcost": ["airveda", "aurassure", "atmos"],
    "aggregator_wide_incl_ref": ["airveda", "aurassure", "atmos", "cpcb"],
}


def attribute_day(dev, z, d, z_thr=3.0, eff=0.15, ambiguity=2.0):
    """Which stream(s) moved on day d? Each hypothesis H says the streams in H shifted by a common log step delta and
    the others did not; pair (a,b) then shows delta*([a in H]-[b in H]). Fit delta by weighted least squares on the
    pair z-scores; evidence = drop in sum of squared z. Alarm when the best evidence > z_thr^2 and |delta| > eff.
    A physical change seen by every stream (incl. CPCB and CAMS) predicts no pair step -> 'none'.
    Returns (label, info). 'ambiguous:A|B' when the runner-up is within `ambiguity` of the best evidence.
    The evidence is a deviation statistic, not a probability."""
    obs = {}
    for (a, b), S in dev.items():
        if d in S.index and np.isfinite(S.get(d, np.nan)) and np.isfinite(z[(a, b)].get(d, np.nan)) and z[(a, b)][d] != 0:
            zz = float(z[(a, b)][d]); obs[(a, b)] = (zz, zz / float(S[d]) if S[d] != 0 else np.nan)
    obs = {k: v for k, v in obs.items() if np.isfinite(v[1])}
    if not obs:
        return "not_assessable", {}
    present = sorted({x for p in obs for x in p})
    res = {}
    for h, members in HYPOTHESES.items():
        mem = [m for m in members if m in present]
        if not mem or (h.startswith("aggregator") and len([m for m in mem if m != "cpcb"]) < 2):
            continue
        if h == "aggregator_wide_incl_ref" and "cpcb" not in mem:
            continue
        num = den = 0.0
        for (a, b), (zz, w) in obs.items():
            c = (a in mem) - (b in mem)
            num += zz * c * w; den += (c * w) ** 2
        if den == 0:
            continue
        res[h] = {"evidence": num ** 2 / den, "delta_log": num / den}
    if not res:
        return "none", {"pairs": {"/".join(k): round(v[0], 2) for k, v in obs.items()}}
    order = sorted(res, key=lambda k: -res[k]["evidence"])
    best = order[0]; ev = res[best]["evidence"]
    info = {"pairs_z": {"/".join(k): round(v[0], 2) for k, v in obs.items()},
            "best": best, "evidence": round(ev, 2), "delta_log": round(res[best]["delta_log"], 3),
            "runner_up": order[1] if len(order) > 1 else None,
            "runner_up_evidence": round(res[order[1]]["evidence"], 2) if len(order) > 1 else None, "streams": present}
    if ev <= z_thr ** 2 or abs(res[best]["delta_log"]) <= eff:
        return "none", info
    if len(order) > 1 and ev - res[order[1]]["evidence"] < ambiguity and abs(res[order[1]]["delta_log"]) > eff:
        return f"ambiguous:{best}|{order[1]}", info
    return best, info
