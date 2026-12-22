"""C8 — maximising the value of independent physical measurements in Kanpur (Gate 4).

Reproduces every number in c8_report.md. Offline, reads only the immutable snapshot, writes only to this folder.
Run:  aq-venv/bin/python -W ignore run_c8.py
Sections: P1 spatial structure, P2 fixed reference placement, P3 mobile reference (simulation calibrated on
measured gain behaviour), P4 leave-one-station-out, P5 sensor-maintenance inspection ranking (as of 2026-11-30).
"""
import hashlib, json, os, sys
import numpy as np, pandas as pd, h3
from scipy.optimize import curve_fit
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SEED = 20261220
OUT = os.path.dirname(os.path.abspath(__file__))
SNAP = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v2-post-recovery-20261220"
rng0 = np.random.default_rng(SEED)
R = {}  # results


def sha(fn):
    for line in open(f"{SNAP}/SHA256SUMS"):
        h, f = line.split()
        if f == fn:
            return "sha256:" + h
    raise KeyError(fn)


def code_hash():
    return "sha256:" + hashlib.sha256(open(__file__, "rb").read()).hexdigest()


def pop_hash(ids):
    h = hashlib.sha256()
    for r in sorted(str(x) for x in ids):
        h.update(r.encode()); h.update(b"\n")
    return "sha256:" + h.hexdigest()


# ---------------------------------------------------------------- load
sen = pd.read_parquet(f"{SNAP}/sensors.parquet")
G2 = pd.read_parquet(f"{SNAP}/G2_sensor_hour.parquet", columns=[
    "sensor_id", "hour_utc", "y_pm25", "qa_pm25", "qa_flags", "sen_network", "sen_location_key", "sen_nearest_ref",
    "sen_nearest_ref_km", "reg_cams_pm25"])
cells = pd.read_parquet(f"{SNAP}/G3_cell_hour_res8.parquet", columns=["cell"]).cell.unique()
LAT0, LON0 = 26.45, 80.30
KX, KY = 111.32 * np.cos(np.radians(LAT0)), 110.574


def xy(lat, lon):
    return np.c_[(np.asarray(lon) - LON0) * KX, (np.asarray(lat) - LAT0) * KY]


cell_ll = np.array([h3.cell_to_latlng(c) for c in cells])
CXY = xy(cell_ll[:, 0], cell_ll[:, 1])
sen["x"], sen["y"] = xy(sen.lat, sen.lon).T
REFS = sen[sen.reference_grade].sensor_id.tolist()
REFXY = sen.set_index("sensor_id").loc[REFS, ["x", "y"]].values
LC = sen[~sen.reference_grade].reset_index(drop=True)
LCXY = LC[["x", "y"]].values
R["inputs"] = {"n_cells_aoi": int(len(cells)), "n_lowcost_sensors": int(len(LC)),
               "n_lowcost_in_aoi": int(LC.in_aoi.sum()), "refs": REFS}

# ---------------------------------------------------------------- P1 spatial structure
P1_START, P1_END = pd.Timestamp("2026-10-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")
ok = G2[(G2.qa_pm25 == "ok") & (G2.y_pm25 > 0) & (G2.hour_utc >= P1_START) & (G2.hour_utc < P1_END)].copy()
ok["ly"] = np.log(ok.y_pm25)
p1 = {}
BINS = [0.001, 1, 2, 3, 5, 7.5, 10, 15, 25, 100]
p1_anom = {}


def bin_stats(dd, val, sensors_ids, nboot=300, rng=None):
    """bin means of `val` over pairs, bootstrap over sensors (pairs are not independent)."""
    dd = dd.copy()
    dd["bin"] = np.where(dd.coloc, -1, np.digitize(dd.d, BINS) - 1)
    labels = {-1: "co-located (same site)"}
    for b in range(len(BINS) - 1):
        labels[b] = f"{BINS[b]:g}-{BINS[b+1]:g} km" if b else f"0-{BINS[1]:g} km"
    point = dd.groupby("bin")[val].agg(["mean", "size"])
    point["dmean"] = dd.groupby("bin").d.mean()
    ids = np.array(sensors_ids)
    boots = []
    for _ in range(nboot):
        s = rng.choice(ids, len(ids), replace=True)
        w = pd.Series(s).value_counts()
        wi = dd.i.map(w).fillna(0).values * dd.j.map(w).fillna(0).values
        g = pd.DataFrame({"bin": dd.bin, "v": dd[val] * wi, "w": wi}).groupby("bin").sum()
        boots.append(g.v / g.w.replace(0, np.nan))
    B = pd.concat(boots, axis=1)
    point["lo"], point["hi"] = B.quantile(0.05, axis=1), B.quantile(0.95, axis=1)
    point["label"] = [labels[b] for b in point.index]
    return point, B


def expo(h, a, L, b):
    return a * np.exp(-h / L) + b


for net in ["aurassure", "airveda"]:
    o = ok[ok.sen_network == net].copy()
    med = o.groupby("hour_utc").ly.agg(["median", "size"])
    good_h = med.index[med["size"] >= 10]
    o = o[o.hour_utc.isin(good_h)]
    o["r"] = o.ly - o.hour_utc.map(med["median"])
    cnt = o.groupby("sensor_id").size()
    keep = cnt.index[cnt >= 200]
    o = o[o.sensor_id.isin(keep)]
    persist = o.groupby("sensor_id").r.median()
    o["a"] = o.r - o.sensor_id.map(persist)
    o["day"] = o.hour_utc.dt.floor("D")
    W = o.pivot_table(index="hour_utc", columns="sensor_id", values="a")
    Wd = o.groupby(["day", "sensor_id"]).a.mean().unstack()
    Wd = Wd.where(o.groupby(["day", "sensor_id"]).size().unstack() >= 12)
    s_ = sen.set_index("sensor_id").loc[W.columns]
    ids = list(W.columns)
    rows = []
    M = W.values; Md = Wd[ids].values
    for ii in range(len(ids)):
        for jj in range(ii + 1, len(ids)):
            m = ~np.isnan(M[:, ii]) & ~np.isnan(M[:, jj])
            if m.sum() < 200:
                continue
            md = ~np.isnan(Md[:, ii]) & ~np.isnan(Md[:, jj])
            dist = float(np.hypot(*(s_.iloc[ii][["x", "y"]].values - s_.iloc[jj][["x", "y"]].values)))
            rows.append(dict(i=ids[ii], j=ids[jj], d=dist, n=int(m.sum()),
                             coloc=s_.iloc[ii].location_key == s_.iloc[jj].location_key,
                             rho=np.corrcoef(M[m, ii], M[m, jj])[0, 1],
                             rho_day=np.corrcoef(Md[md, ii], Md[md, jj])[0, 1] if md.sum() >= 10 else np.nan,
                             gam_persist=0.5 * (persist[ids[ii]] - persist[ids[jj]]) ** 2))
    pr = pd.DataFrame(rows)
    rng = np.random.default_rng(SEED)
    res = {"n_sensors": len(ids), "n_pairs": len(pr), "n_hours": int(len(good_h)),
           "period": [str(o.hour_utc.min()), str(o.hour_utc.max())],
           "var_hourly_anomaly": float(np.nanvar(M)), "var_daily_anomaly": float(np.nanvar(Md)),
           "var_persistent_offset": float(persist[ids].var())}
    for val in ["rho", "rho_day", "gam_persist"]:
        dd = pr.dropna(subset=[val])
        pt, B = bin_stats(dd, val, ids, rng=rng)
        res[val] = [dict(bin=r.label, n_pairs=int(r["size"]), mean_km=round(r.dmean, 2), value=round(r["mean"], 3),
                         lo90=round(r.lo, 3), hi90=round(r.hi, 3)) for _, r in pt.iterrows()]
        if val in ("rho", "rho_day"):
            nc = pt[pt.index >= 0]
            # fit a*exp(-h/L)+b to the binned means (each bootstrap replicate too)
            def fit(y):
                try:
                    p, _ = curve_fit(expo, nc.dmean.values, y, p0=[0.3, 3, 0.0],
                                     bounds=([0, 0.2, -0.5], [1.5, 200, 0.8]), maxfev=20000)
                    return p
                except Exception:
                    return [np.nan] * 3
            pfit = fit(nc["mean"].values)
            bp = np.array([fit(B.loc[nc.index, c].values) for c in B.columns if B.loc[nc.index, c].notna().all()])
            res[val + "_fit"] = {"a": round(pfit[0], 3), "L_km": round(pfit[1], 2), "b": round(pfit[2], 3),
                                 "L_km_90ci": [round(np.nanquantile(bp[:, 1], 0.05), 2), round(np.nanquantile(bp[:, 1], 0.95), 2)],
                                 "a_90ci": [round(np.nanquantile(bp[:, 0], 0.05), 3), round(np.nanquantile(bp[:, 0], 0.95), 3)],
                                 "share_boot_L_at_bound": round(float(np.mean((bp[:, 1] > 150) | (bp[:, 1] < 0.25))), 3),
                                 "rho_0plus": round(pfit[0] + pfit[2], 3)}
            co = pt.loc[-1] if -1 in pt.index else None
            res[val + "_coloc"] = None if co is None else round(co["mean"], 3)
    p1[net] = res
    p1_anom[net] = (W, Wd, persist)
R["P1_spatial"] = p1

# covariance model for the hourly residual field (Aurassure: only network spanning Oct-Nov with CPCB overlap)
A = p1["aurassure"]
V = A["var_hourly_anomaly"]
fit = A["rho_fit"]
rho_co = A["rho_coloc"] if A["rho_coloc"] is not None else 1.0
L_hat = fit["L_km"]; L_lo, L_hi = fit["L_km_90ci"]
s2 = V * fit["a"]                          # spatially structured (exponential) part
inst = V * max(1 - rho_co, 0.0)            # low-cost instrument noise (co-located disagreement)
micro = V * max(rho_co - fit["rho_0plus"], 0.0)  # sub-km / site variability + regional constant
REF_NUG = 0.10 ** 2                        # ASSUMPTION: CPCB hourly error ~10 % (log sd 0.10)
COV = {"V_total_hourly_log": V, "s2_structured": s2, "L_km": L_hat, "L_km_90ci": [L_lo, L_hi],
       "inst_lowcost": inst, "micro_unresolved": micro, "ref_nugget_assumed": REF_NUG,
       "prior_sd_structured": float(np.sqrt(s2))}
R["covariance_model"] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in COV.items()}


def ok_var(obs, nug, T, L=None, s2_=None):
    """ordinary-kriging variance of the structured field at targets T (exp covariance)."""
    L = L or COV["L_km"]; s2_ = s2_ or COV["s2_structured"]
    n = len(obs)
    D = np.hypot(*(obs[:, None, :] - obs[None, :, :]).transpose(2, 0, 1))
    K = s2_ * np.exp(-D / L) + np.diag(nug)
    A_ = np.ones((n + 1, n + 1)); A_[:n, :n] = K; A_[n, n] = 0
    k = s2_ * np.exp(-np.hypot(*(obs[:, None, :] - T[None, :, :]).transpose(2, 0, 1)) / L)
    Bm = np.vstack([k, np.ones((1, len(T)))])
    X = np.linalg.solve(A_, Bm)
    return np.maximum(s2_ - (Bm * X).sum(0), 0)


def metrics(newxy, L=None):
    allr = np.vstack([REFXY, newxy]) if len(newxy) else REFXY
    v = ok_var(allr, np.full(len(allr), REF_NUG), CXY, L=L)
    sd = np.sqrt(v)
    dmin = np.hypot(*(LCXY[:, None, :] - allr[None, :, :]).transpose(2, 0, 1)).min(1)
    out = {"mean_sd": float(sd.mean()), "p90_sd": float(np.quantile(sd, 0.9))}
    for d in (1, 2, 3):
        out[f"cov{d}km"] = int((dmin <= d).sum())
        out[f"cov{d}km_aoi"] = int(((dmin <= d) & LC.in_aoi.values).sum())
    return out


# ---------------------------------------------------------------- P2 placement
CAND = np.vstack([CXY, LCXY[LC.in_aoi.values]])  # candidate sites: AOI cell centres + in-AOI low-cost sites
cand_label = [f"cell:{c}" for c in cells] + [f"site:{s}" for s in LC[LC.in_aoi].sensor_id]


def greedy(score_fn, k_max=6):
    chosen = []
    for _ in range(k_max):
        best, bi = None, None
        for ci in range(len(CAND)):
            if ci in chosen:
                continue
            s = score_fn(chosen + [ci])
            if best is None or s < best:
                best, bi = s, ci
        chosen.append(bi)
    return chosen


def mean_var(idx, L=None):
    allr = np.vstack([REFXY, CAND[idx]])
    return ok_var(allr, np.full(len(allr), REF_NUG), CXY, L=L).mean()


def coverage_score(d):
    def f(idx):
        allr = np.vstack([REFXY, CAND[idx]])
        dmin = np.hypot(*(LCXY[:, None, :] - allr[None, :, :]).transpose(2, 0, 1)).min(1)
        return -(dmin <= d).sum() + 1e-3 * mean_var(idx)   # tie-break on variance
    return f


def kmeans_fixed(k, rng, iters=60):
    if k == 0:
        return np.zeros((0, 2))
    C = CXY[rng.choice(len(CXY), k, replace=False)]
    for _ in range(iters):
        allc = np.vstack([REFXY, C])
        lab = np.hypot(*(CXY[:, None, :] - allc[None, :, :]).transpose(2, 0, 1)).argmin(1)
        for j in range(k):
            m = lab == 3 + j
            if m.any():
                C[j] = CXY[m].mean(0)
    snap = np.hypot(*(C[:, None, :] - CXY[None, :, :]).transpose(2, 0, 1)).argmin(1)
    return CXY[snap]


strategies = {}
strategies["current_3"] = {0: metrics(np.zeros((0, 2)))}
rng = np.random.default_rng(SEED)
strategies["random"] = {}
for k in range(1, 7):
    draws = [metrics(CXY[rng.choice(len(CXY), k, replace=False)]) for _ in range(200)]
    m = {key: float(np.mean([d_[key] for d_ in draws])) for key in draws[0]}
    m["mean_sd_90range"] = [float(np.quantile([d_["mean_sd"] for d_ in draws], q)) for q in (0.05, 0.95)]
    strategies["random"][k] = m
strategies["kmeans"] = {}
for k in range(1, 7):
    best = min((kmeans_fixed(k, np.random.default_rng(SEED + r)) for r in range(10)),
               key=lambda C: ok_var(np.vstack([REFXY, C]), np.full(3 + k, REF_NUG), CXY).mean())
    strategies["kmeans"][k] = metrics(best) | {"sites": [[round(float(a), 2), round(float(b), 2)] for a, b in best]}
gv = greedy(lambda idx: mean_var(idx))
strategies["greedy_variance"] = {k: metrics(CAND[gv[:k]]) | {"sites": [cand_label[i] for i in gv[:k]]} for k in range(1, 7)}
for d in (1, 2, 3):
    gc = greedy(coverage_score(d))
    strategies[f"greedy_coverage_{d}km"] = {k: metrics(CAND[gc[:k]]) | {"sites": [cand_label[i] for i in gc[:k]]} for k in range(1, 7)}
# sensitivity of the variance-greedy choice to the decorrelation length
sens = {}
for tag, L in [("L_lo", L_lo), ("L_hi", min(L_hi, 60))]:
    g_ = greedy(lambda idx: mean_var(idx, L=L))
    sens[tag] = {"L_km": L, "k6_sites": [cand_label[i] for i in g_],
                 "k6_mean_sd_own": float(np.sqrt(ok_var(np.vstack([REFXY, CAND[g_]]), np.full(9, REF_NUG), CXY, L=L)).mean()),
                 "k6_mean_sd_current": float(np.sqrt(ok_var(REFXY, np.full(3, REF_NUG), CXY, L=L)).mean()),
                 "k6_mean_sd_using_central_choice": float(np.sqrt(ok_var(np.vstack([REFXY, CAND[gv]]), np.full(9, REF_NUG), CXY, L=L)).mean())}
R["P2_placement"] = {"strategies": strategies, "sensitivity_L": sens,
                     "note": "unweighted over AOI cells (no population layer in the snapshot); SD in log units of the hourly residual field (x100 ~ %)"}

# map
fig, ax = plt.subplots(figsize=(8, 7))
sd_now = np.sqrt(ok_var(REFXY, np.full(3, REF_NUG), CXY))
sc = ax.scatter(cell_ll[:, 1], cell_ll[:, 0], c=sd_now, s=9, cmap="viridis", marker="h")
plt.colorbar(sc, label="predictive SD, current 3 refs (log units)")
ax.scatter(LC.lon, LC.lat, s=10, c="#888", label="low-cost sensors")
ax.scatter(sen[sen.reference_grade].lon, sen[sen.reference_grade].lat, s=120, marker="^", c="k", label="CPCB (current)")


def inv(xy_):
    return xy_[:, 1] / KY + LAT0, xy_[:, 0] / KX + LON0


la, lo = inv(CAND[gv]); ax.scatter(lo, la, s=110, marker="*", c="#d62728", label="greedy-variance k=6")
for i, (a_, b_) in enumerate(zip(lo, la)):
    ax.annotate(str(i + 1), (a_, b_), textcoords="offset points", xytext=(4, 4), fontsize=8, color="#d62728")
gc2 = greedy(coverage_score(2))
la, lo = inv(CAND[gc2]); ax.scatter(lo, la, s=70, marker="s", facecolors="none", edgecolors="#1f77b4", lw=1.5, label="greedy-coverage(2 km) k=6")
ax.set_xlim(80.13, 80.50); ax.set_ylim(26.33, 26.62); ax.set_xlabel("lon"); ax.set_ylabel("lat")
ax.legend(loc="lower left", fontsize=8); ax.set_title("C8: proposed ADDITIONAL references (model-based, not a recommendation)")
fig.tight_layout(); fig.savefig(f"{OUT}/c8_placement_map.png", dpi=130); plt.close(fig)

# ---------------------------------------------------------------- P3 calibration behaviour (measured) + mobile sim
ref = G2[(G2.sen_network == "caaqms") & (G2.qa_pm25 == "ok") & (G2.y_pm25 > 0)][["sensor_id", "hour_utc", "y_pm25"]]
ref = ref.rename(columns={"sensor_id": "sen_nearest_ref", "y_pm25": "ref"})
near = G2[(G2.qa_pm25 == "ok") & (G2.y_pm25 > 0) & (G2.sen_network == "aurassure") & (G2.sen_nearest_ref_km <= 2.0)]
pp = near.merge(ref, on=["sen_nearest_ref", "hour_utc"])
pp["lr"] = np.log(pp.y_pm25) - np.log(pp.ref)
pp["day"] = pp.hour_utc.dt.floor("D")
dg = pp.groupby(["sensor_id", "day"]).lr.agg(["median", "size"])
dg = dg[dg["size"] >= 12]["median"].unstack(0).sort_index()
dg = dg.reindex(pd.date_range(dg.index.min(), dg.index.max(), freq="D"))   # regular daily grid: lag = days
STEP = pd.Timestamp("2026-11-03", tz="UTC")
cal_ids = list(dg.columns)
# two-way decomposition: x_s(t) = alpha_s + c(t) + dev_s(t)   (c = common drift, dev = individual drift + noise)
alpha = dg.mean() * 0
for _ in range(50):
    c_t = (dg - alpha).mean(1)
    alpha = (dg.sub(c_t, axis=0)).mean()
c_t = (dg - alpha).mean(1)
dev = dg.sub(c_t, axis=0) - alpha
pre = slice(STEP - pd.Timedelta(days=7), STEP - pd.Timedelta(days=1)); post = slice(STEP, STEP + pd.Timedelta(days=6))
step_common = float(c_t.loc[post].mean() - c_t.loc[pre].mean())
steps = dg.loc[post].mean() - dg.loc[pre].mean()
step_ind = dev.loc[post].mean() - dev.loc[pre].mean()


def vgram(df, lags=range(1, 15)):
    """mean squared lag-k difference over a regular daily frame, excluding pairs spanning the 3 Nov step."""
    out = {}
    df = df.to_frame() if isinstance(df, pd.Series) else df
    for lag in lags:
        a, b = df.values[:-lag], df.values[lag:]
        span = ((df.index[:-lag] < STEP) & (df.index[lag:] >= STEP))[:, None]
        m = ~np.isnan(a) & ~np.isnan(b) & ~span
        out[lag] = (float(np.mean((b - a)[m] ** 2)), int(m.sum()))
    return out


def rw_fit(v, kmax=10):
    k = np.array([x for x in v if x <= kmax]); y = np.array([v[x][0] for x in k])
    slope, icpt = np.polyfit(k, y, 1)
    return max(slope, 1e-5), max(icpt / 2, 1e-4)    # E[(x_{t+k}-x_t)^2] = k q + 2 r


vg = vgram(dg); q_hat, r_far = rw_fit(vg)
vg_c = vgram(c_t); q_c, r_c = rw_fit(vg_c)
vg_i = vgram(dev); q_i, r_i = rw_fit(vg_i)
per_q = {s_: rw_fit(vgram(dev[s_]))[0] for s_ in cal_ids}
# truly co-located noise: Airveda 16 m from FTI (Oct only)
av = G2[(G2.sensor_id == "idss-1203260031") & (G2.qa_pm25 == "ok") & (G2.y_pm25 > 0)].merge(ref, on=["sen_nearest_ref", "hour_utc"])
av["lr"] = np.log(av.y_pm25) - np.log(av.ref); av["day"] = av.hour_utc.dt.floor("D")
avd = av.groupby("day").lr.agg(["median", "size"]); avd = avd[avd["size"] >= 12]["median"].sort_index()
avd = avd.reindex(pd.date_range(avd.index.min(), avd.index.max(), freq="D"))
q_av, r_co = rw_fit(vgram(avd, range(1, 8)), kmax=7)
# measured staleness curve (out-of-sample error of a k-day-old daily calibration)
stale = {}
for k in (1, 3, 7, 14, 21):
    e_all, e_ns = [], []
    for s_ in cal_ids:
        g = dg[s_].dropna()
        for t in g.index:
            prev = g[g.index <= t - pd.Timedelta(days=k)]
            if len(prev) == 0:
                continue
            e = g[t] - prev.iloc[-1]
            e_all.append(e)
            if not (prev.index[-1] < STEP <= t):
                e_ns.append(e)
    stale[k] = {"rmse_all": float(np.sqrt(np.mean(np.square(e_all)))), "rmse_not_spanning_step": float(np.sqrt(np.mean(np.square(e_ns)))),
                "n": len(e_all), "model_rmse": float(np.sqrt(2 * r_far + k * q_hat))}
P3m = {"sensors": cal_ids, "n_sensor_days": int(dg.notna().sum().sum()), "period": [str(dg.index.min()), str(dg.index.max())],
       "q_per_day_total": q_hat, "r_obs_total": r_far, "q_common": q_c, "r_common": r_c, "q_individual": q_i, "r_individual": r_i,
       "r_obs_1to2km": r_i, "r_obs_colocated_airveda16m": r_co, "q_airveda16m_oct": q_av,
       "q_individual_per_sensor": per_q, "sensor_offsets_alpha": alpha.round(3).to_dict(),
       "step_total_per_sensor": steps.round(3).to_dict(), "step_mean": step_common, "step_sd": float(step_ind.std()),
       "between_sensor_gain_sd": float(alpha.std()),
       "variogram_total": {int(k): [round(v[0], 4), v[1]] for k, v in vg.items()},
       "variogram_common": {int(k): [round(v[0], 4), v[1]] for k, v in vg_c.items()},
       "variogram_individual": {int(k): [round(v[0], 4), v[1]] for k, v in vg_i.items()}, "staleness": stale}
R["P3_calibration_measured"] = P3m

# simulation
NS = len(LC); DAYS = 120; STEP_DAY = 27
d_ref = np.hypot(*(LCXY[:, None, :] - REFXY[None, :, :]).transpose(2, 0, 1)).min(1)
anchored = d_ref <= 2.0
q_arr = np.array(list(per_q.values()))
lq_mu, lq_sd = np.log(q_arr).mean(), max(np.log(q_arr).std(), 0.3)
Q_C = P3m["q_common"]        # measured (6 Aurassure sensors <=2 km of CPCB)
Q_I_MEAN = P3m["q_individual"]
SIG_E = np.sqrt(p1["aurassure"]["var_daily_anomaly"])   # day-to-day consensus residual noise (drift evidence)
order_geo = np.lexsort((LCXY[:, 0], np.round(LCXY[:, 1] / 2)))  # serpentine-ish route order


def simulate(policy, seed, step_sd=None):
    step_sd = P3m["step_sd"] if step_sd is None else step_sd
    rng = np.random.default_rng(seed)
    qi = np.exp(rng.normal(lq_mu, lq_sd, NS)) * (Q_I_MEAN / np.exp(lq_mu + lq_sd ** 2 / 2))
    c, u = 0.0, rng.normal(0, P3m["between_sensor_gain_sd"], NS)
    # filter: state [c, u_1..u_N]; initial calibration at deployment with error sd 0.05 (ASSUMPTION)
    n = NS + 1
    mu = np.zeros(n); mu[1:] = u + rng.normal(0, 0.05, NS)
    P = np.diag(np.r_[1e-4, np.full(NS, 0.05 ** 2)])
    Qf = np.diag(np.r_[Q_C, np.full(NS, Q_I_MEAN)])
    errs, km = [], 0.0
    last_visit_mean = np.zeros(NS); hist = [[] for _ in range(NS)]
    cur, pos, stay = None, None, 0
    for t in range(DAYS):
        c += rng.normal(0, np.sqrt(Q_C)); u += rng.normal(0, np.sqrt(qi))
        if t == STEP_DAY:
            c += P3m["step_mean"]; u += rng.normal(0, step_sd, NS) if step_sd > 0 else 0.0
        P = P + Qf                                         # predict
        dres = u + rng.normal(0, SIG_E, NS)                # observable consensus residual (drift evidence)
        for i in range(NS):
            hist[i].append(dres[i])
        # choose mobile site
        if policy == "fixed_only":
            site = None
        elif policy.endswith("weekly") and stay > 0:
            site = cur; stay -= 1
        else:
            if policy.startswith("rotation"):
                site = order_geo[(t if policy == "rotation_daily" else t // 7) % NS]
            elif policy.startswith("targeted_var"):
                site = int(np.argmax(np.diag(P)[1:] + np.diag(P)[0]))
            else:  # targeted drift evidence: change of consensus residual since last visit
                ev = np.array([abs(np.mean(h[-7:]) - last_visit_mean[i]) / (SIG_E / np.sqrt(min(7, len(h)))) for i, h in enumerate(hist)])
                ev += 0.5 * np.sqrt(np.diag(P)[1:] / Q_I_MEAN) / 10   # small tie-break toward staleness
                site = int(np.argmax(ev))
            cur = site; stay = 6 if policy.endswith("weekly") else 0
        if site is not None and pos is not None:
            km += float(np.hypot(*(LCXY[site] - LCXY[pos])))
        pos = site if site is not None else pos
        # score BEFORE today's observations update the filter (out-of-sample); exclude today's visited site
        est = mu[0] + mu[1:]
        truth = c + u
        m = np.ones(NS, bool)
        if site is not None:
            m[site] = False
        errs.append(np.sqrt(np.mean((est - truth)[m] ** 2)))
        # observations: fixed refs (anchored sensors, 1-2 km mismatch) and mobile co-location
        obs = [(i, P3m["r_obs_total"]) for i in np.where(anchored)[0]]
        if site is not None:
            obs.append((site, P3m["r_obs_colocated_airveda16m"]))
            last_visit_mean[site] = np.mean(hist[site][-7:])
        for i, rr in obs:
            y = c + u[i] + rng.normal(0, np.sqrt(rr))
            h = np.zeros(n); h[0] = 1; h[1 + i] = 1
            S = h @ P @ h + rr
            Kg = P @ h / S
            mu = mu + Kg * (y - h @ mu)
            P = P - np.outer(Kg, h @ P)
    return np.array(errs), km


POL = ["fixed_only", "rotation_daily", "rotation_weekly", "targeted_var_daily", "targeted_drift_daily", "targeted_drift_weekly"]
NREP = 30
sim = {}
curves = {}
for p in POL:
    E, K = [], []
    for r in range(NREP):
        e, km = simulate(p, SEED + r); E.append(e); K.append(km)
    E = np.array(E); curves[p] = E
    sim[p] = {"rmse_day30": float(E[:, 30].mean()), "rmse_day60": float(E[:, 60].mean()), "rmse_day119": float(E[:, 119].mean()),
              "rmse_mean_days30_119": float(E[:, 30:].mean()),
              "rmse_mean_days30_119_90ci": [float(np.quantile(E[:, 30:].mean(1), 0.05)), float(np.quantile(E[:, 30:].mean(1), 0.95))],
              "rmse_day_after_step": float(E[:, STEP_DAY + 1].mean()), "travel_km_total": float(np.mean(K))}
sens3 = {}
for p in ["fixed_only", "rotation_daily", "targeted_drift_daily"]:
    E = np.array([simulate(p, SEED + r, step_sd=0.0)[0] for r in range(NREP)])
    sens3[p] = {"rmse_mean_days30_119": float(E[:, 30:].mean()), "rmse_day119": float(E[:, 119].mean())}
R["P3_mobile_sim"] = {"policies": sim, "sensitivity_no_individual_step": sens3, "n_sensors": NS, "n_anchored_within_2km": int(anchored.sum()), "days": DAYS,
                      "step_day": STEP_DAY, "reps": NREP,
                      "assumptions": {"Q_common": Q_C, "Q_individual_mean": Q_I_MEAN, "q_lognormal_sd": lq_sd,
                                      "initial_cal_error_sd": 0.05, "drift_evidence_noise_sd": SIG_E,
                                      "filter_uses_pooled_q": True}}
fig, ax = plt.subplots(figsize=(8, 4.5))
for p in POL:
    ax.plot(curves[p].mean(0) * 100, label=p)
ax.axvline(STEP_DAY, ls=":", c="k"); ax.set_xlabel("simulated day"); ax.set_ylabel("network calibration RMSE (% gain)")
ax.set_title("C8 SIMULATION: out-of-sample calibration error by mobile-reference policy"); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(f"{OUT}/c8_mobile_sim.png", dpi=130); plt.close(fig)

# ---------------------------------------------------------------- P4 leave-one-station-out (measured)
st = G2[(G2.sen_network == "caaqms") & (G2.qa_pm25 == "ok") & (G2.y_pm25 > 0)].pivot_table(index="hour_utc", columns="sensor_id", values="y_pm25")
cams = G2.groupby("hour_utc").reg_cams_pm25.first()
st = st.dropna()
loso = {}
truth_rows, pred_rows = [], []
short = {s_: s_.replace("idss-caaqms_", "").replace("_kanpur_uppcb", "") for s_ in REFS}
aur = ok[ok.sen_network == "aurassure"].groupby("hour_utc").y_pm25.median()
for s_ in REFS:
    others = [o for o in REFS if o != s_]
    pred = np.exp(np.log(st[others]).mean(1))
    city3 = np.exp(np.log(st[REFS]).mean(1)); city2 = pred
    lerr = np.log(pred) - np.log(st[s_])
    m2 = metrics(np.zeros((0, 2)))
    # coverage and variance with this station removed
    keep = [i for i, r_ in enumerate(REFS) if r_ != s_]
    v = ok_var(REFXY[keep], np.full(2, REF_NUG), CXY)
    dmin = np.hypot(*(LCXY[:, None, :] - REFXY[keep][None, :, :]).transpose(2, 0, 1)).min(1)
    # regional calibration factor: daily median of aurassure-network-median / city mean
    h = st.index.intersection(aur.index)
    f3 = (np.log(aur[h]) - np.log(city3[h])).groupby(h.floor("D")).median()
    f2 = (np.log(aur[h]) - np.log(city2[h])).groupby(h.floor("D")).median()
    loso[short[s_]] = {"hours": int(len(st)), "predict_dropped_from_other2_rmse_ug": float(np.sqrt(np.mean((pred - st[s_]) ** 2))),
                       "predict_dropped_mae_log": float(np.mean(np.abs(lerr))), "predict_dropped_bias_log": float(lerr.mean()),
                       "cams_vs_dropped_mae_log": float(np.mean(np.abs(np.log(cams.reindex(st.index)) - np.log(st[s_])))),
                       "city_mean_change_median_abs_pct": float(100 * np.median(np.abs(city2 / city3 - 1))),
                       "city_mean_change_p90_abs_pct": float(100 * np.quantile(np.abs(city2 / city3 - 1), 0.9)),
                       "regional_cal_factor_change_daily_mean_abs_pct": float(100 * np.mean(np.abs(np.exp(f2 - f3) - 1))),
                       "model_sd_at_dropped_station": float(np.sqrt(ok_var(REFXY[keep], np.full(2, REF_NUG), REFXY[[REFS.index(s_)]])[0] + COV["micro_unresolved"] + REF_NUG)),
                       "mean_sd": float(np.sqrt(v).mean()), "p90_sd": float(np.quantile(np.sqrt(v), 0.9)),
                       **{f"cov{d}km": int((dmin <= d).sum()) for d in (1, 2, 3)}}
    for t, yv in st[s_].items():
        rid = f"{short[s_]}@{t.strftime('%Y-%m-%dT%H')}"
        truth_rows.append({"row_id": rid, "y_true": float(yv), "station": short[s_]})
        pred_rows.append({"row_id": rid, "model": "other_two_geomean", "y_pred": round(float(pred[t]), 2)})
        nearest = others[int(np.argmin([np.hypot(*(REFXY[REFS.index(o)] - REFXY[REFS.index(s_)])) for o in others]))]
        pred_rows.append({"row_id": rid, "model": "nearest_other_station", "y_pred": float(st.loc[t, nearest])})
        if not np.isnan(cams.get(t, np.nan)):
            pred_rows.append({"row_id": rid, "model": "cams_raw", "y_pred": float(cams[t])})
R["P4_loso"] = {"stations": loso, "all_three": metrics(np.zeros((0, 2))), "eval_rows": len(truth_rows),
                "eval_hash": pop_hash([t["row_id"] for t in truth_rows]),
                "station_pair_km": {f"{short[a]}-{short[b]}": round(float(np.hypot(*(REFXY[i] - REFXY[j]))), 2)
                                    for i, a in enumerate(REFS) for j, b in enumerate(REFS) if i < j}}
with open(f"{OUT}/c8_loso_truth.ndjson", "w") as f:
    for r_ in truth_rows:
        f.write(json.dumps(r_) + "\n")
with open(f"{OUT}/c8_loso_predictions.ndjson", "w") as f:
    for r_ in pred_rows:
        f.write(json.dumps(r_) + "\n")

# ---------------------------------------------------------------- P5 inspection ranking (as of 2026-11-30)
ASOF = pd.Timestamp("2026-12-01", tz="UTC")       # end of 30 Nov (UTC)
W0 = ASOF - pd.Timedelta(days=14)
BASE0, BASE1 = pd.Timestamp("2026-10-01", tz="UTC"), pd.Timestamp("2026-10-27", tz="UTC")
NH = 14 * 24
ind = []
# G2 source: Aurassure + Atmos (registry); Airveda from the research workbook (registry lacks Nov Airveda)
g = G2[(G2.hour_utc >= BASE0) & (G2.hour_utc < ASOF) & (G2.sen_network.isin(["aurassure", "atmos"]))].copy()
g["frozen"] = g.qa_flags.fillna("").str.contains("pm25:frozen|pm25:repeat")
rw = pd.read_parquet(f"{SNAP}/research_readings_ist.parquet", columns=["sensor_id", "pm25", "approx_registry_hour_utc"])
rw = rw[rw.sensor_id.isin(LC[LC.network == "airveda"].sensor_id)].rename(columns={"approx_registry_hour_utc": "hour_utc", "pm25": "y_pm25"})
rw = rw[(rw.hour_utc >= BASE0) & (rw.hour_utc < ASOF)].drop_duplicates(["sensor_id", "hour_utc"]).sort_values(["sensor_id", "hour_utc"])
# frozen in the workbook: runs of >= 6 identical consecutive hourly values (same rule as the registry QA)
rw["run"] = (rw.groupby("sensor_id").y_pm25.diff().ne(0) | rw.groupby("sensor_id").hour_utc.diff().ne(pd.Timedelta(hours=1))).cumsum()
rl = rw.groupby("run").y_pm25.transform("size")
rw["frozen"] = rl >= 6
rw["qa_pm25"] = np.where(rw.frozen | (rw.y_pm25 <= 0) | rw.y_pm25.isna(), "suspect", "ok")
rw["sen_network"] = "airveda"


def consensus(df):
    o = df[(df.qa_pm25 == "ok") & (df.y_pm25 > 0)].copy()
    o["ly"] = np.log(o.y_pm25)
    md = o.groupby("hour_utc").ly.agg(["median", "size"])
    o = o[o.hour_utc.map(md["size"]) >= 10]
    o["r"] = o.ly - o.hour_utc.map(md["median"])
    return o


cons = pd.concat([consensus(g[g.sen_network == "aurassure"]), consensus(rw)])
# observability loss if the sensor fails: increase of mean OK variance over cells, low-cost network as observers
act = cons[cons.hour_utc >= W0].sensor_id.unique()
act_idx = [i for i, s_ in enumerate(LC.sensor_id) if s_ in set(act)]
nug_lc = COV["inst_lowcost"] + COV["micro_unresolved"]
obsxy = np.vstack([REFXY, LCXY[act_idx]]); nug = np.r_[np.full(3, REF_NUG), np.full(len(act_idx), nug_lc)]
base_v = ok_var(obsxy, nug, CXY).mean()
loss = {}
for j, i in enumerate(act_idx):
    keep = np.ones(len(obsxy), bool); keep[3 + j] = False
    loss[LC.sensor_id[i]] = float(ok_var(obsxy[keep], nug[keep], CXY).mean() - base_v)
for i in range(len(LC)):          # sensors not active now: observability regained if restored
    if i not in act_idx:
        loss[LC.sensor_id[i]] = float(base_v - ok_var(np.vstack([obsxy, LCXY[i]]), np.r_[nug, nug_lc], CXY).mean())
# expected hours = hours in the window when >= 50 % of that network's sensors reported (network-wide/feed gaps are not sensor faults)
EXP_H = {}
for net, src_ in [("airveda", rw), ("aurassure", g[g.sen_network == "aurassure"])]:
    w_ = src_[src_.hour_utc >= W0]
    nper = w_.groupby("hour_utc").sensor_id.nunique()
    EXP_H[net] = int((nper >= 0.5 * src_.sensor_id.nunique()).sum())
EXP_H["atmos"] = NH
for _, s_ in LC.iterrows():
    sid = s_.sensor_id
    src = rw if s_.network == "airveda" else g
    x = src[src.sensor_id == sid]
    rec = x[x.hour_utc >= W0]
    n_ok = int((rec.qa_pm25 == "ok").sum())
    miss = max(0.0, 1 - n_ok / EXP_H[s_.network])
    frozen_h = int(rec.frozen.sum())
    c = cons[cons.sensor_id == sid]
    cr, cb = c[c.hour_utc >= W0], c[(c.hour_utc >= BASE0) & (c.hour_utc < BASE1)]
    shift = (cr.r.median() - cb.r.median()) if (len(cr) >= 72 and len(cb) >= 72) else np.nan
    dly = cr.groupby(cr.hour_utc.dt.floor("D")).r.median() if len(cr) else pd.Series(dtype=float)
    instab = float(dly.diff().abs().median()) if len(dly) >= 5 else np.nan
    level = float(cr.r.median()) if len(cr) >= 72 else np.nan
    okx = x[x.qa_pm25 == "ok"]
    last_ok = okx.hour_utc.max() if len(okx) else pd.NaT
    days_since_ok = float((ASOF - last_ok) / pd.Timedelta(days=1)) if pd.notna(last_ok) else np.nan
    ind.append(dict(sensor_id=sid, network=s_.network, lat=s_.lat, lon=s_.lon, in_aoi=bool(s_.in_aoi),
                    evidence_source="research workbook (separate source)" if s_.network == "airveda" else "registry G2",
                    ok_hours_14d=n_ok, missing_share_14d=round(miss, 3), frozen_hours_14d=frozen_h,
                    consensus_level_log=level, deviation_shift_log=shift, daily_jump_log=instab,
                    calib_anchor=bool(d_ref[_] <= 2.0), days_since_last_ok=days_since_ok, obs_loss=loss.get(sid, np.nan)))
I = pd.DataFrame(ind)
clip = lambda v: np.clip(v, 0, 1)
I["S_missing"] = clip((I.missing_share_14d - 0.10) / 0.60)                       # >10 % missing starts to count; 70 % = max
I["S_frozen"] = clip(I.frozen_hours_14d / 24)                                     # 24 frozen hours in 14 d = max
I["S_deviation"] = clip((I.deviation_shift_log.abs() - 0.15) / 0.35)              # >~16 % shift vs own Oct baseline
I["S_instability"] = clip((I.daily_jump_log - 0.08) / 0.17)                       # median day-to-day jump
low_ev = I.deviation_shift_log.isna()
I["evidence"] = np.where(low_ev, "low (deviation not computable)", "ok")
I.loc[low_ev, "S_deviation"] = 0.5 * (I.missing_share_14d[low_ev] < 0.99)         # unknown -> 0.5 unless fully offline
I.loc[I.S_instability.isna(), "S_instability"] = 0.5 * (I.missing_share_14d[I.S_instability.isna()] < 0.99)
I["severity"] = 0.30 * I.S_missing + 0.25 * I.S_frozen + 0.25 * I.S_deviation + 0.20 * I.S_instability
# a sensor with no usable data at all has lost all its value: floor its severity at 0.6 (check the feed remotely first)
I.loc[I.missing_share_14d >= 0.99, "severity"] = I.loc[I.missing_share_14d >= 0.99, "severity"].clip(lower=0.6)
ol = I.obs_loss.fillna(I.obs_loss.median())
I["relevance"] = clip(0.7 * ol.rank(pct=True) + 0.3 * I.calib_anchor)
I["info_gain"] = I.severity * (0.5 + 0.5 * I.relevance)   # value of restoring a trustworthy reading here
I = I.sort_values("info_gain", ascending=False).reset_index(drop=True)
I["rank"] = np.arange(1, len(I) + 1)


def reason(r):
    parts = []
    if r.missing_share_14d >= 0.99 and r.frozen_hours_14d >= 24:
        parts.append(f"stuck: {r.frozen_hours_14d} h of repeated identical values, no usable data")
    elif r.missing_share_14d >= 0.99:
        ds = "none since 1 Oct" if np.isnan(r.days_since_last_ok) else f"last usable reading {r.days_since_last_ok:.0f} d ago"
        parts.append(f"offline: no usable data in 14 d ({ds}); confirm feed remotely before visiting")
    elif r.S_missing > 0:
        parts.append(f"{100*r.missing_share_14d:.0f}% hours missing/unusable")
    if r.S_frozen > 0 and r.missing_share_14d < 0.99:
        parts.append(f"{r.frozen_hours_14d} frozen/repeat h")
    if r.S_deviation > 0 and not np.isnan(r.deviation_shift_log):
        parts.append(f"consensus offset shifted {100*(np.exp(r.deviation_shift_log)-1):+.0f}% vs own Oct baseline")
    if r.S_instability > 0 and not np.isnan(r.daily_jump_log):
        parts.append(f"day-to-day jumps {100*r.daily_jump_log:.0f}%")
    if r.evidence != "ok" and r.missing_share_14d < 0.99:
        parts.append("too little data to judge drift")
    if r.calib_anchor:
        parts.append("calibration anchor (<=2 km of CPCB)")
    if r.relevance >= 0.7:
        parts.append("high observability loss if it fails (or gain if restored)")
    return "; ".join(parts) if parts else "no maintenance evidence"


I["reason"] = I.apply(reason, axis=1)
# budget-constrained route: 5 sites/day from a depot at the network centroid; greedy priority-per-km insertion
depot = LCXY.mean(0)
cand = I[I.info_gain >= 0.15].copy()
cand_xy = xy(cand.lat, cand.lon)
routes, left = [], list(range(len(cand)))
for day in range(3):
    pos, route, km = depot, [], 0.0
    for _ in range(5):
        if not left:
            break
        sc_ = [cand.info_gain.iloc[i] / (1.0 + np.hypot(*(cand_xy[i] - pos))) for i in left]
        b = left[int(np.argmax(sc_))]
        km += float(np.hypot(*(cand_xy[b] - pos))); pos = cand_xy[b]
        route.append(cand.sensor_id.iloc[b]); left.remove(b)
    km += float(np.hypot(*(pos - depot)))
    if route:
        routes.append({"day": day + 1, "sites": route, "straight_line_km": round(km, 1),
                       "info_gain_sum": round(float(cand.set_index("sensor_id").loc[route].info_gain.sum()), 3)})
cols = ["rank", "sensor_id", "network", "evidence_source", "days_since_last_ok", "ok_hours_14d", "missing_share_14d", "frozen_hours_14d",
        "deviation_shift_log", "daily_jump_log", "severity", "relevance", "info_gain", "evidence", "reason"]
I[cols].to_csv(f"{OUT}/c8_inspection_ranking.csv", index=False)
R["P5_inspection"] = {"asof": "2026-11-30 (data < 2026-12-01 UTC)", "window_days": 14, "expected_hours": EXP_H, "baseline": "2026-10-01..2026-10-26",
                      "n_scored": int(len(I)), "n_offline": int((I.missing_share_14d >= 0.99).sum()),
                      "n_with_any_evidence": int((I.severity > 0.1).sum()),
                      "top15": I[cols].head(15).round(3).to_dict("records"), "routes": routes,
                      "weights": {"severity": "0.30 missing + 0.25 frozen + 0.25 deviation shift + 0.20 instability",
                                  "relevance": "0.7 * percentile(observability loss) + 0.3 * calibration anchor",
                                  "info_gain": "severity * (0.5 + 0.5 relevance)",
                                  "route": "greedy info_gain / (1 km + leg), depot = network centroid, 5 sites/day"},
                      "not_a_probability": True}

# ---------------------------------------------------------------- Model Lab configs
ds = [{"id": f, "sha256": sha(f)} for f in ["G2_sensor_hour.parquet", "sensors.parquet", "G3_cell_hour_res8.parquet", "research_readings_ist.parquet"]]
base = {"code_version": code_hash(), "seed": SEED, "dataset_refs": ds, "availability": "retrospective"}
json.dump(base | {"task_type": "simulation", "objective": "sensor_calibration", "estimand": "reference_measurement_value",
                  "truth_set": "cpcb_reference (P3 gain parameters, P4); model-based kriging variance (P2, no truth)",
                  "split": {"kind": "simulation", "parameter_fit": ["2026-10-07", "2026-11-30"], "sim_days": DAYS, "reps": NREP,
                            "scoring": "prior estimate before the day's observations; visited site excluded"},
                  "exclusion_policy": "qa_pm25 == ok and y > 0; hours with >= 10 network sensors; sensors with >= 200 ok hours (P1); daily gain needs >= 12 paired hours",
                  "models": POL + ["current_3", "random", "kmeans", "greedy_variance", "greedy_coverage_1km", "greedy_coverage_2km", "greedy_coverage_3km"],
                  "group_by": ["policy", "k"]}, open(f"{OUT}/c8_config.json", "w"), indent=1)
json.dump(base | {"task_type": "ranking", "objective": "sensor_fault_detection", "estimand": "maintenance_priority_score (not a probability)",
                  "truth_set": "none (no confirmed maintenance outcomes in snapshot)",
                  "split": {"kind": "as_of", "as_of": "2026-11-30", "window": ["2026-11-17", "2026-11-30"], "baseline": ["2026-10-01", "2026-10-26"]},
                  "exclusion_policy": "low-cost sensors only; Airveda evidence from research workbook (registry lacks Nov Airveda), never pooled with G2 within a sensor",
                  "models": ["c8_points_score_v1"], "group_by": ["network"]}, open(f"{OUT}/c8_inspection_config.json", "w"), indent=1)
json.dump(base | {"task_type": "regression", "objective": "regional_pollution", "estimand": "ambient_pm25",
                  "truth_set": "cpcb_reference", "split": {"kind": "leave_one_station_out", "period": ["2026-10-07", "2026-11-30"]},
                  "exclusion_policy": "hours where all 3 CPCB stations are qa ok",
                  "models": ["other_two_geomean", "nearest_other_station", "cams_raw"], "group_by": ["station"],
                  "ablation_baseline": "cams_raw"}, open(f"{OUT}/c8_loso_config.json", "w"), indent=1)


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else round(float(o), 4)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


R["record"] = {"seed": SEED, "code_version": code_hash(), "datasets": ds, "p1_eval_rows_ok_hours": int(len(ok)),
               "p1_eval_hash": pop_hash((ok.sensor_id + "@" + ok.hour_utc.astype(str)).tolist())}
json.dump(clean(R), open(f"{OUT}/c8_results.json", "w"), indent=1)
print("done")
