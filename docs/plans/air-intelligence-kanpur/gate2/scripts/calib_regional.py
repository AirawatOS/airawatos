"""Gate 2 offline research: (1) sensor calibration experiments, (2) regional PM2.5 baselines vs CPCB.
Retrospective research benchmarks. Two sources are NEVER pooled: G (registry, UTC-hour windows) and R (iDSS research
workbook, IST-hour windows). Usage: python calib_regional.py <built dir> <out json>"""
import json, sys
import numpy as np, pandas as pd

B, OUT = sys.argv[1], sys.argv[2]
G2 = pd.read_parquet(f"{B}/G2_sensor_hour.parquet"); S = pd.read_parquet(f"{B}/sensors.parquet")
G1 = pd.read_parquet(f"{B}/G1_context.parquet"); RR = pd.read_parquet(f"{B}/research_readings_ist.parquet")
ctx = G1.groupby("hour_utc").agg(cams=("reg_cams_pm25", "mean"), pblh=("atm_pblh_m", "mean"), rh_era5=("atm_rh2m_pct", "mean"),
                                 t_era5=("atm_t2m_c", "mean"), fire_up=("emi_fire_index_upwind", "first"), fire=("emi_fire_index", "first"),
                                 fire_status=("emi_fire_obs_status", "first"))
pos = S.set_index("sensor_id")
OUTJ = {"sources": {"G": "registry air.sensor_reading, UTC clock-hour windows", "R": "iDSS research workbook, IST clock-hour windows (approximate alignment to ERA5 by window start −30 min)"}}


def metrics(y, p, lo=None, hi=None):
    y, p = np.asarray(y, float), np.asarray(p, float); e = p - y
    out = {"n": int(len(y)), "mae": round(float(np.abs(e).mean()), 1), "rmse": round(float(np.sqrt((e ** 2).mean())), 1),
           "bias": round(float(e.mean()), 1), "r2": round(float(1 - (e ** 2).sum() / ((y - y.mean()) ** 2).sum()), 3) if len(y) > 2 else None}
    if lo is not None:
        out["interval80_coverage"] = round(float(((y >= lo) & (y <= hi)).mean()), 3)
    return out


# ---------------- pairs ----------------
def pairs_G(sensor, ref):
    a = G2[(G2.sensor_id == sensor) & (G2.qa_pm25 == "ok")].set_index("hour_utc")
    c = G2[(G2.sensor_id == ref) & (G2.qa_pm25 == "ok")].set_index("hour_utc").y_pm25.rename("y")
    z = a[["y_pm25", "sen_humidity_pct", "sen_temperature_c"]].join(c, how="inner").join(ctx[["rh_era5", "t_era5"]])
    z = z.rename(columns={"y_pm25": "x"}).dropna(subset=["x", "y"])
    z["rh"] = z.sen_humidity_pct.where(z.sen_humidity_pct.between(1, 99.5)).fillna(z.rh_era5)
    z["rh_src"] = np.where(z.sen_humidity_pct.between(1, 99.5), "sensor", "era5")
    z["t"] = z.sen_temperature_c.where(z.sen_temperature_c.between(-5, 50)).fillna(z.t_era5)
    z["sensor"], z["ref"], z["source"] = sensor, ref, "G"
    return z.reset_index()


def pairs_R(sensor, ref):
    a = RR[(RR.sensor_id == sensor) & RR.pm25.between(0.5, 999)].set_index("obs_window_start").pm25.rename("x")
    c = RR[(RR.sensor_id == ref) & RR.pm25.between(0.5, 999)].set_index("obs_window_start").pm25.rename("y")
    z = pd.concat([a, c], axis=1, join="inner").dropna()
    era = ctx[["rh_era5", "t_era5"]].copy(); era.index = era.index + pd.Timedelta(minutes=30)      # approximate
    z = z.join(era); z["rh"] = z.rh_era5; z["rh_src"] = "era5(approx)"; z["t"] = z.t_era5
    z.index.name = "hour_utc"; z["sensor"], z["ref"], z["source"] = sensor, ref, "R"
    return z.reset_index().dropna(subset=["rh", "t"])


# ---------------- calibration model families (inverse response: reported x (+env) → ambient y) ----------------
def f_rh(rh): return np.clip(rh, 1, 97) / (100 - np.clip(rh, 1, 97))
def design(z, kind):
    x = z.x.values; o = np.ones(len(z))
    if kind == "gain": return np.column_stack([x])
    if kind == "linear": return np.column_stack([o, x])
    if kind == "rh": return np.column_stack([o, x, x * f_rh(z.rh.values)])
    if kind == "temp": return np.column_stack([o, x, x * z.t.values])
    if kind == "rh_temp": return np.column_stack([o, x, x * f_rh(z.rh.values), x * z.t.values])
    if kind == "loglog": return np.column_stack([o, np.log(np.maximum(x, 1))])
    if kind == "loglog_rh": return np.column_stack([o, np.log(np.maximum(x, 1)), f_rh(z.rh.values)])
    raise ValueError(kind)
KINDS = ["gain", "linear", "rh", "temp", "rh_temp", "loglog", "loglog_rh"]


def fit(z, kind):
    X = design(z, kind); y = np.log(np.maximum(z.y.values, 1)) if kind.startswith("loglog") else z.y.values
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    pred = X @ b; res = (np.exp(pred) if kind.startswith("loglog") else pred) - z.y.values
    return {"kind": kind, "coef": b, "res_q": np.quantile(res, [0.1, 0.9]), "x_range": (float(z.x.quantile(.01)), float(z.x.quantile(.99))),
            "rh_range": (float(z.rh.quantile(.01)), float(z.rh.quantile(.99))), "n": len(z)}


def predict(m, z):
    p = design(z, m["kind"]) @ m["coef"]
    return np.exp(p) if m["kind"].startswith("loglog") else p


def evaluate(m, z):
    p = predict(m, z)
    out = metrics(z.y, p, p - m["res_q"][1], p - m["res_q"][0])       # interval from training residual quantiles
    inside = z.x.between(*m["x_range"]) & z.rh.between(*m["rh_range"])
    out["outside_validated_range_share"] = round(float((~inside).mean()), 3)
    if (~inside).sum() >= 10 and inside.sum() >= 10:
        out["mae_inside"] = metrics(z.y[inside], p[inside.values])["mae"]; out["mae_outside"] = metrics(z.y[~inside], p[(~inside).values])["mae"]
    return out


CAL = {}
# (1) the FTI pair: Airveda 1203260031, 16 m from CPCB FTI Kidwai Nagar — chronological 60/40 within each source
FTI_S, FTI_R = "idss-1203260031", "idss-caaqms_fti_kidwai_nagar_kanpur_uppcb"
for src, z in (("G", pairs_G(FTI_S, FTI_R)), ("R", pairs_R(FTI_S, FTI_R))):
    z = z.sort_values("hour_utc"); cut = z.hour_utc.iloc[int(len(z) * 0.6)] if len(z) > 50 else None
    if cut is None: CAL[f"fti_pair_{src}"] = {"n": len(z)}; continue
    tr, te = z[z.hour_utc < cut], z[z.hour_utc >= cut]
    res = {"period": [str(z.hour_utc.min()), str(z.hour_utc.max())], "train": [str(tr.hour_utc.min()), str(tr.hour_utc.max()), len(tr)],
           "test": [str(te.hour_utc.min()), str(te.hour_utc.max()), len(te)], "raw_test": metrics(te.y, te.x),
           "rh_source_share_sensor": round(float((z.rh_src == "sensor").mean()), 3) if src == "G" else 0.0}
    for k in KINDS:
        m = fit(tr, k); res[k] = evaluate(m, te); res[k]["coef"] = [round(float(c), 4) for c in m["coef"]]
    CAL[f"fti_pair_{src}"] = res

# (2) vendor / individual / hierarchical — sensors within 2 km of a CPCB station, leave-station-out + chronological
near = S[(~S.reference_grade) & (S.nearest_ref_km < 2.0) & S.network.isin(["airveda", "aurassure"])]
def all_pairs(src):
    fn = pairs_G if src == "G" else pairs_R
    out = [fn(r.sensor_id, r.nearest_ref).assign(network=r.network, station=r.nearest_ref, km=r.nearest_ref_km) for _, r in near.iterrows()]
    out = [o for o in out if len(o) >= 24]
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()
for src in ("G", "R"):
    P = all_pairs(src)
    if P.empty: continue
    res = {"pairs": {f"{s}→{st}": int(n) for (s, st), n in P.groupby(["sensor", "station"]).size().items()}}
    for net, Pn in P.groupby("network"):
        stations = sorted(Pn.station.unique()); rows = []
        for hold in stations:                                     # leave-reference-station-out (transfer to a new place)
            tr, te = Pn[Pn.station != hold], Pn[Pn.station == hold]
            if len(tr) < 48 or len(te) < 24: continue
            r = {"held_out_station": hold.replace("idss-caaqms_", ""), "train_n": len(tr), "test_n": len(te), "raw": metrics(te.y, te.x)}
            for k in ("gain", "linear", "rh", "rh_temp"):
                r[f"vendor_{k}"] = evaluate(fit(tr, k), te)
            rows.append(r)
        # chronological within the network: individual vs vendor vs hierarchical (shrink per-sensor gain towards vendor)
        Pn = Pn.sort_values("hour_utc"); cut = Pn.hour_utc.quantile(0.6); tr, te = Pn[Pn.hour_utc < cut], Pn[Pn.hour_utc >= cut]
        chrono = {"cut": str(cut), "train_n": len(tr), "test_n": len(te), "raw": metrics(te.y, te.x) if len(te) else None}
        if len(tr) >= 48 and len(te) >= 24:
            mv = fit(tr, "rh"); chrono["vendor_rh"] = evaluate(mv, te)
            preds_ind, preds_hier, ys = [], [], []
            for s, ts in te.groupby("sensor"):
                trs = tr[tr.sensor == s]
                pv = predict(mv, ts)
                if len(trs) >= 24:
                    ms = fit(trs, "rh"); pi = predict(ms, ts)
                    w = len(trs) / (len(trs) + 72.0)                            # empirical-Bayes style shrinkage (k = 72 h)
                    ph = w * pi + (1 - w) * pv
                else:
                    pi, ph = pv, pv
                preds_ind.append(pi); preds_hier.append(ph); ys.append(ts.y.values)
            y = np.concatenate(ys); chrono["individual_rh"] = metrics(y, np.concatenate(preds_ind)); chrono["hierarchical_rh"] = metrics(y, np.concatenate(preds_hier))
        res[net] = {"leave_station_out": rows, "chronological": chrono}
    CAL[f"vendor_models_{src}"] = res
OUTJ["calibration"] = CAL

# ---------------- regional baselines vs CPCB (source G) ----------------
ref_ids = S[S.reference_grade].sensor_id.tolist()
cohort = set(S[(S.n_hours >= 0.6 * 2928) & ~S.reference_grade].sensor_id)
ok = G2[G2.qa_pm25 == "ok"]
coh_med = ok[ok.sensor_id.isin(cohort)].groupby("hour_utc").y_pm25.median().rename("lc_cohort_raw")
# vendor-calibrated low-cost cohort (linear+RH vendor model fitted on Oct pairs within 2 km, source G)
Pg = all_pairs("G"); vend = {}
for net, Pn in Pg.groupby("network"):
    tr = Pn[Pn.hour_utc < pd.Timestamp("2026-11-01", tz="UTC")]
    if len(tr) >= 48: vend[net] = fit(tr, "rh")
cal_rows = ok[ok.sensor_id.isin(cohort) & ok.sen_network.isin(vend)].copy()
cal_rows = cal_rows.rename(columns={"y_pm25": "x"}); cal_rows["rh"] = cal_rows.sen_humidity_pct.where(cal_rows.sen_humidity_pct.between(1, 99.5)).fillna(cal_rows.atm_rh2m_pct); cal_rows["t"] = cal_rows.atm_t2m_c
cal_rows["x_cal"] = np.nan
for net, m in vend.items():
    i = cal_rows.sen_network == net; cal_rows.loc[i, "x_cal"] = predict(m, cal_rows[i])
coh_cal = cal_rows.groupby("hour_utc").x_cal.median().rename("lc_cohort_cal")
REG = []
for rid in ref_ids:
    r = ok[ok.sensor_id == rid].set_index("hour_utc").y_pm25.rename("y").to_frame()
    full = pd.DataFrame(index=ctx.index).join(r)
    full["persist_1h"] = full.y.shift(1); full["persist_24h"] = full.y.shift(24)
    full = full.join(ctx).join(coh_med).join(coh_cal); full["station"] = rid
    REG.append(full.reset_index())
REG = pd.concat(REG, ignore_index=True)
REG["ist_hour"] = REG.hour_utc.dt.tz_convert("Asia/Kolkata").dt.hour
REG["fire_known"] = (REG.fire_status == "observed").astype(float); REG["lfire"] = np.log1p(REG.fire_up.fillna(0))
OPERATIONAL = {"persist_1h": "operational (needs live CPCB)", "persist_24h": "operational", "climatology": "operational",
               "cams_raw": "retrospective (archived CAMS reanalysis; operational = forecast)", "cams_cal": "retrospective",
               "cams_era5": "retrospective (ERA5 ≈ 5 days late)", "cams_era5_fire": "retrospective", "lc_cohort_raw": "operational",
               "lc_cohort_cal": "operational (calibration fitted on Oct)"}

def regional(train, test):
    out = test.copy()
    clim = train.groupby(["station", "ist_hour"]).y.mean().rename("climatology")
    out = out.join(clim, on=["station", "ist_hour"])
    out["cams_raw"] = out.cams
    z = train.dropna(subset=["y", "cams"]); b = np.polyfit(z.cams, z.y, 1); out["cams_cal"] = b[0] * out.cams + b[1]
    def logfit(cols, name):
        zz = train.dropna(subset=["y", "cams", "pblh", "rh_era5", "t_era5"] + [c for c in cols if c == "lfire"])
        X = lambda d: np.column_stack([np.ones(len(d)), np.log(d.cams.clip(1)), np.log(d.pblh.clip(20)), d.rh_era5, d.t_era5,
                                       np.sin(2 * np.pi * d.ist_hour / 24), np.cos(2 * np.pi * d.ist_hour / 24)] + ([d.lfire, d.fire_known] if "lfire" in cols else []))
        bb, *_ = np.linalg.lstsq(X(zz), np.log(zz.y.clip(1)), rcond=None)
        ok_ = out.dropna(subset=["cams", "pblh", "rh_era5", "t_era5"]).index
        out.loc[ok_, name] = np.exp(X(out.loc[ok_]) @ bb)
    logfit([], "cams_era5"); logfit(["lfire"], "cams_era5_fire")
    return out

MODELS = list(OPERATIONAL)
def summarise(out, label):
    common = out.dropna(subset=["y"] + MODELS)
    ev = out.dropna(subset=["y"])
    return {"label": label, "eval_rows": len(ev), "common_rows": len(common),
            "coverage": {m: round(float(ev[m].notna().mean()), 3) for m in MODELS},
            "common": {m: metrics(common.y, common[m]) | {"availability": OPERATIONAL[m]} for m in MODELS},
            "by_station_mae": {s.replace("idss-caaqms_", ""): {m: round(float((g[m] - g.y).abs().mean()), 1) for m in MODELS} for s, g in common.groupby("station")}}

oct_, nov = REG.hour_utc < pd.Timestamp("2026-11-01", tz="UTC"), REG.hour_utc >= pd.Timestamp("2026-11-01", tz="UTC")
RES = {"chronological_oct_to_nov": summarise(regional(REG[oct_ & REG.y.notna()], REG[nov]), "train 7–31 Oct, evaluate Nov, all 3 stations")}
lso = []
for hold in ref_ids:
    tr = REG[oct_ & REG.y.notna() & (REG.station != hold)]; te = REG[nov & (REG.station == hold)]
    o = regional(tr, te)
    if "climatology" in o:                                     # climatology of a held-out station is unknown → use other stations' mean
        cl = tr.groupby("ist_hour").y.mean(); o["climatology"] = o.ist_hour.map(cl)
    lso.append(o)
RES["leave_station_out_oct_to_nov"] = summarise(pd.concat(lso), "train other 2 stations 7–31 Oct, evaluate held-out station Nov")
# Does the atmosphere add beyond CAMS? partial check on the common population
OUTJ["regional"] = RES
OUTJ["vendor_calibration_used_for_lc_cohort_cal"] = {n: {"coef": [round(float(c), 4) for c in m["coef"]], "n": m["n"], "x_range": m["x_range"], "rh_range": m["rh_range"]} for n, m in vend.items()}
json.dump(OUTJ, open(OUT, "w"), indent=1, default=str)
print("written", OUT)

# ---- export the chronological regional experiment in the Model Lab contract (truth + predictions NDJSON) ----
import hashlib, os
exp = regional(REG[oct_ & REG.y.notna()], REG[nov])
exp["row_id"] = exp.station.str.replace("idss-caaqms_", "", regex=False) + "@" + exp.hour_utc.dt.strftime("%Y-%m-%dT%H")
d = os.path.dirname(OUT)
with open(f"{d}/exp_regional_truth.ndjson", "w") as f:
    for _, r in exp.dropna(subset=["y"]).iterrows(): f.write(json.dumps({"row_id": r.row_id, "y_true": float(r.y), "station": r.station}) + "\n")
with open(f"{d}/exp_regional_predictions.ndjson", "w") as f:
    for m in MODELS:
        for _, r in exp.dropna(subset=[m]).iterrows(): f.write(json.dumps({"row_id": r.row_id, "model": m, "y_pred": float(r[m])}) + "\n")
sha = lambda p: "sha256:" + hashlib.sha256(open(p, "rb").read()).hexdigest()
json.dump({"task_type": "regression", "objective": "regional_pollution", "estimand": "ambient_pm25", "truth_set": "cpcb_reference",
           "availability": "retrospective", "models": MODELS, "group_by": ["station"], "ablation_baseline": "cams_cal",
           "dataset_refs": [{"id": "G1_context.parquet", "sha256": sha(f"{B}/G1_context.parquet")}, {"id": "G2_sensor_hour.parquet", "sha256": sha(f"{B}/G2_sensor_hour.parquet")}],
           "split": {"kind": "chronological", "train": ["2026-10-07", "2026-10-31"], "test": ["2026-11-01", "2026-11-30"]},
           "exclusion_policy": "none (station-level target)", "code_version": "calib_regional.py@" + sha(__file__)[7:19], "seed": 0},
          open(f"{d}/exp_regional_config.json", "w"), indent=1)
print("exported experiment")
