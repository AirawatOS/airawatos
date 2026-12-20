"""Gate 5 -- calibration ELIGIBILITY assessment (Air Intelligence, Kanpur). Frozen rules; see eligibility_spec.md.

One assessment per sensor per UTC day D:  {class, reasons[], evidence{}, window}.
Every rule uses ONLY data available up to the end of day D-1 (UTC): low-cost readings up to D-1 23:00 and CPCB
readings up to D-1 23:00 (so no CPCB value labelled on day D is ever used for day D).

Alignment (primary): low-cost hour t is paired with CPCB hour t+1 (gate-5 finding: the lag-correlation of hourly
log-differences peaks at +1 h). A pair (t, t+1) becomes available at t+1. Lag 0 is kept as a sensitivity (ALIGN_LAG).

The health detectors are reused unchanged from gate4/c6_sensor_health/detectors.py (causal, low-cost peers only).
Scores are deviation statistics in their own units, NOT probabilities of fault.
"""
import sys
import numpy as np
import pandas as pd

# VENDORED: the only change from the upstream file is this import (was a sys.path insert + "import detectors as D").
from . import detectors as D  # noqa: E402  (c6-detectors-1.0.0, reused unchanged)

VERSION = "eligibility-rules-1.0.0"
TUNING_PERIOD = {"health_and_peer_rules": ["2026-08-01", "2026-10-31"],
                 "reference_rules (CPCB exists only from 7 Oct)": ["2026-10-07", "2026-10-31"],
                 "frozen_on": "2026-10-31 (no November data or November metric inspected while setting a threshold)"}
WIN_H = 168                        # evidence window: the 7 days before D

RULES = {
    # insufficient evidence
    "min_ok_hours_7d": 72,                   # < 3 days of QA-ok hours in the last 7 days
    "min_peer_hours_7d": 24,                 # peer ratio needs >= 24 hourly residuals
    # suspected fault (not a confirmed fault)
    "peer_ratio_fault_log": np.log(3.0),     # |median log(sensor/vendor peers)| > log 3  (~4 local SD, C8: ~0.28 log)
    "frozen_fault_h": 48,                    # >= 48 h of repeated identical values in 7 d
    # restricted (data kept, no calibration role)
    "peer_ratio_restrict_log": np.log(2.0),  # > factor 2 from vendor peers (~2.5 local SD)
    "frozen_restrict_h": 12,
    "clip_restrict_h": 1,
    "qa_bad_share_restrict": 0.25,           # > 25 % of reported hours suspect/reject
    "spike_share_restrict": 0.10,
    # spatial eligibility (local deviation must be trustworthy)
    "bias_alarm_h": 24, "drift_alarm_days": 1, "gaincp_alarm_h": 24,   # level instability (C6 detectors)
    "delay_alarm_h": 6,                       # timing vs peers (C6 delay detector)
    # anchor eligibility
    "anchor_max_km": 2.0,
    "anchor_min_pairs_7d": 72,                # (low-cost t, CPCB t+1) QA-ok pairs
    "anchor_peer_ratio_log": np.log(1.6),     # anchor must read like its vendor (< ~1.7 local SD)
    "anchor_ref_consistency_log": 0.5,        # |log ratio-to-reference - median of other same-vendor candidates|
    "anchor_timing_lags_ok": [0, 1],          # best lag of d log(LC_t) vs d log(CPCB_{t+L}), L in -3..3
    "anchor_timing_min_corr": 0.2,
    "ref_min_ok_hours_7d": 72, "ref_min_ok_hours_prev_day": 12,
    # gain
    "gain_min_pairs": 24, "gain_carry_forward_days": 3,
}
CLASSES = ["reference_anchor", "anchor_eligible", "spatial_eligible", "transfer_eligible", "observation_only",
           "restricted", "suspected_faulty", "insufficient_evidence"]
PERMISSIONS = {  # class -> (may anchor, may receive vendor-pooled calibration, may feed spatial estimation)
    "reference_anchor": (True, False, False), "anchor_eligible": (True, True, True),
    "spatial_eligible": (False, True, True), "transfer_eligible": (False, True, False),
    "observation_only": (False, False, False), "restricted": (False, False, False),
    "suspected_faulty": (False, False, False), "insufficient_evidence": (False, False, False)}
LC = ["airveda", "aurassure"]


def _at_day_start(F, days):
    """Rolling-window frame already shifted so that row D 00:00 summarises hours <= D-1 23:00."""
    return F.reindex(days)


def _win_sum(A):
    return A.astype(float).rolling(WIN_H, min_periods=1).sum().shift(1)


def health_evidence(X, ok, net, days):
    """Low-cost-only evidence (no CPCB). X, ok: wide hourly frames (low-cost sensors). Returns dict of day x sensor."""
    C = D.consensus_leave_out(X, ok, net)
    return health_evidence_cols(X, ok, C, days, list(X.columns))


def health_evidence_cols(X, ok, C, days, cols):
    """Same evidence for a subset of sensors given a precomputed leave-out consensus C."""
    X, ok, C = X[cols], ok[cols], C[cols]
    R = D.residual(X.where(ok), C)
    E = {}
    E["ok_hours_7d"] = _win_sum(ok)
    rep = _win_sum(X.notna())
    E["qa_bad_share_7d"] = ((rep - E["ok_hours_7d"]) / rep.replace(0, np.nan))
    E["frozen_hours_7d"] = _win_sum(D.detect_frozen(X, **D.p("frozen"))[0])
    E["clip_hours_7d"] = _win_sum(D.detect_clipping(X, C, **D.p("clip"))[0])
    dal, dlag = D.detect_delay(X.where(ok), C, **D.p("delay"))
    E["delay_alarm_hours_7d"] = _win_sum(dal)
    sp, _ = D.detect_spike(R, k=6.0, floor=0.5)
    E["spike_share_7d"] = _win_sum(sp & R.notna()) / E["ok_hours_7d"].replace(0, np.nan)
    E["peer_ratio_log_7d"] = R.rolling(WIN_H, min_periods=RULES["min_peer_hours_7d"]).median().shift(1)
    E["peer_hours_7d"] = _win_sum(R.notna())
    E["bias_alarm_hours_7d"] = _win_sum(D.detect_bias(R, **D.p("bias"))[0])
    dr, _ = D.detect_drift(R, C=C, hourly_index=X.index, **D.p("drift"))
    E["drift_alarm_days_7d"] = _win_sum(dr)
    E["gaincp_alarm_hours_7d"] = _win_sum(D.detect_gain_changepoint(X.where(ok), C, **D.p("gain_cp"))[0])
    return {k: _at_day_start(v, days) for k, v in E.items()}, C


def pair_series(x, c, lag):
    """Hourly log ratio of low-cost t to CPCB t+lag, indexed by the hour the pair becomes available (t+lag)."""
    lr = np.log(x.clip(lower=1) / c.shift(-lag).clip(lower=1))
    return lr.shift(lag)


def reference_evidence(X, ok, CP, meta, days, lag=1):
    """Per candidate anchor (<= anchor_max_km of a CPCB station): pairs, ratio to reference, timing vs reference."""
    cand = meta[(meta.ref_km <= RULES["anchor_max_km"]) & meta.net.isin(LC)].index.intersection(X.columns)
    E = {k: pd.DataFrame(np.nan, index=days, columns=X.columns) for k in
         ["pairs_7d", "ref_ratio_log_7d", "ref_ok_hours_7d", "timing_best_lag_h", "timing_best_corr", "timing_corr_lag0",
          "timing_corr_lag1"]}
    LRH = pd.DataFrame(np.nan, index=X.index, columns=cand)   # hourly availability-indexed log ratios (for gains)
    for a in cand:
        r = meta.at[a, "ref"]; c = CP[r]; x = X[a].where(ok[a])
        lk = pair_series(x, c, lag); LRH[a] = lk
        E["pairs_7d"][a] = _win_sum(lk.notna()).reindex(days)
        E["ref_ratio_log_7d"][a] = lk.rolling(WIN_H, min_periods=12).median().shift(1).reindex(days)
        E["ref_ok_hours_7d"][a] = _win_sum(c.notna()).reindex(days)
        dx = np.log(x.clip(lower=1) + D.OFFSET).diff(); dc = np.log(c.clip(lower=1) + D.OFFSET).diff()
        cors = {}
        for L in range(-3, 4):
            cc = dx.rolling(WIN_H, min_periods=48).corr(dc.shift(-L))   # value at t uses CPCB up to t+max(L,0)
            cors[L] = cc.shift(max(L, 0) + 1).reindex(days)
        Cm = pd.DataFrame(cors)
        E["timing_best_lag_h"][a] = Cm.fillna(-np.inf).idxmax(axis=1).astype(float).where(Cm.notna().any(axis=1))
        E["timing_best_corr"][a] = Cm.max(axis=1)
        E["timing_corr_lag0"][a] = Cm[0]; E["timing_corr_lag1"][a] = Cm[1]
    return E, LRH, list(cand)


def classify(H, Rf, meta, days, sensors, cand, exclude_ref=None, cpcb_ids=(), cp_prev_day_ok=None):
    """Apply the frozen rules. Returns long DataFrame: day, sensor_id, class, reasons, evidence..., window."""
    rows = []
    g = lambda E, k, d, s: (float(E[k].at[d, s]) if s in E[k].columns and np.isfinite(E[k].at[d, s]) else np.nan)
    for d in days:
        win = [str(d - pd.Timedelta(hours=WIN_H)), str(d - pd.Timedelta(hours=1))]
        prelim = {}
        for s in sensors:
            ev = {k: g(H, k, d, s) for k in H}
            reasons = []; cls = None
            okh, pr = ev["ok_hours_7d"], ev["peer_ratio_log_7d"]
            if not (okh >= RULES["min_ok_hours_7d"]):
                cls = "insufficient_evidence"; reasons.append(f"only {0 if np.isnan(okh) else int(okh)} QA-ok hours in 7 d (< {RULES['min_ok_hours_7d']})")
            elif not np.isfinite(pr):
                cls = "insufficient_evidence"; reasons.append("vendor peer consensus not computable (< 5 peers or < 24 h)")
            if cls is None:
                if abs(pr) > RULES["peer_ratio_fault_log"]:
                    reasons.append(f"reads x{np.exp(pr):.2f} its vendor peers (beyond x1/3..x3)")
                if ev["frozen_hours_7d"] >= RULES["frozen_fault_h"]:
                    reasons.append(f"{int(ev['frozen_hours_7d'])} h frozen in 7 d")
                if reasons: cls = "suspected_faulty"
            if cls is None:
                if abs(pr) > RULES["peer_ratio_restrict_log"]: reasons.append(f"reads x{np.exp(pr):.2f} its vendor peers (beyond x1/2..x2)")
                if ev["frozen_hours_7d"] >= RULES["frozen_restrict_h"]: reasons.append(f"{int(ev['frozen_hours_7d'])} h frozen in 7 d")
                if ev["clip_hours_7d"] >= RULES["clip_restrict_h"]: reasons.append(f"{int(ev['clip_hours_7d'])} h at a clipping ceiling")
                if ev["qa_bad_share_7d"] > RULES["qa_bad_share_restrict"]: reasons.append(f"{ev['qa_bad_share_7d']:.0%} of reported hours QA suspect/reject")
                if ev["spike_share_7d"] > RULES["spike_share_restrict"]: reasons.append(f"{ev['spike_share_7d']:.0%} spike hours")
                if reasons: cls = "restricted"
            if cls is None:
                lvl = []
                if ev["bias_alarm_hours_7d"] >= RULES["bias_alarm_h"]: lvl.append(f"bias alarm {int(ev['bias_alarm_hours_7d'])} h")
                if ev["drift_alarm_days_7d"] >= RULES["drift_alarm_days"]: lvl.append("drift alarm")
                if ev["gaincp_alarm_hours_7d"] >= RULES["gaincp_alarm_h"]: lvl.append(f"gain change-point {int(ev['gaincp_alarm_hours_7d'])} h")
                tim = ev["delay_alarm_hours_7d"] >= RULES["delay_alarm_h"]
                if tim: lvl.append(f"timing vs peers: delay alarm {int(ev['delay_alarm_hours_7d'])} h")
                # anchor checks
                anc = []; ae = {}
                if s in cand and meta.at[s, "ref"] != exclude_ref:
                    for k in Rf: ae[k] = g(Rf, k, d, s)
                    if not (ae["ref_ok_hours_7d"] >= RULES["ref_min_ok_hours_7d"]): anc.append("reference has too few hours")
                    if not (ae["pairs_7d"] >= RULES["anchor_min_pairs_7d"]): anc.append(f"{0 if np.isnan(ae['pairs_7d']) else int(ae['pairs_7d'])} reference pairs (< {RULES['anchor_min_pairs_7d']})")
                    if abs(pr) > RULES["anchor_peer_ratio_log"]: anc.append(f"peer ratio x{np.exp(pr):.2f} outside x1/1.6..x1.6")
                    if not (ae["timing_best_corr"] >= RULES["anchor_timing_min_corr"]): anc.append("timing vs reference not verifiable (corr < 0.2)")
                    elif int(ae["timing_best_lag_h"]) not in RULES["anchor_timing_lags_ok"]: anc.append(f"timing vs reference: best lag {int(ae['timing_best_lag_h']):+d} h")
                elif s in cand:
                    anc.append("its reference is held out")
                else:
                    anc.append(f"{meta.at[s, 'ref_km']:.1f} km from a reference (> {RULES['anchor_max_km']})")
                ev.update(ae)
                prelim[s] = {"lvl": lvl, "anc": anc, "ev": ev}
                continue
            rows.append({"day": d, "sensor_id": s, "class": cls, "reasons": reasons, "evidence": ev, "window": win})
        # cross-anchor consistency of ratio to reference (same vendor, leave-one-out, health-passing candidates)
        pre_anchor = [s for s, v in prelim.items() if not v["anc"] and not v["lvl"]]
        for s in pre_anchor:
            v = prelim[s]; others = [o for o in pre_anchor if o != s and meta.at[o, "net"] == meta.at[s, "net"]]
            vals = [prelim[o]["ev"]["ref_ratio_log_7d"] for o in others if np.isfinite(prelim[o]["ev"]["ref_ratio_log_7d"])]
            if vals:
                dev = v["ev"]["ref_ratio_log_7d"] - float(np.median(vals)); v["ev"]["ref_consistency_log"] = dev
                if not abs(dev) <= RULES["anchor_ref_consistency_log"]:
                    v["anc"].append(f"ratio to reference differs from {len(vals)} other {meta.at[s, 'net']} anchor(s) by {dev:+.2f} log")
            else:
                v["ev"]["ref_consistency_log"] = np.nan; v["note"] = "no other same-vendor anchor: consistency not verifiable"
        vendor_has_anchor = {}
        for s, v in prelim.items():
            if not v["anc"] and not v["lvl"]:
                vendor_has_anchor[meta.at[s, "net"]] = True
        for s, v in prelim.items():
            if not v["anc"] and not v["lvl"]:
                cls = "anchor_eligible"; reasons = ["passes health, peer-ratio, reference-pair, timing and consistency checks"] + ([v["note"]] if "note" in v else [])
            elif not v["lvl"]:
                cls = "spatial_eligible"; reasons = ["health ok; local deviation stable"] + [f"not anchor: {x}" for x in v["anc"]]
            else:
                cls = "transfer_eligible"; reasons = ["health ok"] + [f"not spatial/anchor: {x}" for x in v["lvl"]]
            if cls != "anchor_eligible" and not vendor_has_anchor.get(meta.at[s, "net"]):
                reasons = [f"no anchor-eligible {meta.at[s, 'net']} sensor today: no physical calibration path"] + reasons; cls = "observation_only"
            rows.append({"day": d, "sensor_id": s, "class": cls, "reasons": reasons, "evidence": v["ev"], "window": win})
        for r in cpcb_ids:
            if r == exclude_ref: continue
            n = cp_prev_day_ok.at[d, r] if cp_prev_day_ok is not None else np.nan
            cls = "reference_anchor" if n >= RULES["ref_min_ok_hours_prev_day"] else "insufficient_evidence"
            rows.append({"day": d, "sensor_id": r, "class": cls, "reasons": [f"CPCB; {int(n) if np.isfinite(n) else 0} QA-ok hours on D-1"],
                         "evidence": {"ok_hours_prev_day": n}, "window": win})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------------ network gain
def per_anchor_medians(LRH, d, anchors):
    w = LRH.loc[(LRH.index >= d - pd.Timedelta(hours=WIN_H)) & (LRH.index < d), [a for a in anchors if a in LRH.columns]]
    return w


def huber(x, k=1.345, it=50):
    x = np.asarray(x, float); mu = np.median(x); s = 1.4826 * np.median(np.abs(x - mu))
    if not np.isfinite(s) or s < 1e-6: return float(mu)
    for _ in range(it):
        r = (x - mu) / s; w = np.where(np.abs(r) <= k, 1.0, k / np.abs(r)); mu = float((w * x).sum() / w.sum())
    return mu


def trimmed(x, frac=0.2):
    x = np.sort(np.asarray(x, float)); k = int(np.floor(frac * len(x)))
    return float(x[k:len(x) - k].mean()) if len(x) - 2 * k > 0 else float(np.median(x))


def network_gain(LRH, d, anchors, method, weights=None):
    """log network gain for vendor on day d from pairs available before d. Returns (log gain or nan, n_pairs, n_anchors)."""
    w = per_anchor_medians(LRH, d, anchors)
    n = int(w.notna().sum().sum())
    if n < RULES["gain_min_pairs"] or w.shape[1] == 0: return np.nan, n, 0
    meds = w.median()[w.notna().sum() >= 12].dropna()
    if method == "pooled_median": return float(np.nanmedian(w.to_numpy())), n, int(len(meds))
    if len(meds) == 0: return np.nan, n, 0
    if method == "median_of_anchors": return float(meds.median()), n, len(meds)
    if method == "huber": return huber(meds.values), n, len(meds)
    if method == "trimmed_mean": return trimmed(meds.values), n, len(meds)
    if method == "reliability_weighted":
        ww = np.array([weights.get(a, 0.0) for a in meds.index]);
        if ww.sum() <= 0: return np.nan, n, 0
        return float((ww * meds.values).sum() / ww.sum()), n, len(meds)
    raise ValueError(method)


def reliability_weight(H, Rf, d, a):
    """Continuous weight from health evidence (NOT a probability; no hard gate). 0..1."""
    get = lambda E, k: (float(E[k].at[d, a]) if a in E[k].columns and np.isfinite(E[k].at[d, a]) else np.nan)
    okf = min(1.0, (get(H, "ok_hours_7d") or 0) / WIN_H) if np.isfinite(get(H, "ok_hours_7d")) else 0.0
    pr = get(H, "peer_ratio_log_7d"); wp = float(np.exp(-0.5 * (pr / 0.28) ** 2)) if np.isfinite(pr) else 0.0
    fz = get(H, "frozen_hours_7d"); wf = max(0.0, 1 - (fz if np.isfinite(fz) else 0) / 48)
    sp = get(H, "spike_share_7d"); ws = max(0.0, 1 - 5 * (sp if np.isfinite(sp) else 0))
    bl = get(Rf, "timing_best_lag_h"); wt = 1.0 if bl in (0, 1) else 0.5
    lvl = (get(H, "bias_alarm_hours_7d") or 0) + 24 * (get(H, "drift_alarm_days_7d") or 0) + (get(H, "gaincp_alarm_hours_7d") or 0)
    wl = 1.0 / (1 + (lvl if np.isfinite(lvl) else 0) / 24)
    return okf * wp * wf * ws * wt * wl
