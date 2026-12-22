"""C2 — Regional pollution estimation against held-out CPCB reference (Gate 4).
Question: which combination of inputs best estimates the city's reference-grade PM2.5 at a station-hour, and which of
those inputs are actually available in real time?
Truth: CPCB hourly PM2.5 at the 3 stations (QA ok). Evaluation: November 2026 (train/calibrate on 7–31 Oct), plus
leave-reference-station-out. Every model is scored on ONE common population per comparison; coverage reported apart.
Availability classes: RETRO (ERA5 ≈ +5 d, archived CAMS reanalysis) vs OPER (known at the hour: low-cost network,
sensor T/RH, iDSS area wind, FIRMS NRT lagged 3 h, calendar; optional CPCB lags = at-station nowcast only)."""
import hashlib, json, sys
import numpy as np, pandas as pd
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor

SNAP = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v2-post-recovery-20261220"; OUT = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/gate4/c2_regional"
SEED = 7; np.random.seed(SEED)
G2 = pd.read_parquet(f"{SNAP}/G2_sensor_hour.parquet"); S = pd.read_parquet(f"{SNAP}/sensors.parquet")
sha = {l.split()[1]: l.split()[0] for l in open(f"{SNAP}/SHA256SUMS")}
ok = G2[G2.qa_pm25 == "ok"].copy()
hours = pd.date_range("2026-08-01", "2026-11-30 23:00", freq="h", tz="UTC")

# ---------- hourly city-level inputs ----------
ctx = G2.groupby("hour_utc").agg(cams=("reg_cams_pm25", "first"), pblh=("atm_pblh_m", "first"), t2m=("atm_t2m_c", "first"),
                                rh2m=("atm_rh2m_pct", "first"), wfrom=("atm_wind_from_deg", "first"), wspd=("atm_wind_speed_ms", "first"),
                                fire=("emi_fire_index_upwind", "first")).reindex(hours)
lc = ok[~ok.sen_reference_grade & ok.sen_network.isin(["airveda", "aurassure"])]
ctx["lc_raw"] = lc.groupby("hour_utc").y_pm25.median().reindex(hours)
ctx["lc_n"] = lc.groupby("hour_utc").y_pm25.size().reindex(hours)
ctx["sen_t"] = lc.groupby("hour_utc").sen_temperature_c.median().reindex(hours)
ctx["sen_rh"] = lc.groupby("hour_utc").sen_humidity_pct.median().reindex(hours)
ctx["fire_lag3"] = ctx.fire.shift(3)

# operational calibration of the low-cost network: per network, gain = median(sensor/CPCB) over pairs within 2 km in the
# 7 days BEFORE each day (refit daily, never uses the day being estimated)
pairs = S[(~S.reference_grade) & (S.nearest_ref_km < 2.0)]
P = []
for _, r in pairs.iterrows():
    a = ok[ok.sensor_id == r.sensor_id].set_index("hour_utc").y_pm25; c = ok[ok.sensor_id == r.nearest_ref].set_index("hour_utc").y_pm25
    z = pd.concat([a, c], axis=1, keys=["s", "c"]).dropna(); z["net"] = r.network; z["ref"] = r.nearest_ref.replace("idss-caaqms_", "").replace("_kanpur_uppcb", ""); P.append(z)
P = pd.concat(P); P["day"] = P.index.floor("D"); P["lr"] = np.log(P.s.clip(1) / P.c.clip(1))
days = pd.date_range("2026-08-01", "2026-11-30", freq="D", tz="UTC")
lcd = lc.copy(); lcd["day"] = lcd.hour_utc.dt.floor("D")


def lc_cal_series(exclude_ref=None):
    """Calibrated network median; gains from pairs near reference stations OTHER than `exclude_ref` (leave-station-out)."""
    PP = P if exclude_ref is None else P[P.ref != exclude_ref]; gains = {}
    for d in days:
        w = PP[(PP.day < d) & (PP.day >= d - pd.Timedelta(days=7))]
        gains[d] = {n: float(np.exp(g.lr.median())) for n, g in w.groupby("net") if len(g) >= 24}
    g = np.array([gains.get(d, {}).get(n, np.nan) for d, n in zip(lcd.day, lcd.sen_network)])
    return (lcd.y_pm25 / g).groupby(lcd.hour_utc).median().reindex(hours)


ctx["lc_cal"] = lc_cal_series()

# ---------- station-hour truth ----------
ref_ids = S[S.reference_grade].sensor_id.tolist()
rows = []
for rid in ref_ids:
    y = ok[ok.sensor_id == rid].set_index("hour_utc").y_pm25.reindex(hours)
    d = ctx.copy(); d["y"] = y; d["station"] = rid.replace("idss-caaqms_", "").replace("_kanpur_uppcb", "")
    d["lag1"] = y.shift(1); d["lag24"] = y.shift(24); rows.append(d)
D = pd.concat(rows).reset_index().rename(columns={"index": "hour_utc"})
ist = D.hour_utc.dt.tz_convert("Asia/Kolkata"); D["hs"] = np.sin(2 * np.pi * ist.dt.hour / 24); D["hc"] = np.cos(2 * np.pi * ist.dt.hour / 24)
D["dow"] = ist.dt.dayofweek; D["row_id"] = D.station + "@" + D.hour_utc.dt.strftime("%Y-%m-%dT%H")
for c in ("cams", "pblh", "lc_raw", "lc_cal", "lag1", "lag24"): D["l_" + c] = np.log(D[c].clip(lower=1))
D["l_fire"] = np.log1p(D.fire_lag3)

GROUPS = {  # feature groups (columns) and their availability
    "calendar": (["hs", "hc"], "oper"),
    "cams": (["l_cams"], "retro"),
    "era5": (["l_pblh", "t2m", "rh2m"], "retro"),
    "sensor_met": (["sen_t", "sen_rh", "wspd"], "oper"),
    "fire": (["l_fire"], "oper"),
    "lc_raw": (["l_lc_raw"], "oper"),
    "lc_cal": (["l_lc_cal"], "oper"),
    "ref_lags": (["l_lag1", "l_lag24"], "oper-at-station"),
}
train_m = (D.hour_utc >= "2026-10-07") & (D.hour_utc < "2026-11-01"); test_m = D.hour_utc >= "2026-11-01"


def fit_predict(cols, tr, te, kind="ridge"):
    tr = tr.dropna(subset=cols + ["y"]); X = tr[cols].values; y = np.log(tr.y.clip(lower=1).values)
    if len(tr) < 50: return np.full(len(te), np.nan), None
    m = Ridge(alpha=1.0) if kind == "ridge" else HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_depth=3, random_state=SEED)
    # split-conformal: last 20% (by time) of training as calibration set for the interval
    cut = tr.hour_utc.quantile(0.8); fit, cal = tr[tr.hour_utc < cut], tr[tr.hour_utc >= cut]
    m.fit(fit[cols].values, np.log(fit.y.clip(lower=1).values))
    res = np.log(cal.y.clip(lower=1).values) - m.predict(cal[cols].values); q = np.quantile(res, [0.1, 0.9])
    m.fit(X, y)
    ok_ = te[cols].notna().all(axis=1).values; p = np.full(len(te), np.nan); lo = p.copy(); hi = p.copy()
    if ok_.any():
        lp = m.predict(te.loc[ok_, cols].values); p[ok_] = np.exp(lp); lo[ok_] = np.exp(lp + q[0]); hi[ok_] = np.exp(lp + q[1])
    return p, (lo, hi)


def metrics(y, p, lo=None, hi=None):
    e = p - y; out = {"n": int(len(y)), "mae": round(float(np.abs(e).mean()), 2), "rmse": round(float(np.sqrt((e ** 2).mean())), 2),
                      "bias": round(float(e.mean()), 2), "r2": round(float(1 - (e ** 2).sum() / ((y - y.mean()) ** 2).sum()), 3)}
    if lo is not None: out["cov80"] = round(float(((y >= lo) & (y <= hi)).mean()), 3); out["width80"] = round(float(np.mean(hi - lo)), 1)
    return out


def run(models, split_name, tr, te):
    preds = {}
    for name, (cols, kind) in models.items():
        p, iv = fit_predict(cols, tr, te, kind); preds[name] = (p, iv)
    # simple baselines (no fitting beyond training aggregates)
    clim = tr.dropna(subset=["y"]).groupby(tr.hs.round(3)).y.mean(); preds["base_climatology"] = (te.hs.round(3).map(clim).values, None)
    preds["base_cams_raw"] = (te.cams.values, None); preds["base_persist_1h"] = (te.lag1.values, None); preds["base_lc_raw"] = (te.lc_raw.values, None)
    y = te.y.values; have = ~np.isnan(y)
    common = have & np.all([~np.isnan(v[0]) for v in preds.values()], axis=0)
    out = {"split": split_name, "eval_rows": int(have.sum()), "common_rows": int(common.sum()),
           "population_hash": "sha256:" + hashlib.sha256("\n".join(sorted(te.row_id.values[common])).encode()).hexdigest()[:16], "models": {}}
    for name, (p, iv) in preds.items():
        cov = float((have & ~np.isnan(p)).sum() / have.sum())
        m = metrics(y[common], p[common], *(iv[0][common], iv[1][common]) if iv else (None, None)) if common.any() else {}
        out["models"][name] = {"coverage": round(cov, 3), **m}
    return out, preds, common


feat = lambda *g: sum((GROUPS[x][0] for x in g), [])
MODELS = {
    # retrospective
    "R_cams_cal": (feat("cams"), "ridge"),
    "R_cams_era5": (feat("calendar", "cams", "era5"), "ridge"),
    "R_cams_era5_fire": (feat("calendar", "cams", "era5", "fire"), "ridge"),
    "R_hybrid_all": (feat("calendar", "cams", "era5", "fire", "lc_cal", "sensor_met"), "ridge"),
    "R_hybrid_all_gbm": (feat("calendar", "cams", "era5", "fire", "lc_cal", "sensor_met"), "gbm"),
    # operational (no CPCB lags: usable anywhere)
    "O_lc_cal_only": (feat("lc_cal"), "ridge"),
    "O_lc_cal_met": (feat("calendar", "lc_cal", "sensor_met"), "ridge"),
    "O_lc_cal_met_fire": (feat("calendar", "lc_cal", "sensor_met", "fire"), "ridge"),
    "O_lc_cal_met_fire_gbm": (feat("calendar", "lc_cal", "sensor_met", "fire"), "gbm"),
    "O_lc_raw_met_fire": (feat("calendar", "lc_raw", "sensor_met", "fire"), "ridge"),
    # operational at-station nowcast (uses the station's own previous hours)
    "S_lags_lc_cal_met": (feat("calendar", "ref_lags", "lc_cal", "sensor_met"), "ridge"),
}
R = {"question": "Best estimate of reference-grade PM2.5 at a station-hour; value of each input group; operational alternative to retrospective CAMS+ERA5",
     "dataset": {"path": SNAP, "G2_sha256": sha.get("G2_sensor_hour.parquet")}, "truth": "CPCB 3 stations, QA ok", "seed": SEED,
     "groups": {k: {"columns": v[0], "availability": v[1]} for k, v in GROUPS.items()}}
res, preds, common = run(MODELS, "chronological: train 7–31 Oct, test Nov", D[train_m], D[test_m])
R["chronological"] = res
# leave-reference-station-out (train on 2 stations Oct, test held-out station Nov; ref lags of the held-out station still
# used by S_* — they are at-station by definition; report it separately)
lso = []
for st in D.station.unique():
    Dx = D.copy(); cal = lc_cal_series(exclude_ref=st)                  # no pairs near the held-out station
    Dx["lc_cal"] = Dx.hour_utc.map(cal); Dx["l_lc_cal"] = np.log(Dx.lc_cal.clip(lower=1))
    r_, _, _ = run(MODELS, f"LSO {st}", Dx[train_m & (Dx.station != st)], Dx[test_m & (Dx.station == st)]); lso.append(r_)
R["leave_station_out"] = {x["split"]: x for x in lso}
# ablation on the operational base (calendar + lc_cal) and on the retrospective full model
abl = {}
base = ["calendar", "lc_cal"]
for add in ("sensor_met", "fire", "lc_raw", "cams", "era5"):
    abl[f"base+{add}"] = (feat(*(base + [add])), "ridge")
abl["base"] = (feat(*base), "ridge")
full = ["calendar", "cams", "era5", "fire", "lc_cal", "sensor_met"]
for drop in full:
    abl[f"full-{drop}"] = (feat(*[g for g in full if g != drop]), "ridge")
abl["full"] = (feat(*full), "ridge")
R["ablation"], _, _ = run(abl, "ablation chronological", D[train_m], D[test_m])
# error vs pollution regime (on the chronological common population)
te = D[test_m].reset_index(drop=True); y = te.y.values
reg = pd.cut(pd.Series(y), [0, 60, 90, 120, 250, 2000], labels=["<60", "60-90", "90-120", "120-250", ">250"])
R["by_regime_mae"] = {str(k): {m: round(float(np.abs(preds[m][0][common & (reg == k).values] - y[common & (reg == k).values]).mean()), 1)
                               for m in ("R_cams_era5", "O_lc_cal_met_fire", "S_lags_lc_cal_met", "base_cams_raw")} | {"n": int((common & (reg == k).values).sum())}
                      for k in reg.cat.categories if (common & (reg == k).values).sum()}
json.dump(R, open(f"{OUT}/c2_results.json", "w"), indent=1, default=str)
# Model Lab contract (chronological)
with open(f"{OUT}/c2_truth.ndjson", "w") as f:
    for i in np.flatnonzero(~np.isnan(y)): f.write(json.dumps({"row_id": te.row_id[i], "y_true": float(y[i]), "station": te.station[i]}) + "\n")
with open(f"{OUT}/c2_predictions.ndjson", "w") as f:
    for m, (p, iv) in preds.items():
        for i in np.flatnonzero(~np.isnan(p) & ~np.isnan(y)):
            r_ = {"row_id": te.row_id[i], "model": m, "y_pred": float(p[i])}
            if iv: r_["pred_lo"], r_["pred_hi"] = float(iv[0][i]), float(iv[1][i])
            f.write(json.dumps(r_) + "\n")
json.dump({"task_type": "regression", "objective": "regional_pollution", "estimand": "ambient_pm25", "truth_set": "cpcb_reference",
           "availability": "retrospective", "models": list(preds), "group_by": ["station"], "ablation_baseline": "base_cams_raw",
           "dataset_refs": [{"id": "G2_sensor_hour.parquet", "sha256": "sha256:" + sha.get("G2_sensor_hour.parquet", "")}],
           "split": {"kind": "chronological", "train": ["2026-10-07", "2026-10-31"], "test": ["2026-11-01", "2026-11-30"]},
           "exclusion_policy": "station-level target; CPCB never a feature except S_* own-lag nowcast", "code_version": "run_c2.py@" + hashlib.sha256(open(__file__, "rb").read()).hexdigest()[:12],
           "seed": SEED}, open(f"{OUT}/c2_config.json", "w"), indent=1)
c = R["chronological"]; print("chronological: eval", c["eval_rows"], "common", c["common_rows"])
for m, v in sorted(c["models"].items(), key=lambda kv: kv[1].get("mae", 1e9)): print(f"  {m:24s} cov {v['coverage']:.2f} mae {v.get('mae')} rmse {v.get('rmse')} bias {v.get('bias')} r2 {v.get('r2')} cov80 {v.get('cov80')}")
print("LSO mae:", {k.split()[-1]: {m: v["models"][m].get("mae") for m in ("R_cams_era5", "O_lc_cal_met_fire", "O_lc_cal_only", "base_climatology", "base_cams_raw")} for k, v in R["leave_station_out"].items()})
print("ablation:", {m: v.get("mae") for m, v in R["ablation"]["models"].items()})
print("by regime:", R["by_regime_mae"])
