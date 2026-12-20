"""Gate 5 / Task 2 -- extended synthetic drift experiments (in-memory injection; snapshot read-only).

    aq-venv/bin/python -W ignore h2_drift.py

Grid: rate {0.25,0.5,1,2,4 %/day} x {multiplicative, additive} x {linear, accelerating} x onset {2026-10-15, 2026-11-08}
x prevalence {1 sensor, 10 %, 30 % of Aurassure}. Detectors: (a) raw-vs-consensus residual drift (C6 params),
(b) Kalman gain-trajectory monitor, (c) reference-discrepancy monitor (paired sensors, low-cost t <-> CPCB t+1),
(d) combined (any). Lag 0 as sensitivity for (b),(c).
"""
import json, os, time
import numpy as np
import pandas as pd
import h_common as H
from h_common import D
import h_detectors as HD

T0 = time.time()
def log(*a): print(f"[{time.time()-T0:6.0f}s]", *a, flush=True)

W = H.load_all()
X0, OK, NET, P, meta, flags = W["X"], W["ok"], W["net"], W["CPCB"], W["meta"], W["flags"]
IDX = X0.index
AUR = W["AUR"]
PAR = H.c6_params()
DRIFT = PAR["drift"]
END = pd.Timestamp("2026-11-30 23:00", tz="UTC")

CAL_START = H.CAL_START
PAIRED = [s for s in AUR if meta.loc[s, "ref_km"] <= 2.5 and flags.loc[s, "bad"] < 0.10
          and (X0[s].where(OK[s]).loc[CAL_START:].notna() & P[meta.loc[s, "ref"]].loc[CAL_START:].notna()).sum() >= 600]
cov = X0[AUR].where(OK[AUR]).loc["2026-10-01":].notna().mean()
ELIG = sorted([s for s in AUR if cov[s] >= 0.5 and flags.loc[s, "bad"] < 0.15])
for s in PAIRED:
    assert s in ELIG, s
log("paired", PAIRED, "eligible aurassure", len(ELIG), "of", len(AUR))

XA, OKA, NETA = X0[AUR], OK[AUR], NET[AUR]
C0 = D.consensus_leave_out(XA, OKA, NETA)
A0, _ = D.detect_drift(D.residual(XA, C0), C=C0, **DRIFT)
OBS = XA.notna().groupby(IDX.floor("D")).sum() >= 12
log("baseline consensus done")


def kal_and_roll(x, y):
    kp, kst = D.kalman_calibration(x, y)
    rp, _ = D.rolling_calibration(x, y)
    g = np.log(kst.gain.groupby(kst.index.floor("D")).last().clip(lower=1e-3))
    return kp, rp, g


CLEAN = {}
for lag in (1, 0):
    GK, GD, PK, PR, Y = {}, {}, {}, {}, {}
    for s in PAIRED:
        y = HD.ref_aligned(P[meta.loc[s, "ref"]], lag).loc[CAL_START:]
        x = X0[s].where(OK[s]).loc[CAL_START:]
        PK[s], PR[s], GK[s] = kal_and_roll(x, y)
        GD[s] = HD.reference_discrepancy_daily(x, y)
        Y[s] = y
    GK, GD = pd.DataFrame(GK), pd.DataFrame(GD)
    _, chk = D.parameter_trajectory_monitor(GK, thr=99, ref_lo_d=21, ref_hi_d=7)
    _, chd = HD.reference_discrepancy_monitor(GD, thr=99)
    tk, tkr, tkn = HD.tune_daily(chk); td, tdr, tdn = HD.tune_daily(chd)
    CLEAN[lag] = dict(GK=GK, GD=GD, PK=PK, PR=PR, Y=Y, thr_k=tk, thr_d=td,
                      tuning={"kalman_gain_monitor": {"thr_log": tk, "clean_rate": round(tkr, 4), "sensor_days": tkn},
                              "reference_discrepancy": {"thr_log": td, "clean_rate": round(tdr, 4), "sensor_days": tdn}})
    log("lag", lag, CLEAN[lag]["tuning"])

RATES = [0.0025, 0.005, 0.01, 0.02, 0.04]
KINDS = ["multiplicative", "additive"]
SHAPES = ["linear", "accelerating"]
ONSETS = ["2026-10-15", "2026-11-08"]
rng = np.random.default_rng(H.SEED)
n10, n30 = max(1, round(0.10 * len(AUR))), round(0.30 * len(AUR))
others = [s for s in ELIG if s not in PAIRED]
TARGETS = {"1_sensor": [[s] for s in PAIRED]}
TARGETS["10pct"] = [[PAIRED[i]] + list(rng.choice(others, n10 - 1, replace=False)) for i in (0, 2, 4)]
TARGETS["30pct"] = [[PAIRED[i], PAIRED[i + 1]] + list(rng.choice(others, n30 - 2, replace=False)) for i in (0, 2, 4)]
log("prevalence sizes", {k: len(v[0]) for k, v in TARGETS.items()}, "vendor size", len(AUR))


def excess(days, r, shape):
    d = np.clip(days, 0, None)
    e = r * d if shape == "linear" else r * d ** 2 / 14.0
    return np.where(days >= 0, e, 0.0)


def inject(X, targets, r, kind, shape, onset):
    X = X.copy()
    days = ((IDX - onset) / pd.Timedelta(days=1)).to_numpy()
    e = excess(days, r, shape)
    for s in targets:
        if kind == "multiplicative":
            X[s] = X[s] * (1 + e)
        else:
            B = float(X0[s].where(OK[s]).loc[onset - pd.Timedelta(days=14):onset - pd.Timedelta(hours=1)].median())
            X[s] = X[s] + e * B
    return X


def first_after(series_bool, onset, avail_shift, base=None):
    """Days from onset to the first alarm. With base (the same detector on the unmodified data), only alarms that
    the unmodified data did NOT raise count (attributable detection)."""
    if base is not None:
        series_bool = series_bool & ~base.reindex(series_bool.index).fillna(False).astype(bool)
    z = series_bool[series_bool.index >= onset.floor("D")]
    z = z[z]
    for t in z.index:
        ta = t + avail_shift
        if ta >= onset:
            return round(float((ta - onset) / pd.Timedelta(days=1)), 2)
    return None


def day_rate(Ad, cols, d0, d1, obs=None):
    if not cols:
        return None, 0
    M = Ad[cols].loc[d0:d1]
    if obs is not None:
        O = obs[cols].loc[d0:d1]; M = M & O; n = int(O.to_numpy().sum())
    else:
        n = int(M.notna().to_numpy().sum())
    return (float(M.to_numpy().sum()) / n if n else None), n


rows, unch = [], []
A0d = A0.groupby(A0.index.floor("D")).any()
base_k = {lag: D.parameter_trajectory_monitor(CLEAN[lag]["GK"], thr=CLEAN[lag]["thr_k"], ref_lo_d=21, ref_hi_d=7)[0] for lag in (1, 0)}
base_d = {lag: HD.reference_discrepancy_monitor(CLEAN[lag]["GD"], thr=CLEAN[lag]["thr_d"])[0] for lag in (1, 0)}
for prev, tsets in TARGETS.items():
    for rep, targets in enumerate(tsets):
        for on in ONSETS:
            onset = pd.Timestamp(on, tz="UTC")
            d0, d1 = onset.floor("D"), END.floor("D")
            for kind in KINDS:
                for shape in SHAPES:
                    for r in RATES:
                        Xr = inject(XA, targets, r, kind, shape, onset)
                        C = D.consensus_leave_out(Xr, OKA, NETA)
                        Aa, _ = D.detect_drift(D.residual(Xr, C), C=C, **DRIFT)
                        Aad = Aa.groupby(Aa.index.floor("D")).any()
                        ptg = [s for s in targets if s in PAIRED]
                        lags = (1, 0) if (prev == "1_sensor" and kind == "multiplicative" and shape == "linear") else (1,)
                        mon = {}
                        for lag in lags:
                            cl = CLEAN[lag]; GK, GD = cl["GK"].copy(), cl["GD"].copy(); calib = {}
                            for s in ptg:
                                x = Xr[s].where(OK[s]).loc[CAL_START:]
                                kp, rp, g = kal_and_roll(x, cl["Y"][s])
                                GK[s] = g; GD[s] = HD.reference_discrepancy_daily(x, cl["Y"][s]); calib[s] = (kp, rp, x)
                            ak, _ = D.parameter_trajectory_monitor(GK, thr=cl["thr_k"], ref_lo_d=21, ref_hi_d=7)
                            ad, _ = HD.reference_discrepancy_monitor(GD, thr=cl["thr_d"])
                            mon[lag] = (ak.fillna(False).astype(bool), ad.fillna(False).astype(bool), calib)
                        ak, ad, calib = mon[1]
                        for s in targets:
                            row = {"prevalence": prev, "rep": rep, "n_targets": len(targets), "onset": on, "kind": kind, "shape": shape,
                                   "rate_pct_day": r * 100, "sensor": s, "paired": s in PAIRED,
                                   "window_days": int((d1 - d0).days + 1)}
                            row["ttd_a"] = first_after(Aa[s], onset, pd.Timedelta(0))
                            row["ttd_a_attr"] = first_after(Aa[s], onset, pd.Timedelta(0), A0[s])
                            if s in PAIRED:
                                row["ttd_b"] = first_after(ak[s], onset, pd.Timedelta(days=1))
                                row["ttd_c"] = first_after(ad[s], onset, pd.Timedelta(days=1))
                                row["ttd_b_attr"] = first_after(ak[s], onset, pd.Timedelta(days=1), base_k[1][s])
                                row["ttd_c_attr"] = first_after(ad[s], onset, pd.Timedelta(days=1), base_d[1][s])
                                if 0 in mon:
                                    row["ttd_b_lag0"] = first_after(mon[0][0][s], onset, pd.Timedelta(days=1))
                                    row["ttd_c_lag0"] = first_after(mon[0][1][s], onset, pd.Timedelta(days=1))
                                    row["ttd_b_lag0_attr"] = first_after(mon[0][0][s], onset, pd.Timedelta(days=1), base_k[0][s])
                                    row["ttd_c_lag0_attr"] = first_after(mon[0][1][s], onset, pd.Timedelta(days=1), base_d[0][s])
                                tt = [v for v in (row["ttd_a"], row["ttd_b"], row["ttd_c"]) if v is not None]
                                row["ttd_d"] = min(tt) if tt else None
                                tt = [v for v in (row["ttd_a_attr"], row["ttd_b_attr"], row["ttd_c_attr"]) if v is not None]
                                row["ttd_d_attr"] = min(tt) if tt else None
                                kp, rp, x = calib[s]; cl = CLEAN[1]; y = cl["Y"][s]
                                xc = X0[s].where(OK[s]).loc[CAL_START:]
                                w = (xc.index >= onset) & (xc > 5).to_numpy() & xc.notna().to_numpy()
                                row["injected_excess_pct"] = round(100 * float((x[w] / xc[w] - 1).median()), 2)
                                last = w & (xc.index >= END - pd.Timedelta(days=7))
                                row["injected_excess_last7d_pct"] = round(100 * float((x[last] / xc[last] - 1).median()), 2)
                                for nm, pd_, pc in (("kalman", kp, cl["PK"][s]), ("rolling7d", rp, cl["PR"][s])):
                                    m = w & (pc > 5).to_numpy() & pc.notna().to_numpy() & pd_.notna().to_numpy()
                                    ml = m & last
                                    row[f"visible_{nm}_pct"] = round(100 * float((pd_[m] / pc[m] - 1).median()), 2) if m.any() else None
                                    row[f"visible_{nm}_last7d_pct"] = round(100 * float((pd_[ml] / pc[ml] - 1).median()), 2) if ml.any() else None
                                    my = m & y.notna().to_numpy()
                                    row[f"bias_change_vs_cpcb_{nm}_ugm3"] = round(float((pd_[my] - y[my]).mean() - (pc[my] - y[my]).mean()), 2) if my.any() else None
                            rows.append(row)
                        # unchanged sensors in the same run (clean windows: onset..30 Nov)
                        nt = [s for s in ELIG if s not in targets]
                        ra, na = day_rate(Aad, nt, d0, d1, OBS)
                        ra0, _ = day_rate(A0d, nt, d0, d1, OBS)
                        ntp = [s for s in PAIRED if s not in targets]
                        rb, nb = day_rate(ak, ntp, d0, d1); rb0, _ = day_rate(base_k[1].fillna(False).astype(bool), ntp, d0, d1)
                        rc, nc = day_rate(ad, ntp, d0, d1); rc0, _ = day_rate(base_d[1].fillna(False).astype(bool), ntp, d0, d1)
                        comb = (Aad[ntp].reindex(ak.index).fillna(False) | ak[ntp] | ad[ntp]) if ntp else None
                        comb0 = (A0d[ntp].reindex(ak.index).fillna(False) | base_k[1][ntp].fillna(False).astype(bool) | base_d[1][ntp].fillna(False).astype(bool)) if ntp else None
                        rd, nd = day_rate(comb, ntp, d0, d1) if ntp else (None, 0)
                        rd0, _ = day_rate(comb0, ntp, d0, d1) if ntp else (None, 0)
                        unch.append({"prevalence": prev, "rep": rep, "onset": on, "kind": kind, "shape": shape, "rate_pct_day": r * 100,
                                     "a_rate": ra, "a_rate_unmodified": ra0, "a_sensor_days": na,
                                     "b_rate": rb, "b_rate_unmodified": rb0, "c_rate": rc, "c_rate_unmodified": rc0, "bc_sensor_days": nb,
                                     "d_rate_paired": rd, "d_rate_paired_unmodified": rd0})
                log("done", prev, rep, on)

df = pd.DataFrame(rows); du = pd.DataFrame(unch)
df.to_csv(os.path.join(H.HERE, "h2_drift_per_target.csv"), index=False)
du.to_csv(os.path.join(H.HERE, "h2_drift_unchanged.csv"), index=False)
json.dump({"paired": PAIRED, "eligible": ELIG, "targets": TARGETS, "tuning": {str(k): v["tuning"] for k, v in CLEAN.items()},
           "vendor_size": len(AUR)}, open(os.path.join(H.HERE, "h2_drift_setup.json"), "w"), indent=1)
log("written", len(df), len(du))
