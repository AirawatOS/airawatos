"""C3 dynamic sensor calibration + C4 reference availability / calibration frequency / transferability (Gate 4).
Inverse response: estimate the reference (CPCB) PM2.5 from a low-cost sensor's reported PM2.5 (+ RH, T).
Out-of-sample only: hour t is predicted from data strictly before t (daily refits use days before d); a reference value
updates a model only AFTER it has been scored. Two sources kept separate (never pooled within a pair):
  G = registry (live API, UTC start-labelled hours) — Aurassure + early Airveda;
  R = iDSS research export (IST end-labelled hours) — Airveda incl. November (registry lacks it).
Usage: python run_c3c4.py"""
import hashlib, json
import numpy as np, pandas as pd

SNAP = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v2-post-recovery-20261220"; OUT = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/gate4/c3c4_calibration"
SEED = 11; rng = np.random.default_rng(SEED)
G2 = pd.read_parquet(f"{SNAP}/G2_sensor_hour.parquet"); S = pd.read_parquet(f"{SNAP}/sensors.parquet")
RR = pd.read_parquet(f"{SNAP}/research_readings_ist.parquet"); sha = {l.split()[1]: l.split()[0] for l in open(f"{SNAP}/SHA256SUMS")}
G1 = pd.read_parquet(f"{SNAP}/G1_context.parquet"); ctx = G1.groupby("hour_utc")[["atm_rh2m_pct", "atm_t2m_c", "atm_pblh_m"]].mean()
NEAR = S[(~S.reference_grade) & (S.nearest_ref_km < 2.5) & S.network.isin(["airveda", "aurassure"])]
short = lambda r: r.replace("idss-caaqms_", "").replace("_kanpur_uppcb", "")


def pairs(src, sensor, ref):
    if src == "G":
        a = G2[(G2.sensor_id == sensor) & (G2.qa_pm25 == "ok")].set_index("hour_utc")[["y_pm25", "sen_humidity_pct", "sen_temperature_c"]].rename(columns={"y_pm25": "x"})
        c = G2[(G2.sensor_id == ref) & (G2.qa_pm25 == "ok")].set_index("hour_utc")[["y_pm25", "y_pm10"]].rename(columns={"y_pm25": "y", "y_pm10": "y10"})
        z = a.join(c, how="inner").join(ctx)
        z["rh"] = z.sen_humidity_pct.where(z.sen_humidity_pct.between(1, 97.5)).fillna(z.atm_rh2m_pct)
        z["t"] = z.sen_temperature_c.where(z.sen_temperature_c.between(-5, 55)).fillna(z.atm_t2m_c)
    else:
        a = RR[(RR.sensor_id == sensor) & RR.pm25.between(0.5, 999)].set_index("obs_window_start").pm25.rename("x")
        c = RR[(RR.sensor_id == ref) & RR.pm25.between(0.5, 999)].set_index("obs_window_start").pm25.rename("y")
        z = pd.concat([a, c], axis=1, join="inner"); e = ctx.copy(); e.index = e.index + pd.Timedelta(minutes=30)
        z = z.join(e); z["rh"] = z.atm_rh2m_pct; z["t"] = z.atm_t2m_c; z["y10"] = np.nan
    z = z.dropna(subset=["x", "y", "rh", "t"]).sort_index(); z = z[(z.x > 0.5) & (z.y > 0.5)]
    z["day"] = z.index.floor("D"); return z


def design(z, kind):
    o = np.ones(len(z)); x = z.x.values; rh = np.clip(z.rh.values, 1, 97)
    if kind == "gain": return x[:, None]
    if kind == "linear": return np.column_stack([o, x])
    if kind == "rh": return np.column_stack([o, x, x * rh / (100 - rh)])
    if kind == "temp": return np.column_stack([o, x, x * z.t.values])
    if kind == "rh_temp": return np.column_stack([o, x, x * rh / (100 - rh), x * z.t.values])
    if kind == "power": return np.column_stack([o, np.log(x)])           # log y = a + b log x  (nonlinear response)
    raise ValueError(kind)


def target(z, kind): return np.log(z.y.values) if kind == "power" else z.y.values
def back(p, kind): return np.exp(p) if kind == "power" else p


def wls(X, y, w=None):
    w = np.ones(len(y)) if w is None else np.asarray(w, float); W = np.sqrt(w)[:, None]
    return np.linalg.lstsq(X * W, y * W[:, 0], rcond=None)[0]


def daily_refit(z, kind, mode, warm_days=7, window=None, half_life=None, avail=None):
    """avail: boolean mask of hours whose reference value may be used for fitting (C4 scenarios). None = all."""
    days = sorted(z.day.unique()); n = len(z); P = np.full(n, np.nan); LO = P.copy(); HI = P.copy(); traj = []
    A = np.ones(n, bool) if avail is None else avail
    first = days[min(warm_days, len(days) - 1)]
    for d in days[warm_days:]:
        m = (z.day < d).values & A
        if mode == "static": m = (z.day < first).values & A
        if mode == "rolling": m &= (z.day >= d - pd.Timedelta(days=window)).values
        if mode == "last_block":                         # only the most recent 24 reference hours (one block, or 24 sparse values)
            idx = np.flatnonzero(m); m = np.zeros(n, bool); m[idx[-24:]] = True
            if len(idx) < 12: continue
        elif m.sum() < 24: continue
        past = z[m]; w = None
        if mode == "ewm": w = 0.5 ** (((d - past.index).total_seconds() / 86400) / half_life)
        X = design(past, kind); b = wls(X, target(past, kind), w); res = target(past, kind) - X @ b; q = np.quantile(res, [0.1, 0.9])
        idx = np.flatnonzero((z.day == d).values); f = design(z.iloc[idx], kind) @ b
        P[idx] = back(f, kind); LO[idx] = back(f + q[0], kind); HI[idx] = back(f + q[1], kind)
        traj.append((d, b.tolist()))
    return P, LO, HI, traj


def kalman(z, avail=None, q_gain=1e-4, q_off=1.0, r_scale=0.15, warm=48, log=False):
    """Random-walk [offset, gain]; predict y_t from state at t−1, score, then update only if reference available."""
    x = np.log(z.x.values) if log else z.x.values; y = np.log(z.y.values) if log else z.y.values
    A = np.ones(len(z), bool) if avail is None else avail
    wi = np.flatnonzero(A)[:warm]
    if len(wi) < 24: return [np.full(len(z), np.nan)] * 3 + [None]
    b0 = wls(np.column_stack([np.ones(len(wi)), x[wi]]), y[wi]); s = b0.astype(float)
    P = np.diag([1e-2, 1e-3]) if log else np.diag([100.0, 0.05]); Q = np.diag([q_off * 1e-4, q_gain * 0.5]) if log else np.diag([q_off, q_gain])
    pred = np.full(len(z), np.nan); var = pred.copy(); started = False; gains = np.full(len(z), np.nan); last_y = y[wi[-1]]
    for i in range(len(z)):
        P = P + Q; h = np.array([1.0, x[i]]); yhat = h @ s
        R = (0.25 ** 2) if log else (r_scale * max(last_y, 5)) ** 2; S_ = h @ P @ h + R
        if i > wi[-1]: pred[i] = yhat; var[i] = S_
        gains[i] = s[1]
        if A[i]:
            K = P @ h / S_; s = s + K * (y[i] - yhat); P = P - np.outer(K, h) @ P; last_y = y[i]
    sd = np.sqrt(var); lo, hi = pred - 1.2816 * sd, pred + 1.2816 * sd
    if log: pred, lo, hi = np.exp(pred), np.exp(lo), np.exp(hi)
    return pred, lo, hi, gains


def cp_calibration(z, h=3.0, k=0.05, min_days=2):
    """Change-point-based: keep a linear fit until a two-sided CUSUM on the daily residual log-ratio alarms, then refit
    on data since the change (min 2 days; until then use the last 2 days)."""
    days = sorted(z.day.unique()); P = np.full(len(z), np.nan); since = days[0]; b = None; cpos = cneg = 0.0; sd = None; alarms = []
    for i, d in enumerate(days[7:], 7):
        past = z[(z.day < d) & (z.day >= since)]
        if len(past) < 24: past = z[(z.day < d) & (z.day >= d - pd.Timedelta(days=min_days))]
        if b is None or len(past) >= 24: b = wls(design(past, "linear"), past.y.values)
        idx = np.flatnonzero((z.day == d).values); P[idx] = design(z.iloc[idx], "linear") @ b
        r = np.log(np.clip(P[idx], 1, None) / z.y.values[idx]); dm = float(np.median(r))  # scored, then used to monitor
        if sd is None: sd = 0.15
        cpos = max(0, cpos + dm / sd - k); cneg = max(0, cneg - dm / sd - k)
        if cpos > h or cneg > h: alarms.append(str(pd.Timestamp(d).date())); since = d; cpos = cneg = 0.0
    return P, alarms


def M(y, p, lo=None, hi=None):
    y, p = np.asarray(y, float), np.asarray(p, float); m = np.isfinite(p) & np.isfinite(y); e = p[m] - y[m]
    if not m.any(): return {"n": 0}
    o = {"n": int(m.sum()), "mae": round(float(np.abs(e).mean()), 2), "bias": round(float(e.mean()), 2), "rmse": round(float(np.sqrt((e ** 2).mean())), 2)}
    if lo is not None:
        lo, hi = np.asarray(lo, float)[m], np.asarray(hi, float)[m]; o["cov80"] = round(float(((y[m] >= lo) & (y[m] <= hi)).mean()), 3)
    return o


def stability(z, p):
    e = pd.Series(p - z.y.values, index=z.index).dropna()
    if e.empty: return None
    db = e.groupby(e.index.floor("D")).mean(); wk = e.abs().groupby(e.index.floor("7D")).mean()
    return {"daily_bias_sd": round(float(db.std()), 2), "worst_week_mae": round(float(wk.max()), 2), "best_week_mae": round(float(wk.min()), 2)}


# ---------------- pairs ----------------
PAIRS = []
for _, r in NEAR.iterrows():
    for src in ("G", "R"):
        z = pairs(src, r.sensor_id, r.nearest_ref)
        if len(z) >= 24 * 10: PAIRS.append(dict(src=src, sensor=r.sensor_id, net=r.network, ref=r.nearest_ref, km=float(r.nearest_ref_km), coloc=r.colocation_group if isinstance(r.colocation_group, str) else None, z=z))
print("pairs", [(p["src"], p["sensor"][5:], p["net"][:4], short(p["ref"])[:6], round(p["km"], 2), len(p["z"])) for p in PAIRS])

# ---------------- C3: method comparison ----------------
METHODS = {
    "static_gain": dict(kind="gain", mode="static"), "static_linear": dict(kind="linear", mode="static"),
    "rolling7_linear": dict(kind="linear", mode="rolling", window=7), "rolling14_linear": dict(kind="linear", mode="rolling", window=14),
    "ewm3_linear": dict(kind="linear", mode="ewm", half_life=3), "ewm7_linear": dict(kind="linear", mode="ewm", half_life=7),
    "rolling14_rh": dict(kind="rh", mode="rolling", window=14), "rolling14_temp": dict(kind="temp", mode="rolling", window=14),
    "rolling14_rh_temp": dict(kind="rh_temp", mode="rolling", window=14), "static_power": dict(kind="power", mode="static"),
    "rolling14_power": dict(kind="power", mode="rolling", window=14), "rolling7_gain": dict(kind="gain", mode="rolling", window=7),
}
C3 = {"pairs": []}; pooled = {}
for p in PAIRS:
    z = p["z"]; out = {}
    for name, kw in METHODS.items(): P_, LO, HI, _ = daily_refit(z, **kw); out[name] = (P_, LO, HI)
    out["kalman_linear"] = kalman(z)[:3]; out["kalman_log"] = kalman(z, log=True)[:3]
    cpP, alarms = cp_calibration(z); out["changepoint_linear"] = (cpP, None, None)
    common = np.all([np.isfinite(v[0]) for v in out.values()], axis=0)
    rec = {k: p[k] for k in ("src", "sensor", "net", "ref", "km", "coloc")} | {"hours": len(z), "common_rows": int(common.sum()),
           "period": [str(z.index.min()), str(z.index.max())], "cp_alarms": alarms,
           "raw": M(z.y.values[common], z.x.values[common]), "methods": {}}
    for k, (P_, LO, HI) in out.items():
        rec["methods"][k] = M(z.y.values[common], P_[common], None if LO is None else LO[common], None if HI is None else HI[common]) | {"stability": stability(z[common], P_[common])}
        pooled.setdefault(k, []).append(np.abs(P_[common] - z.y.values[common]))
    C3["pairs"].append(rec)
C3["summary_median_mae_across_pairs"] = {k: round(float(np.median([r["methods"][k]["mae"] for r in C3["pairs"]])), 2) for k in out}
C3["summary_pooled_mae"] = {k: round(float(np.concatenate(v).mean()), 2) for k, v in pooled.items()}
C3["summary_rank_wins"] = {k: int(sum(min(r["methods"], key=lambda m: r["methods"][m]["mae"]) == k for r in C3["pairs"])) for k in out}
C3["summary_cov80_median"] = {k: (round(float(np.median([r["methods"][k]["cov80"] for r in C3["pairs"] if "cov80" in r["methods"][k]])), 3)) for k in out if "cov80" in C3["pairs"][0]["methods"][k]}

# ---------------- C3: the November step — candidate explanations ----------------
STEP = pd.Timestamp("2026-11-03", tz="UTC"); pre = (STEP - pd.Timedelta(days=10), STEP); post = (STEP, STEP + pd.Timedelta(days=10))
def win(df, w): return df[(df.index >= w[0]) & (df.index < w[1])]
inv = []
for p in [q for q in PAIRS if q["z"].index.min() < pre[0] + pd.Timedelta(days=3) and q["z"].index.max() > post[1] - pd.Timedelta(days=3)]:
    z = p["z"]; a, b = win(z, pre), win(z, post)
    lr = lambda d: float(np.median(np.log(d.x / d.y)))
    # nonlinear concentration response fitted on PRE only, applied to POST: is the post residual still shifted?
    bp = wls(design(a, "power"), np.log(a.y.values)); res_post = np.log(b.y.values) - design(b, "power") @ bp; res_pre = np.log(a.y.values) - design(a, "power") @ bp
    # environment (RH, T) + level, fitted pre, applied post
    Xe = lambda d: np.column_stack([np.ones(len(d)), np.log(d.x), d.rh, d.t]); be = wls(Xe(a), np.log(a.y.values)); re_post = np.log(b.y.values) - Xe(b) @ be
    # same concentration band only (overlap of pre and post reference levels)
    lo_, hi_ = np.percentile(a.y, 25), np.percentile(a.y, 75); band = lambda d: d[(d.y >= lo_) & (d.y <= hi_)]
    # hour of the step for this pair (max-likelihood single change point on hourly log ratio, ±5 days)
    zz = z[(z.index >= STEP - pd.Timedelta(days=5)) & (z.index < STEP + pd.Timedelta(days=5))]; v = np.log(zz.x / zz.y).values
    k = int(np.argmin([((v[:i] - v[:i].mean()) ** 2).sum() + ((v[i:] - v[i:].mean()) ** 2).sum() for i in range(24, len(v) - 24)])) + 24 if len(v) > 60 else None
    inv.append({"src": p["src"], "sensor": p["sensor"], "net": p["net"], "ref": short(p["ref"]), "km": round(p["km"], 2),
                "ratio_pre": round(float(np.exp(lr(a))), 2), "ratio_post": round(float(np.exp(lr(b))), 2),
                "ref_median_pre": round(float(a.y.median()), 1), "ref_median_post": round(float(b.y.median()), 1),
                "ratio_same_band_pre": round(float(np.exp(lr(band(a)))), 2) if len(band(a)) > 24 else None,
                "ratio_same_band_post": round(float(np.exp(lr(band(b)))), 2) if len(band(b)) > 24 else None, "same_band_n_post": int(len(band(b))),
                "power_fit_pre_b": round(float(bp[1]), 3), "power_residual_shift_post_vs_pre": round(float(np.median(res_post) - np.median(res_pre)), 3),
                "env_model_residual_shift_post": round(float(np.median(re_post)), 3),
                "rh_pre": round(float(a.rh.mean()), 1), "rh_post": round(float(b.rh.mean()), 1), "t_pre": round(float(a.t.mean()), 1), "t_post": round(float(b.t.mean()), 1),
                "step_hour_utc": str(zz.index[k]) if k else None})
# reference behaviour across the step
ref_ok = G2[(G2.sen_network == "caaqms") & (G2.qa_pm25 == "ok")].set_index("hour_utc")
refb = {}
for rid, g in ref_ok.groupby("sensor_id"):
    a, b = win(g, pre), win(g, post)
    refb[short(rid)] = {"pm25_pm10_pre": round(float((a.y_pm25 / a.y_pm10).median()), 3), "pm25_pm10_post": round(float((b.y_pm25 / b.y_pm10).median()), 3),
                        "cpcb_over_cams_pre": round(float((a.y_pm25 / a.reg_cams_pm25).median()), 2), "cpcb_over_cams_post": round(float((b.y_pm25 / b.reg_cams_pm25).median()), 2),
                        "pm25_median_pre": round(float(a.y_pm25.median()), 1), "pm25_median_post": round(float(b.y_pm25.median()), 1)}
piv = ref_ok.reset_index().pivot_table(index="hour_utc", columns="sensor_id", values="y_pm25")
spread = lambda w: round(float((np.log(win(piv, w)).std(axis=1)).median()), 3)
lcnet = G2[(G2.qa_pm25 == "ok") & G2.sen_network.isin(["aurassure", "airveda"])].groupby(["hour_utc", "sen_network"]).y_pm25.median().unstack()
camsh = G2.groupby("hour_utc").reg_cams_pm25.first()
net_vs_cams = {n: {"pre": round(float(np.median(win(lcnet[n] / camsh, pre).dropna())), 2) if n in lcnet else None,
                   "post": round(float(np.median(win(lcnet[n] / camsh, post).dropna())), 2) if n in lcnet and win(lcnet[n], post).notna().any() else None} for n in ("aurassure", "airveda")}
C3["november_step"] = {"window_days": 10, "pairs": inv, "reference_stations": refb, "cpcb_interstation_log_sd": {"pre": spread(pre), "post": spread(post)},
                       "lowcost_network_over_cams": net_vs_cams}

# ---------------- C4: reference availability scenarios ----------------
def avail_mask(z, scen):
    d0 = z.day.min(); dd = ((z.day - d0).dt.days).values; hrs = ((z.index - z.index.min()).total_seconds() // 3600).astype(int).values
    if scen == "hourly": return np.ones(len(z), bool)
    if scen == "daily_1h": hh = z.index.floor("h").hour; return np.asarray(hh == 6)                          # one hourly reference value per day
    if scen.startswith("block_every_"):                                          # 24 h co-location every N days
        N = int(scen.split("_")[-1]); return (dd % N) == 0
    if scen == "intermittent": days = np.unique(dd); pick = set(rng.choice(days, size=max(2, len(days) // 5), replace=False)); return np.isin(dd, list(pick)) | (dd < 2)
    if scen == "initial_only": return dd < 7
    if scen == "outage_21d":                                                     # continuous, except 21 days spanning the Nov step
        o0 = (pd.Timestamp("2026-10-25", tz="UTC") - d0).days; return ~((dd >= o0) & (dd < o0 + 21))
    raise ValueError(scen)


SCEN = ["hourly", "daily_1h", "block_every_7", "block_every_14", "block_every_30", "intermittent", "initial_only", "outage_21d"]
C4 = {"scenarios": {}, "by_age": {}}
age_bins = [0, 1, 3, 7, 14, 30, 120]
MASKS = {}
for p in PAIRS:
    mk = {}
    for scen in SCEN:
        A = np.asarray(avail_mask(p["z"], scen), bool).copy(); A[:24] = True; mk[scen] = A   # every scenario starts with 1 day of co-location
    used = np.zeros(len(p["z"]), bool)
    for scen in SCEN:
        if scen != "hourly": used |= mk[scen]
    mk["_common_eval"] = ~used & (np.arange(len(p["z"])) >= 48)                   # hours no sparse scenario calibrated on
    MASKS[p["src"] + p["sensor"]] = mk
for scen in SCEN:
    rows = []; agg_age = {}
    for p in PAIRS:
        z = p["z"]; A = MASKS[p["src"] + p["sensor"]][scen]; CE = MASKS[p["src"] + p["sensor"]]["_common_eval"]
        kp, klo, khi, _ = kalman(z, avail=A); lb, llo, lhi, _ = daily_refit(z, "linear", "last_block", warm_days=1, avail=A)
        ev = CE & np.isfinite(kp) & np.isfinite(lb)                             # common population: same hours in every scenario
        if ev.sum() < 24: continue
        last = pd.Series(np.where(A, z.index.values.astype("datetime64[h]").astype(np.int64), np.nan)).ffill().values
        age = (z.index.values.astype("datetime64[h]").astype(np.int64) - last) / 24.0
        rows.append({"src": p["src"], "sensor": p["sensor"], "net": p["net"], "kalman": M(z.y.values[ev], kp[ev], klo[ev], khi[ev]), "last_block_linear": M(z.y.values[ev], lb[ev], llo[ev], lhi[ev]),
                     "raw": M(z.y.values[ev], z.x.values[ev]), "eval_hours": int(ev.sum()), "ref_hours_used": int(A.sum())})
        for lo_, hi_ in zip(age_bins, age_bins[1:]):
            m = ev & (age >= lo_) & (age < hi_)
            if m.sum():
                e = agg_age.setdefault(f"{lo_}-{hi_}d", {"abs_err": [], "rel_err": [], "inside": []})
                e["abs_err"].append(np.abs(kp[m] - z.y.values[m])); e["rel_err"].append(np.abs(kp[m] - z.y.values[m]) / z.y.values[m]); e["inside"].append((z.y.values[m] >= klo[m]) & (z.y.values[m] <= khi[m]))
    C4["scenarios"][scen] = {"pairs": rows, "median_mae_kalman": round(float(np.median([r["kalman"]["mae"] for r in rows])), 2) if rows else None,
                             "median_mae_last_block": round(float(np.median([r["last_block_linear"]["mae"] for r in rows])), 2) if rows else None,
                             "median_mae_raw": round(float(np.median([r["raw"]["mae"] for r in rows])), 2) if rows else None,
                             "median_cov80_kalman": round(float(np.median([r["kalman"]["cov80"] for r in rows])), 3) if rows else None,
                             "median_ref_hours_used": int(np.median([r["ref_hours_used"] for r in rows])) if rows else None}
    C4["by_age"][scen] = {k: {"n": int(sum(len(a) for a in v["abs_err"])), "mae": round(float(np.concatenate(v["abs_err"]).mean()), 1),
                              "median_rel_err": round(float(np.median(np.concatenate(v["rel_err"]))), 3), "cov80": round(float(np.concatenate(v["inside"]).mean()), 3)} for k, v in agg_age.items()}

# ---------------- C4: transferability (remote sensors, no own co-location) ----------------
def daily_gain_table(plist):
    """Per day: pooled rolling-14 linear fit across the given pairs, using only days before d."""
    Z = pd.concat([q["z"][["x", "y", "rh", "t", "day"]] for q in plist]) if plist else None
    if Z is None or Z.empty: return {}
    tab = {}
    for d in sorted(Z.day.unique()):
        past = Z[(Z.day < d) & (Z.day >= d - pd.Timedelta(days=14))]
        if len(past) >= 48: tab[d] = wls(design(past, "linear"), past.y.values)
    return tab


TR = []
for p in PAIRS:
    z = p["z"]; same_src = [q for q in PAIRS if q["src"] == p["src"] and q["sensor"] != p["sensor"]]
    donors = {"own_rolling14 (reference-assisted)": None,
              "leave_sensor_out (same vendor, other sensors)": [q for q in same_src if q["net"] == p["net"]],
              "leave_location_out (same vendor, other reference sites)": [q for q in same_src if q["net"] == p["net"] and q["ref"] != p["ref"]],
              "leave_network_out (other vendor)": [q for q in PAIRS if q["net"] != p["net"]]}
    rec = {"src": p["src"], "sensor": p["sensor"], "net": p["net"], "ref": short(p["ref"]), "methods": {}}
    preds = {}
    for name, dl in donors.items():
        if dl is None: preds[name] = daily_refit(z, "linear", "rolling", window=14)[0]; continue
        tab = daily_gain_table(dl); P_ = np.full(len(z), np.nan)
        for d, b in tab.items():
            idx = np.flatnonzero((z.day == d).values)
            if len(idx): P_[idx] = design(z.iloc[idx], "linear") @ b
        preds[name] = P_
    common = np.all([np.isfinite(v) for v in preds.values()], axis=0)
    if common.sum() < 24:
        common = np.isfinite(preds["own_rolling14 (reference-assisted)"]) & np.isfinite(preds["leave_network_out (other vendor)"])
    rec["common_rows"] = int(common.sum())
    for name, P_ in preds.items():
        rec["methods"][name] = M(z.y.values[common], P_[common]) if np.isfinite(P_[common]).all() and common.any() else {"n": 0, "note": "no donors"}
    rec["raw"] = M(z.y.values[common], z.x.values[common]); TR.append(rec)
C4["transferability"] = TR
C4["transferability_median_mae"] = {k: round(float(np.median([r["methods"][k]["mae"] for r in TR if r["methods"][k].get("n")])), 2) for k in TR[0]["methods"]}
C4["transferability_median_bias"] = {k: round(float(np.median([r["methods"][k]["bias"] for r in TR if r["methods"][k].get("n")])), 2) for k in TR[0]["methods"]}

R = {"question": "C3: which calibration form best tracks a low-cost sensor to the reference over time; what explains the 3-Nov step. C4: how often is a reference needed; does calibration transfer to sensors away from references",
     "dataset": {"path": SNAP, "G2_sha256": sha.get("G2_sensor_hour.parquet"), "research_sha256": sha.get("research_readings_ist.parquet")},
     "seed": SEED, "code_sha": hashlib.sha256(open(__file__, "rb").read()).hexdigest()[:12], "C3": C3, "C4": C4}
json.dump(R, open(f"{OUT}/c3c4_results.json", "w"), indent=1, default=str)
json.dump({"task_type": "regression", "objective": "sensor_calibration", "estimand": "reference_pm25_at_sensor_hour", "truth_set": "cpcb_reference_nearest",
           "availability": "operational (out-of-sample, reference values used only after being scored)", "models": list(out), "group_by": ["sensor", "src"],
           "dataset_refs": [{"id": "G2_sensor_hour.parquet", "sha256": "sha256:" + sha.get("G2_sensor_hour.parquet", "")}, {"id": "research_readings_ist.parquet", "sha256": "sha256:" + sha.get("research_readings_ist.parquet", "")}],
           "split": {"kind": "online/daily refit, prequential"}, "exclusion_policy": "QA ok both sides; sources never pooled within a pair",
           "code_version": "run_c3c4.py@" + R["code_sha"], "seed": SEED}, open(f"{OUT}/c3c4_config.json", "w"), indent=1)
print("C3 median MAE:", dict(sorted(C3["summary_median_mae_across_pairs"].items(), key=lambda kv: kv[1])))
print("C3 wins:", {k: v for k, v in C3["summary_rank_wins"].items() if v}); print("C3 cov80:", C3["summary_cov80_median"])
for r in C3["pairs"]: print(" ", r["src"], r["sensor"][5:], r["net"][:4], short(r["ref"])[:6], r["km"], "n", r["common_rows"], "raw", r["raw"]["mae"], "kal", r["methods"]["kalman_linear"]["mae"], "r14", r["methods"]["rolling14_linear"]["mae"], "pow", r["methods"]["rolling14_power"]["mae"], "alarms", r["cp_alarms"][:4])
print("STEP:"); [print("  ", x) for x in C3["november_step"]["pairs"]]; print("  refs", C3["november_step"]["reference_stations"]); print("  spread", C3["november_step"]["cpcb_interstation_log_sd"], "net/cams", C3["november_step"]["lowcost_network_over_cams"])
print("C4:"); [print("  ", s, {k: v for k, v in x.items() if k != "pairs"}) for s, x in C4["scenarios"].items()]
print("C4 age:"); [print("  ", s, x) for s, x in C4["by_age"].items()]
print("TRANSFER mae", C4["transferability_median_mae"], "bias", C4["transferability_median_bias"])
