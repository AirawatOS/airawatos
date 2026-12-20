"""C5 — Calibrated spatial pollution estimation (Gate 4).
Question: do calibrated low-cost sensors improve the estimate of reference-grade PM2.5 at a place, beyond the regional
estimate and reference-only interpolation?
Truth A (physical): CPCB at each of the 3 stations, leave-station-out (the held-out station's data and every pair near
it are excluded from calibration), November 2026; trainable models fit on October at the other stations.
Truth B (agreement, NOT physical): a held-out low-cost sensor's own calibrated value, predicted from its neighbours
(leave-sensor-out) — measures spatial observability, reported separately and never pooled with Truth A.
Maps: H3 res-8 cells for one day (raw / screened / calibrated / regional+residual), with uncertainty and observability."""
import hashlib, json
import numpy as np, pandas as pd, h3
from sklearn.ensemble import HistGradientBoostingRegressor
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection

SNAP = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v2-post-recovery-20261220"; OUT = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/gate4/c5_spatial"
SEED = 5; L_KM = 9.0                     # decorrelation length measured in C8 (8–9 km, 90% CI ~6–13.5)
G2 = pd.read_parquet(f"{SNAP}/G2_sensor_hour.parquet"); S = pd.read_parquet(f"{SNAP}/sensors.parquet").set_index("sensor_id")
sha = {l.split()[1]: l.split()[0] for l in open(f"{SNAP}/SHA256SUMS")}
LC = ["airveda", "aurassure"]; short = lambda r: r.replace("idss-caaqms_", "").replace("_kanpur_uppcb", "")
REFS = S[S.reference_grade].index.tolist()


def km(lat1, lon1, lat2, lon2):
    p = np.pi / 180; a = 0.5 - np.cos((lat2 - lat1) * p) / 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * (1 - np.cos((lon2 - lon1) * p)) / 2
    return 12742 * np.arcsin(np.sqrt(a))


allr = G2[G2.sen_network.isin(LC)][["sensor_id", "hour_utc", "y_pm25", "qa_pm25", "sen_network"]].copy()
allr = allr[allr.y_pm25.between(0.5, 2000)]; allr["day"] = allr.hour_utc.dt.floor("D")
ok = allr[allr.qa_pm25 == "ok"]
ref = G2[(G2.sensor_id.isin(REFS)) & (G2.qa_pm25 == "ok")].pivot_table(index="hour_utc", columns="sensor_id", values="y_pm25")

# daily network gains from pairs within 2 km of a reference, excluding pairs near `exclude_ref` (prior 7 days only)
import os
NEAR = S[(~S.reference_grade) & (S.nearest_ref_km < 2.0) & S.network.isin(LC)]
EXCL = [x for x in os.environ.get("C5_EXCLUDE_ANCHORS", "").split(",") if x]   # sensitivity: anchors with independent fault evidence
NEAR = NEAR.drop(index=[x for x in EXCL if x in NEAR.index]); TAG = "_excl" if EXCL else ""


def gains(exclude_ref=None):
    rows = []
    for sid, r in NEAR.iterrows():
        if r.nearest_ref == exclude_ref: continue
        a = ok[ok.sensor_id == sid].set_index("hour_utc").y_pm25; c = ref.get(r.nearest_ref)
        if c is None: continue
        z = pd.concat([a, c], axis=1, keys=["s", "c"]).dropna(); z["net"] = r.network; rows.append(z)
    P = pd.concat(rows); P["day"] = P.index.floor("D"); P["lr"] = np.log(P.s.clip(1) / P.c.clip(1)); out = {}
    for d in pd.date_range("2026-10-01", "2026-11-30", freq="D", tz="UTC"):
        w = P[(P.day < d) & (P.day >= d - pd.Timedelta(days=7))]
        for n, g in w.groupby("net"):
            if len(g) >= 24: out[(d, n)] = float(np.exp(g.lr.median()))
    return out


def idw(lat, lon, la, lo, v, p=2, k=8, exclude_km=None):
    d = km(lat, lon, la, lo)
    if exclude_km is not None: m = d > exclude_km; d, v = d[m], v[m]
    if len(v) == 0: return np.nan, np.nan
    o = np.argsort(d)[:k]; d, v = d[o], v[o]; w = 1 / np.maximum(d, 0.2) ** p
    return float((w * v).sum() / w.sum()), float(d.min())


HOURS = pd.date_range("2026-10-07", "2026-11-30 23:00", freq="h", tz="UTC")
TRAIN = (pd.Timestamp("2026-10-07", tz="UTC"), pd.Timestamp("2026-11-01", tz="UTC"))
rowsA = []
for held in REFS:
    gtab = gains(exclude_ref=held); hlat, hlon = S.loc[held, ["lat", "lon"]]
    others = [r for r in REFS if r != held]
    X = allr[allr.hour_utc.isin(HOURS)].copy(); X["gain"] = [gtab.get((d, n), np.nan) for d, n in zip(X.day, X.sen_network)]
    X["cal"] = X.y_pm25 / X.gain; X = X.join(S[["lat", "lon"]], on="sensor_id"); X["dist"] = km(hlat, hlon, X.lat.values, X.lon.values)
    for t, g in X.groupby("hour_utc"):
        y = ref.at[t, held] if t in ref.index else np.nan
        if not np.isfinite(y): continue
        gk = g[g.qa_pm25 == "ok"]; gc = gk.dropna(subset=["cal"])
        if len(gc) < 5: continue
        city = float(gc.cal.median())                                       # regional (operational) estimate
        lr_res = np.log(gc.cal.values / city)                                # each sensor's local deviation (log)
        # regional + neighbourhood residual: kriging-like shrinkage with exp(−d/L) correlation, nearest 8 sensors
        d_ = gc.dist.values; o = np.argsort(d_)[:8]; wgt = np.exp(-d_[o] / L_KM) * 0.35          # 0.35 = shared share (C8)
        res_hat = float((wgt * lr_res[o]).sum() / (1 + wgt.sum()))
        ref_others = ref.loc[t, others].dropna() if t in ref.index else pd.Series(dtype=float)
        ri = np.nan
        if len(ref_others):
            dd = np.array([km(hlat, hlon, S.loc[r, "lat"], S.loc[r, "lon"]) for r in ref_others.index]); w = 1 / dd ** 2; ri = float((w * ref_others.values).sum() / w.sum())
        raw_all, dmin = idw(hlat, hlon, g.lat.values, g.lon.values, g.y_pm25.values)
        raw_ok, _ = idw(hlat, hlon, gk.lat.values, gk.lon.values, gk.y_pm25.values)
        cal_idw, dmin_ok = idw(hlat, hlon, gc.lat.values, gc.lon.values, gc.cal.values)
        rowsA.append({"station": short(held), "hour_utc": t, "y": float(y), "regional_lc_cal": city, "ref_idw_others": ri,
                      "raw_idw_all": raw_all, "raw_idw_screened": raw_ok, "cal_idw": cal_idw, "regional_plus_residual": city * np.exp(res_hat),
                      "nearest_sensor_km": dmin_ok, "n_within_3km": int((gc.dist < 3).sum()), "cams": float(g.hour_utc.iloc[0] is not None and G2.loc[G2.hour_utc == t, "reg_cams_pm25"].iloc[0]),
                      "local_mean_lr": float(lr_res[o].mean())})
A = pd.DataFrame(rowsA); ist = A.hour_utc.dt.tz_convert("Asia/Kolkata").dt.hour; A["hs"] = np.sin(2 * np.pi * ist / 24); A["hc"] = np.cos(2 * np.pi * ist / 24)
A["row_id"] = A.station + "@" + A.hour_utc.dt.strftime("%Y-%m-%dT%H")
# historically learned station relationship: station/city ratio by IST hour learned in October (needs the station's own history)
A["hist_station_ratio"] = np.nan; A["ml_gbm"] = np.nan
for st in A.station.unique():
    tr = A[(A.station == st) & (A.hour_utc < TRAIN[1])]; ratio = np.exp(np.log(tr.y / tr.regional_lc_cal).groupby(ist[tr.index]).median())
    m = (A.station == st) & (A.hour_utc >= TRAIN[1]); A.loc[m, "hist_station_ratio"] = A.loc[m, "regional_lc_cal"].values * ist[m].map(ratio).values
    # ML: trained on the OTHER stations in October only (leave-station-out), features available anywhere
    F = ["regional_lc_cal", "cal_idw", "nearest_sensor_km", "n_within_3km", "local_mean_lr", "hs", "hc"]
    trn = A[(A.station != st) & (A.hour_utc < TRAIN[1])].dropna(subset=F + ["y"])
    gbm = HistGradientBoostingRegressor(max_iter=200, max_depth=3, learning_rate=0.05, random_state=SEED).fit(trn[F], np.log(trn.y))
    te = m & A[F].notna().all(axis=1); A.loc[te, "ml_gbm"] = np.exp(gbm.predict(A.loc[te, F]))
MODELS = ["regional_lc_cal", "ref_idw_others", "raw_idw_all", "raw_idw_screened", "cal_idw", "regional_plus_residual", "hist_station_ratio", "ml_gbm", "cams"]
T = A[A.hour_utc >= TRAIN[1]].reset_index(drop=True); common = T[MODELS + ["y"]].notna().all(axis=1)


def met(y, p):
    e = p - y; return {"n": int(len(y)), "mae": round(float(np.abs(e).mean()), 2), "bias": round(float(e.mean()), 2), "rmse": round(float(np.sqrt((e ** 2).mean())), 2)}


RA = {"common_rows": int(common.sum()), "population_hash": hashlib.sha256("\n".join(sorted(T.row_id[common])).encode()).hexdigest()[:16],
      "overall": {m: met(T.y[common].values, T[m][common].values) | {"coverage": round(float(T[m].notna().mean()), 3)} for m in MODELS},
      "by_station": {st: {m: met(T.y[common & (T.station == st)].values, T[m][common & (T.station == st)].values)["mae"] for m in MODELS} | {"n": int((common & (T.station == st)).sum())} for st in T.station.unique()}}

# ---------------- Truth B: leave-sensor-out agreement (NOT physical) vs distance to nearest neighbour ----------------
gall = gains(); Xb = ok[ok.hour_utc >= TRAIN[1]].copy(); Xb["gain"] = [gall.get((d, n), np.nan) for d, n in zip(Xb.day, Xb.sen_network)]
Xb["lcal"] = np.log(Xb.y_pm25 / Xb.gain); Xb = Xb.dropna(subset=["lcal"]).join(S[["lat", "lon", "colocation_group"]], on="sensor_id")
Xb["dev"] = Xb.lcal - Xb.groupby("hour_utc").lcal.transform("median")      # sensor's local deviation from the city (log)
sens = Xb.groupby("sensor_id")[["lat", "lon"]].first(); rng = np.random.default_rng(SEED)
hrs = rng.choice(Xb.hour_utc.unique(), size=200, replace=False); B = []
for t in hrs:
    g = Xb[Xb.hour_utc == t]
    for i, r in g.iterrows():
        o = g[(g.sensor_id != r.sensor_id) & ~((g.colocation_group == r.colocation_group) & g.colocation_group.notna())]   # also drop co-located twins
        if len(o) < 5: continue
        d = km(r.lat, r.lon, o.lat.values, o.lon.values); k = np.argsort(d)[:8]; w = np.exp(-d[k] / L_KM) * 0.35
        B.append({"d_nn": float(d.min()), "dev": r.dev, "pred_dev_resid": float((w * o.dev.values[k]).sum() / (1 + w.sum())), "pred_dev_nn": float(o.dev.values[k[0]])})
B = pd.DataFrame(B); B["band"] = pd.cut(B.d_nn, [0, 1, 2, 3, 5, 10, 50])
RB = {"note": "agreement with held-out low-cost sensors' calibrated values (log); NOT accuracy against a reference",
      "by_nearest_neighbour_km": {str(k): {"n": int(len(g)), "mae_log_city_only": round(float(g.dev.abs().mean()), 3),
                                           "mae_log_residual_model": round(float((g.dev - g.pred_dev_resid).abs().mean()), 3),
                                           "mae_log_nearest_neighbour": round(float((g.dev - g.pred_dev_nn).abs().mean()), 3)} for k, g in B.groupby("band") if len(g)}}

# ---------------- maps: H3 res-8 cells, one day (daily mean of hourly estimates) ----------------
DAY = pd.Timestamp("2026-11-07", tz="UTC")
cells = pd.read_parquet(f"{SNAP}/G3_cell_hour_res8.parquet", columns=["cell"]).cell.unique()
cl = np.array([h3.cell_to_latlng(c) for c in cells])
D = allr[allr.day == DAY].join(S[["lat", "lon"]], on="sensor_id"); D["gain"] = [gall.get((d, n), np.nan) for d, n in zip(D.day, D.sen_network)]; D["cal"] = D.y_pm25 / D.gain
daily = lambda df, col: df.groupby("sensor_id").agg(v=(col, "mean"), lat=("lat", "first"), lon=("lon", "first")).dropna()
raw_all, raw_ok, cal_ok = daily(D, "y_pm25"), daily(D[D.qa_pm25 == "ok"], "y_pm25"), daily(D[D.qa_pm25 == "ok"], "cal")
city = float(cal_ok.v.median()); lr = np.log(cal_ok.v / city)
grid = {"raw (all readings)": [], "QA-screened (raw)": [], "calibrated": [], "regional + neighbourhood residual": [], "uncertainty (±% , 1 sd)": [], "nearest sensor (km)": []}
s_local2 = 0.30 ** 2                                             # local (non-regional) log variance, from C8's ~±32% at mean
for la, lo in cl:
    grid["raw (all readings)"].append(idw(la, lo, raw_all.lat.values, raw_all.lon.values, raw_all.v.values)[0])
    grid["QA-screened (raw)"].append(idw(la, lo, raw_ok.lat.values, raw_ok.lon.values, raw_ok.v.values)[0])
    v, dmin = idw(la, lo, cal_ok.lat.values, cal_ok.lon.values, cal_ok.v.values); grid["calibrated"].append(v)
    d = km(la, lo, cal_ok.lat.values, cal_ok.lon.values); k = np.argsort(d)[:8]; w = np.exp(-d[k] / L_KM) * 0.35
    grid["regional + neighbourhood residual"].append(city * np.exp((w * lr.values[k]).sum() / (1 + w.sum())))
    rho = np.exp(-d[k].min() / L_KM) * 0.35; grid["uncertainty (±% , 1 sd)"].append(100 * np.sqrt(s_local2 * (1 - rho) + 0.12 ** 2))  # + calibration error
    grid["nearest sensor (km)"].append(dmin)
fig, axes = plt.subplots(2, 3, figsize=(16, 10)); polys = [[(b, a) for a, b in h3.cell_to_boundary(c)] for c in cells]
for ax, (name, vals) in zip(axes.ravel(), grid.items()):
    vals = np.array(vals, float); pc = PolyCollection(polys, array=vals, cmap="magma_r" if "km" not in name and "unc" not in name else "viridis", edgecolor="none")
    if name in ("raw (all readings)", "QA-screened (raw)", "calibrated", "regional + neighbourhood residual"): pc.set_clim(0, np.nanpercentile(np.array(grid["raw (all readings)"], float), 98))
    ax.add_collection(pc); ax.autoscale(); ax.set_aspect("equal"); ax.set_title(name, fontsize=11); ax.set_xticks([]); ax.set_yticks([]); fig.colorbar(pc, ax=ax, shrink=0.7)
    ax.scatter(cal_ok.lon, cal_ok.lat, s=4, c="cyan", lw=0); ax.scatter(S.loc[REFS, "lon"], S.loc[REFS, "lat"], s=40, marker="^", c="lime", edgecolor="k")
fig.suptitle(f"Kanpur PM2.5 daily mean {DAY.date()} (µg/m³) — H3 res-8 cells are a display grid, NOT the measurement resolution\n"
             f"cyan = low-cost sensors (QA ok), green ▲ = CPCB; effective resolution ≈ sensor spacing; city calibrated median {city:.0f}", fontsize=11)
plt.tight_layout(); plt.savefig(f"{OUT}/c5_maps_{DAY.date()}{TAG}.png", dpi=110); plt.close()
G = {k: np.array(v, float) for k, v in grid.items()}
RM = {"day": str(DAY.date()), "cells": int(len(cells)), "city_calibrated_median": round(city, 1),
      "cell_mean": {k: round(float(np.nanmean(v)), 1) for k, v in G.items()}, "cell_p10_p90": {k: [round(float(np.nanpercentile(v, 10)), 1), round(float(np.nanpercentile(v, 90)), 1)] for k, v in G.items()},
      "share_cells_nearest_sensor_gt_3km": round(float((G["nearest sensor (km)"] > 3).mean()), 3)}
R = {"excluded_anchors": EXCL, "question": "Do calibrated low-cost sensors improve spatial PM2.5 estimation beyond regional and reference-only baselines?",
     "dataset": {"path": SNAP, "G2_sha256": sha.get("G2_sensor_hour.parquet")}, "seed": SEED, "decorrelation_km_from_C8": L_KM,
     "truth_A_cpcb_leave_station_out_nov": RA, "truth_B_lowcost_leave_sensor_out": RB, "maps": RM,
     "code_sha": hashlib.sha256(open(__file__, "rb").read()).hexdigest()[:12]}
json.dump(R, open(f"{OUT}/c5_results{TAG}.json", "w"), indent=1, default=str)
with open(f"{OUT}/c5_truth{TAG}.ndjson", "w") as f:
    for _, r in T[common].iterrows(): f.write(json.dumps({"row_id": r.row_id, "y_true": r.y, "station": r.station}) + "\n")
with open(f"{OUT}/c5_predictions{TAG}.ndjson", "w") as f:
    for _, r in T[common].iterrows():
        for m in MODELS: f.write(json.dumps({"row_id": r.row_id, "model": m, "y_pred": float(r[m])}) + "\n")
json.dump({"task_type": "regression", "objective": "spatial_pollution", "estimand": "ambient_pm25_at_location", "truth_set": "cpcb_reference_leave_station_out",
           "availability": "operational", "models": MODELS, "group_by": ["station"], "ablation_baseline": "regional_lc_cal",
           "dataset_refs": [{"id": "G2_sensor_hour.parquet", "sha256": "sha256:" + sha.get("G2_sensor_hour.parquet", "")}],
           "split": {"kind": "leave-station-out + chronological", "train": ["2026-10-07", "2026-10-31"], "test": ["2026-11-01", "2026-11-30"]},
           "exclusion_policy": "held-out station and all calibration pairs near it excluded", "code_version": "run_c5.py@" + R["code_sha"], "seed": SEED},
          open(f"{OUT}/c5_config{TAG}.json", "w"), indent=1)
print("A common", RA["common_rows"]); [print(f"  {m:24s} {v}") for m, v in sorted(RA["overall"].items(), key=lambda kv: kv[1]["mae"])]
print("by station", RA["by_station"]); print("B", RB); print("maps", RM)
