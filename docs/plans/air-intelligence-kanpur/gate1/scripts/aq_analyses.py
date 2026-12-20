"""Air Intelligence (Kanpur) — Stage 1 offline analyses on the built datasets (retrospective research benchmarks).
A: regional pollution · B: co-location / sensor response · C: baseline models on common populations.
Usage: python aq_analyses.py <built dir> <export dir> <out json>"""
import json, sys
import numpy as np, pandas as pd

B, D, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
G2 = pd.read_parquet(f"{B}/G2_sensor_hour.parquet"); G1 = pd.read_parquet(f"{B}/G1_context.parquet"); S = pd.read_parquet(f"{B}/sensors.parquet")
R = {}
ok = G2[G2.qa_pm25 == "ok"].copy()
city = G1.groupby("hour_utc").agg(cams=("reg_cams_pm25", "mean"), pblh=("atm_pblh_m", "mean"), t2m=("atm_t2m_c", "mean"), rh=("atm_rh2m_pct", "mean"),
                                  fire=("emi_fire_index", "first"), fire_up=("emi_fire_index_upwind", "first"), fire_status=("emi_fire_obs_status", "first"),
                                  wind_from=("atm_wind_from_deg", "first"), wind_spd=("atm_wind_speed_ms", "first"))
net_med = ok[~ok.sen_reference_grade].pivot_table(index="hour_utc", columns="sen_network", values="y_pm25", aggfunc="median")
cpcb = ok[ok.sen_reference_grade].groupby("hour_utc").y_pm25.mean().rename("cpcb")
H = city.join(net_med).join(cpcb)
H["lowcost_all"] = ok[~ok.sen_reference_grade].groupby("hour_utc").y_pm25.median()


def pair(a, b, d=H):
    x = d[[a, b]].dropna()
    if len(x) < 30: return {"n": len(x)}
    return {"n": len(x), "r": round(x[a].corr(x[b]), 3), "median_ratio_b_over_a": round(float((x[b] / x[a].clip(lower=1)).median()), 2),
            "mae": round(float((x[b] - x[a]).abs().mean()), 1), "bias_b_minus_a": round(float((x[b] - x[a]).mean()), 1)}


# ---------------- A. regional ----------------
A = {}
A["cpcb_vs"] = {k: pair("cpcb", k) for k in ("cams", "airveda", "aurassure", "atmos", "lowcost_all")}
A["cams_vs_lowcost"] = {k: pair("cams", k) for k in ("airveda", "aurassure", "lowcost_all")}
# daily means (reduce autocorrelation) — CPCB vs CAMS vs networks
Dd = H.resample("D").mean(numeric_only=True)
A["daily_cpcb_vs"] = {k: pair("cpcb", k, Dd) for k in ("cams", "airveda", "aurassure", "lowcost_all")}
# PM vs boundary layer: log-log slope overall and by IST time of day
x = H[["lowcost_all", "pblh", "cpcb", "cams"]].dropna(subset=["lowcost_all", "pblh"]).copy(); x = x[x.pblh > 20]
def slope(y, xx):
    m = np.isfinite(y) & np.isfinite(xx)
    if m.sum() < 50: return None
    b = np.polyfit(xx[m], y[m], 1); r = np.corrcoef(xx[m], y[m])[0, 1]
    return {"slope_log_pm_per_log_pblh": round(b[0], 3), "r": round(r, 3), "n": int(m.sum())}
A["pm_vs_pblh_all"] = slope(np.log(x.lowcost_all.values), np.log(x.pblh.values))
A["cpcb_vs_pblh"] = slope(np.log(x.cpcb.values), np.log(x.pblh.values))
A["cams_vs_pblh"] = slope(np.log(x.cams.values.clip(1)), np.log(x.pblh.values))
x["ist_h"] = x.index.tz_convert("Asia/Kolkata").hour
A["pm_vs_pblh_by_period"] = {name: slope(np.log(g.lowcost_all.values), np.log(g.pblh.values)) for name, g in
                             x.groupby(pd.cut(x.ist_h, [-1, 5, 11, 17, 23], labels=["night 0-5", "morning 6-11", "afternoon 12-17", "evening 18-23"]), observed=True)}
# Fire: incremental value after meteorology (daily, Sep–Nov, days with fire observation status known)
dd = H.copy(); dd["fire_known"] = (dd.fire_status == "observed").astype(float)
Dm = dd.resample("D").agg({"lowcost_all": "mean", "cpcb": "mean", "cams": "mean", "pblh": "mean", "t2m": "mean", "rh": "mean", "fire": "mean", "fire_up": "mean", "fire_known": "min", "wind_spd": "mean"})
Dm["dow"] = Dm.index.dayofweek
def ols_r2(df, ycol, xcols):
    z = df[[ycol] + xcols].dropna()
    if len(z) < 20: return None, len(z)
    X = np.column_stack([np.ones(len(z))] + [z[c].values for c in xcols]); y = z[ycol].values
    beta, *_ = np.linalg.lstsq(X, y, rcond=None); res = y - X @ beta
    return 1 - res.var() / y.var(), len(z)
Dm["log_pm"] = np.log(Dm.lowcost_all); Dm["log_pblh"] = np.log(Dm.pblh); Dm["log_fire"] = np.log1p(Dm.fire); Dm["log_fire_up"] = np.log1p(Dm.fire_up)
Dm["log_cams"] = np.log(Dm.cams.clip(1)); Dm["trend"] = np.arange(len(Dm))
known = Dm[Dm.fire_known == 1]
met = ["log_pblh", "t2m", "rh", "wind_spd", "trend"]
r_met, n1 = ols_r2(known, "log_pm", met); r_fire, _ = ols_r2(known, "log_pm", met + ["log_fire"]); r_up, _ = ols_r2(known, "log_pm", met + ["log_fire_up"])
r_cams, _ = ols_r2(known, "log_pm", met + ["log_cams"]); r_cams_fire, _ = ols_r2(known, "log_pm", met + ["log_cams", "log_fire_up"])
A["fire_incremental_daily"] = {"days": n1, "r2_met": round(r_met, 3), "r2_met_plus_fire": round(r_fire, 3), "r2_met_plus_fire_upwind": round(r_up, 3),
                               "r2_met_plus_cams": round(r_cams, 3), "r2_met_plus_cams_plus_fire_upwind": round(r_cams_fire, 3),
                               "note": "daily means, days with fire observation status 'observed'; low-cost citywide median as response; association, not causation"}
# Regional baseline change when one network is excluded
base_all = ok[~ok.sen_reference_grade].groupby("hour_utc").y_pm25.median()
A["baseline_excluding_network"] = {}
for net in ("airveda", "aurassure", "atmos"):
    b2 = ok[~ok.sen_reference_grade & (ok.sen_network != net)].groupby("hour_utc").y_pm25.median()
    z = pd.concat([base_all, b2], axis=1, keys=["all", "excl"]).dropna()
    A["baseline_excluding_network"][net] = {"hours": len(z), "median_change_pct": round(float(((z.excl - z["all"]) / z["all"].clip(lower=1)).median() * 100), 1),
                                            "p90_abs_change_pct": round(float(((z.excl - z["all"]).abs() / z["all"].clip(lower=1)).quantile(.9) * 100), 1)}
A["monthly_means"] = {m: {k: round(float(v), 1) for k, v in g[["cpcb", "cams", "airveda", "aurassure", "lowcost_all", "pblh"]].mean().items() if pd.notna(v)} for m, g in H.groupby(H.index.strftime("%Y-%m"))}
A["fire_monthly"] = {m: round(float(g.fire.mean()), 1) for m, g in H.groupby(H.index.strftime("%Y-%m"))}
R["A_regional"] = A

# ---------------- B. co-location & sensor response ----------------
Bc = {}
grp = S[S.colocation_group.notna()]
for gname, gs in grp.groupby("colocation_group"):
    ids = gs.sensor_id.tolist(); P = G2[G2.sensor_id.isin(ids) & (G2.qa_pm25 == "ok")].pivot_table(index="hour_utc", columns="sensor_id", values="y_pm25")
    nets = gs.set_index("sensor_id").network
    out = {"sensors": {i: nets[i] for i in ids}, "location": [round(float(gs.lat.iloc[0]), 5), round(float(gs.lon.iloc[0]), 5)],
           "nearest_cpcb": gs.nearest_ref.iloc[0], "nearest_cpcb_km": float(gs.nearest_ref_km.iloc[0])}
    within = {}
    for net in nets.unique():
        cols = [c for c in P.columns if nets[c] == net]
        q = P[cols].dropna()
        if len(cols) >= 2 and len(q) >= 24:
            cv = (q.std(axis=1) / q.mean(axis=1).clip(lower=1)).median()
            within[net] = {"sensors": len(cols), "hours_all_reporting": len(q), "median_cv_pct": round(float(cv * 100), 1),
                           "pairwise_r": round(float(q.corr().values[np.triu_indices(len(cols), 1)].mean()), 3)}
    out["within_network"] = within
    nm = pd.DataFrame({net: P[[c for c in P.columns if nets[c] == net]].median(axis=1) for net in nets.unique()})
    if nm.shape[1] == 2:
        a, b = nm.columns
        z = nm.dropna()
        out["between_networks"] = {"pair": f"{b}/{a}", "hours": len(z), "median_ratio": round(float((z[b] / z[a].clip(lower=1)).median()), 2), "r": round(float(z[a].corr(z[b])), 3)}
        # concentration-, humidity-, temperature-dependence of the ratio
        ctx = G1.groupby("hour_utc")[["atm_rh2m_pct", "atm_t2m_c"]].mean()
        z = z.join(ctx); z["ratio"] = z[b] / z[a].clip(lower=1); z["level"] = z[[a, b]].mean(axis=1)
        out["ratio_by_level"] = {str(k): round(float(v), 2) for k, v in z.groupby(pd.qcut(z.level, 4, duplicates="drop"), observed=True).ratio.median().items()}
        out["ratio_by_rh"] = {str(k): round(float(v), 2) for k, v in z.groupby(pd.cut(z.atm_rh2m_pct, [0, 60, 75, 90, 101]), observed=True).ratio.median().items()}
        out["ratio_by_t2m"] = {str(k): round(float(v), 2) for k, v in z.groupby(pd.cut(z.atm_t2m_c, [0, 20, 25, 30, 40]), observed=True).ratio.median().items()}
        out["ratio_by_week"] = {str(k.date()): round(float(v), 2) for k, v in z.ratio.resample("W").median().dropna().items()}
    Bc[gname] = out
# Reference calibration opportunity: low-cost sensors within 0.1 km of a CPCB station
ref_pairs = S[(~S.reference_grade) & (S.nearest_ref_km < 0.1)]
cal = {}
for _, r in ref_pairs.iterrows():
    a = G2[(G2.sensor_id == r.sensor_id) & (G2.qa_pm25 == "ok")].set_index("hour_utc")
    c = G2[(G2.sensor_id == r.nearest_ref) & (G2.qa_pm25 == "ok")].set_index("hour_utc").y_pm25.rename("ref")
    z = a[["y_pm25", "sen_humidity_pct", "sen_temperature_c", "atm_rh2m_pct"]].join(c, how="inner").dropna(subset=["y_pm25", "ref"])
    if len(z) < 24: cal[r.sensor_id] = {"overlap_hours": len(z)}; continue
    z["ratio"] = z.y_pm25 / z.ref.clip(lower=1)
    # simple response models: linear; linear + RH term (κ-Köhler-style growth proxy: 1/(1-RH))
    X1 = np.column_stack([np.ones(len(z)), z.ref]); b1, *_ = np.linalg.lstsq(X1, z.y_pm25, rcond=None)
    rh = z.sen_humidity_pct.fillna(z.atm_rh2m_pct).clip(upper=97) / 100
    X2 = np.column_stack([np.ones(len(z)), z.ref, z.ref * (1 / (1 - rh))]); b2, *_ = np.linalg.lstsq(X2, z.y_pm25, rcond=None)
    r2 = lambda X, b: 1 - ((z.y_pm25 - X @ b) ** 2).sum() / ((z.y_pm25 - z.y_pm25.mean()) ** 2).sum()
    cal[r.sensor_id] = {"network": r.network, "cpcb": r.nearest_ref, "distance_km": float(r.nearest_ref_km), "overlap_hours": len(z),
                        "period": [str(z.index.min()), str(z.index.max())], "median_ratio": round(float(z.ratio.median()), 2), "r": round(float(z.y_pm25.corr(z.ref)), 3),
                        "ratio_by_rh": {str(k): round(float(v), 2) for k, v in z.groupby(pd.cut(rh * 100, [0, 60, 75, 90, 101]), observed=True).ratio.median().items()},
                        "ratio_by_level": {str(k): round(float(v), 2) for k, v in z.groupby(pd.qcut(z.ref, 4, duplicates="drop"), observed=True).ratio.median().items()},
                        "fit_linear": {"intercept": round(float(b1[0]), 1), "slope": round(float(b1[1]), 2), "r2": round(float(r2(X1, b1)), 3)},
                        "fit_linear_plus_rh_growth": {"coef": [round(float(v), 3) for v in b2], "r2": round(float(r2(X2, b2)), 3)}}
Bc["reference_colocated_lowcost"] = cal
# Network-level response vs nearest CPCB (sensors within 3 km), Oct–Nov
resp = {}
near = S[(~S.reference_grade) & (S.nearest_ref_km < 3)]
for net, gs in near.groupby("network"):
    rows = []
    for _, r in gs.iterrows():
        a = G2[(G2.sensor_id == r.sensor_id) & (G2.qa_pm25 == "ok")].set_index("hour_utc").y_pm25
        c = G2[(G2.sensor_id == r.nearest_ref) & (G2.qa_pm25 == "ok")].set_index("hour_utc").y_pm25
        z = pd.concat([a, c], axis=1, keys=["s", "ref"]).dropna()
        if len(z) >= 48: rows.append({"sensor": r.sensor_id, "km": float(r.nearest_ref_km), "n": len(z), "ratio": float((z.s / z.ref.clip(lower=1)).median()), "r": float(z.s.corr(z.ref))})
    if rows:
        df = pd.DataFrame(rows); resp[net] = {"sensors": len(df), "ratio_median": round(df.ratio.median(), 2), "ratio_p10_p90": [round(df.ratio.quantile(.1), 2), round(df.ratio.quantile(.9), 2)], "r_median": round(df.r.median(), 2)}
Bc["network_response_vs_cpcb_within_3km"] = resp
R["B_sensor_response"] = Bc

# ---------------- C. baselines on common populations ----------------
pos = S.set_index("sensor_id")
def nbr3km(df):
    """Static 3 km neighbourhood mean of OTHER low-cost QA-ok sensors (leave-location-out), per hour."""
    out = np.full(len(df), np.nan)
    okh = {t: g for t, g in ok[~ok.sen_reference_grade].groupby("hour_utc")}
    for t, idx in df.groupby("hour_utc").indices.items():
        g = okh.get(t)
        if g is None: continue
        la, lo = pos.lat.reindex(g.sensor_id).values, pos.lon.reindex(g.sensor_id).values; loc_nb = pos.location_key.reindex(g.sensor_id).values
        for i in idx:
            sid = df.sensor_id.iat[i]; me = pos.loc[sid]
            d = 6371 * 2 * np.arcsin(np.sqrt(np.sin(np.radians(la - me.lat) / 2) ** 2 + np.cos(np.radians(me.lat)) * np.cos(np.radians(la)) * np.sin(np.radians(lo - me.lon) / 2) ** 2))
            m = (d < 3) & (loc_nb != me.location_key)
            if m.any(): out[i] = g.y_pm25.values[m].mean()
    return out

def metrics(y, p):
    e = p - y
    return {"n": int(len(y)), "mae": round(float(np.abs(e).mean()), 1), "rmse": round(float(np.sqrt((e ** 2).mean())), 1), "bias": round(float(e.mean()), 1),
            "median_abs_pct": round(float(np.median(np.abs(e) / np.maximum(y, 1)) * 100), 1)}

def run_task(name, df, train_mask, eval_mask, truth_label):
    df = df.copy().reset_index(drop=True)
    df["m1_static3km"] = nbr3km(df)
    df["m2_city_median"] = df["nbr_city_median__lo_location"]
    df["m3_fixed_cohort"] = df["nbr_cohort_median__lo_location"]
    df["m4_idw"] = df["nbr_idw__lo_location"]
    # m5 regional + neighbourhood: cohort median + IDW of neighbours' deviations ≈ cohort + (idw − city median)
    df["m5_regional_plus_nbr"] = df.m3_fixed_cohort + (df.m4_idw - df.m2_city_median)
    df["m0_cams_raw"] = df.reg_cams_pm25
    # m6: per-sensor learned relationship to the regional term (ratio, from TRAIN only) × cohort median
    tr = df[train_mask(df)]
    ratio = (tr.y_pm25 / tr.m3_fixed_cohort.clip(lower=1)).groupby(tr.sensor_id).median()
    df["m6_sensor_ratio_x_cohort"] = df.m3_fixed_cohort * df.sensor_id.map(ratio)
    # m7: CAMS linearly calibrated to the truth on TRAIN (regional-only physical model)
    z = tr[["y_pm25", "reg_cams_pm25"]].dropna(); b = np.polyfit(z.reg_cams_pm25, z.y_pm25, 1) if len(z) > 50 else [np.nan, np.nan]
    df["m7_cams_calibrated"] = b[0] * df.reg_cams_pm25 + b[1]
    models = ["m0_cams_raw", "m7_cams_calibrated", "m1_static3km", "m2_city_median", "m3_fixed_cohort", "m4_idw", "m5_regional_plus_nbr", "m6_sensor_ratio_x_cohort"]
    ev = df[eval_mask(df)]
    coverage = {m: round(float(ev[m].notna().mean()), 3) for m in models}
    common = ev.dropna(subset=models + ["y_pm25"])
    res = {"truth": truth_label, "eval_rows": len(ev), "common_population_rows": len(common), "coverage": coverage,
           "common": {m: metrics(common.y_pm25.values, common[m].values) for m in models}}
    # breakdowns on the common population
    res["by_network_mae"] = {net: {m: round(float((g[m] - g.y_pm25).abs().mean()), 1) for m in models} for net, g in common.groupby("sen_network")}
    common = common.assign(regime=pd.cut(common.m3_fixed_cohort, [0, 60, 90, 120, 250, 2000], labels=["<60", "60-90", "90-120", "120-250", ">250"]))
    res["by_regime_mae"] = {str(k): {m: round(float((g[m] - g.y_pm25).abs().mean()), 1) for m in ("m2_city_median", "m4_idw", "m5_regional_plus_nbr", "m6_sensor_ratio_x_cohort")} | {"n": len(g)} for k, g in common.groupby("regime", observed=True)}
    return res

lc = ok[~ok.sen_reference_grade]
m = lambda a, b: (lambda d: (d.hour_utc >= pd.Timestamp(a, tz="UTC")) & (d.hour_utc < pd.Timestamp(b, tz="UTC")))
C = {}
C["T1_lowcost_agreement_nov"] = run_task("lowcost", lc, m("2026-08-01", "2026-10-01"), m("2026-11-01", "2026-12-01"),
                                         "other low-cost sensors (network consistency, NOT physical accuracy); train Aug–Sep, evaluate Nov")
C["T1b_lowcost_agreement_oct"] = run_task("lowcost", lc, m("2026-08-01", "2026-10-01"), m("2026-10-01", "2026-11-01"), "low-cost agreement; train Aug–Sep, evaluate Oct (Airveda present)")
ref = ok[ok.sen_reference_grade]
C["T2_cpcb_reference_nov"] = run_task("cpcb", ref, m("2026-10-01", "2026-11-01"), m("2026-11-01", "2026-12-01"),
                                      "CPCB reference (physical accuracy proxy); calibrate Oct 7–31, evaluate Nov; low-cost-derived models are NOT calibrated to reference except m6/m7")
R["C_baselines"] = C
json.dump(R, open(OUT, "w"), indent=1, default=str)
print(json.dumps(R, indent=1, default=str)[:20000])
