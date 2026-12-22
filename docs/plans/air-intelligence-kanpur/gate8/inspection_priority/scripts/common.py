"""Shared loading, geometry, residuals, covariance and M8 logic for the gate8 inspection-priority study.

Offline and read-only: reads the frozen snapshot only. The M8 neighbourhood-residual formula and the split-conformal
quantile rule are re-implemented from the frozen P1 runner (gate5/p1-runner/p1runner/runner.py, predict_target and
conformal), which is read but never imported or modified.
"""
import json
import hashlib
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CFG = json.load(open(os.path.join(ROOT, "config.json")))
SNAP = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v3-airveda-restored-20261220"
WARDS = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-src-v3-airveda-restored-20261220/geo.ward.jsonl.gz"
RES = os.path.join(ROOT, "results")
FIG = os.path.join(ROOT, "figures")
LAT0, LON0 = 26.47, 80.33
KX, KY = 111.32 * np.cos(np.radians(LAT0)), 110.57
LC = CFG["conventions"]["lowcost_networks"]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def dataset_refs():
    man = json.load(open(os.path.join(SNAP, "manifest.json")))
    return {k: v["sha256"] for k, v in man["files"].items()}


def xy(lat, lon):
    return (np.asarray(lon) - LON0) * KX, (np.asarray(lat) - LAT0) * KY


def dist_matrix(ax, ay, bx, by):
    return np.hypot(np.asarray(ax)[:, None] - np.asarray(bx)[None, :], np.asarray(ay)[:, None] - np.asarray(by)[None, :])


_CACHE = {}


def load():
    """Returns dict with: hours (DatetimeIndex UTC), RAW (hours x sensors, raw PM2.5, NaN where missing/reject),
    OK (QA-ok mask from the snapshot), meta (sensor table with x, y), cpcb (hours x 3, QA-ok)."""
    if "d" in _CACHE:
        return _CACHE["d"]
    s = pd.read_parquet(os.path.join(SNAP, "sensors.parquet"))
    g = pd.read_parquet(os.path.join(SNAP, "G2_sensor_hour.parquet"),
                        columns=["sensor_id", "hour_utc", "y_pm25", "qa_pm25", "sen_network"])
    hours = pd.date_range("2026-08-01", "2026-12-20 16:00", freq="h", tz="UTC")
    lc = s[s.network.isin(LC) & s.lat.notna()].copy()
    ref = s[s.reference_grade].copy()
    g = g[g.hour_utc.isin(hours)]
    raw = g[g.qa_pm25.isin(["ok", "suspect"])].pivot_table(index="hour_utc", columns="sensor_id", values="y_pm25", aggfunc="first")
    ok = g[g.qa_pm25 == "ok"].pivot_table(index="hour_utc", columns="sensor_id", values="y_pm25", aggfunc="first")
    RAW = raw.reindex(index=hours, columns=lc.sensor_id)
    OKV = ok.reindex(index=hours, columns=lc.sensor_id)
    cp = ok.reindex(index=hours, columns=ref.sensor_id)
    lc["x"], lc["y"] = xy(lc.lat, lc.lon)
    ref["x"], ref["y"] = xy(ref.lat, ref.lon)
    lc = lc.set_index("sensor_id")
    ref = ref.set_index("sensor_id")
    lc["anchor"] = lc.nearest_ref_km <= 2.0
    d = {"hours": hours, "RAW": RAW, "OKV": OKV, "meta": lc, "ref": ref, "cpcb": cp}
    _CACHE["d"] = d
    return d


def network_median(OKV, meta, min_n=None):
    """Hourly log median per network of QA-ok values (NaN where fewer than min_n sensors report)."""
    min_n = min_n or CFG["residual"]["min_sensors_per_hour"]
    out = {}
    for n in LC:
        cols = meta.index[meta.network == n]
        v = OKV[cols]
        cnt = v.notna().sum(axis=1)
        med = np.log(v.where(v > 0).median(axis=1))
        out[n] = med.where(cnt >= min_n)
        out[n + "_n"] = cnt
    return pd.DataFrame(out)


def residuals(OKV, meta):
    nm = network_median(OKV, meta)
    L = np.log(OKV.where(OKV > 0))
    R = pd.DataFrame(index=OKV.index, columns=OKV.columns, dtype=float)
    for n in LC:
        cols = meta.index[meta.network == n]
        R[cols] = L[cols].sub(nm[n], axis=0)
    return R, nm


# ---------------- cells and the exposure proxy ----------------
def cells():
    if "cells" in _CACHE:
        return _CACHE["cells"]
    import h3
    c = pd.read_parquet(os.path.join(SNAP, "G3_cell_hour_res8.parquet"), columns=["cell"]).cell.unique()
    ll = np.array([h3.cell_to_latlng(x) for x in c])
    df = pd.DataFrame({"cell": c, "lat": ll[:, 0], "lon": ll[:, 1]})
    df["x"], df["y"] = xy(df.lat, df.lon)
    df["exposure_proxy"] = ward_density_proxy(df.lat.values, df.lon.values)
    _CACHE["cells"] = df
    return df


def ward_density_proxy(lat, lon):
    """PROXY, not population: 1 / area of the KMC ward containing the point, normalised to mean 1 over in-ward points;
    0 outside every ward. Rationale: municipal wards are delimited to hold roughly equal populations, so smaller
    wards mean denser population. Replace with demographics.population (GHS-POP per H3 cell) when available."""
    import gzip
    from shapely.geometry import shape, Point
    from shapely.strtree import STRtree
    W = [json.loads(l)["o"] for l in gzip.open(WARDS)]
    W = [w for w in W if not w["id"].endswith("test-x")]
    geoms = [shape(w["boundary"]) for w in W]
    # area in km2 via local projection
    from shapely.ops import transform
    areas = np.array([transform(lambda X, Y, z=None: ((np.asarray(X) - LON0) * KX, (np.asarray(Y) - LAT0) * KY), g).area for g in geoms])
    tree = STRtree(geoms)
    out = np.zeros(len(lat))
    for i, (a, b) in enumerate(zip(lat, lon)):
        p = Point(b, a)
        for j in tree.query(p):
            if geoms[j].contains(p):
                out[i] = 1.0 / areas[j]
                break
    m = out[out > 0].mean() if (out > 0).any() else 1.0
    return out / m


# ---------------- covariance (C8) ----------------
def cov_struct(d, L=None):
    c = CFG["covariance_C8"]
    L = L or c["L_km"]
    return c["structured_sill"] * np.exp(-np.asarray(d) / L)


def gp_post_var(obs_xy, obs_noise, tgt_xy, L=None, micro=True):
    """Simple-kriging posterior variance of the structured residual at targets (plus micro-scale, which no remote
    observation can reduce). obs_noise: per-observation noise variance (nugget [+ micro for point sensors])."""
    c = CFG["covariance_C8"]
    ox, oy = obs_xy
    tx, ty = tgt_xy
    if len(ox) == 0:
        return np.full(len(tx), c["structured_sill"] + (c["micro_scale"] if micro else 0.0))
    K = cov_struct(dist_matrix(ox, oy, ox, oy), L) + np.diag(obs_noise)
    k = cov_struct(dist_matrix(tx, ty, ox, oy), L)
    sol = np.linalg.solve(K, k.T)
    v = c["structured_sill"] - np.einsum("ij,ji->i", k, sol)
    return np.maximum(v, 0) + (c["micro_scale"] if micro else 0.0)


def lowcost_noise(n):
    c = CFG["covariance_C8"]
    # a low-cost point sensor's residual = structured + micro-scale (site) + instrument nugget
    return np.full(n, c["lowcost_nugget"] + c["micro_scale"])


def ref_noise(n):
    c = CFG["covariance_C8"]
    return np.full(n, c["reference_error_var"] + c["micro_scale"])


# ---------------- M8 (re-implemented from the frozen runner) ----------------
def m8_residual(R_obs, ox, oy, tx, ty, k=None, L=None, shared=None):
    """R_obs: (hours x n_obs) log residuals (NaN allowed). Returns (hours x n_tgt) M8 residual prediction:
    sum_i w_i r_i / (1 + sum_i w_i), w_i = shared * exp(-d_i / L) over the k nearest *reporting* sensors."""
    m = CFG["M8"]
    k = k or m["k_neighbours"]
    L = L or m["decorrelation_km"]
    shared = shared if shared is not None else m["shared_fraction"]
    R = np.asarray(R_obs, float)
    D = dist_matrix(tx, ty, ox, oy)  # tgt x obs
    out = np.zeros((R.shape[0], len(tx)))
    order = np.argsort(D, axis=1, kind="mergesort")
    avail = np.isfinite(R)
    for j in range(len(tx)):
        o = order[j]
        A = avail[:, o]
        # rank among available: pick first k available per hour
        cs = np.cumsum(A, axis=1)
        sel = A & (cs <= k)
        w = shared * np.exp(-D[j, o] / L)
        W = sel * w[None, :]
        num = np.nansum(np.where(sel, R[:, o], 0.0) * W, axis=1)
        out[:, j] = num / (1.0 + W.sum(axis=1))
    return out


def conformal_q(abs_or_signed, lo=0.1, hi=0.9):
    """Split-conformal quantile rule as in the frozen runner (finite-sample corrected)."""
    a = np.sort(np.asarray(abs_or_signed)[np.isfinite(abs_or_signed)])
    n = len(a)
    if n == 0:
        return np.nan, np.nan
    ql = np.quantile(a, max(0.0, np.floor((n + 1) * lo) / n), method="lower")
    qh = np.quantile(a, min(1.0, np.ceil((n + 1) * hi) / n), method="higher")
    return ql, qh


# ---------------- small helpers ----------------
def pl(x, a, b):
    """Piecewise-linear 0..1 ramp."""
    return np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)


def tour_km(xs, ys, depot=(0.0, 0.0)):
    """Nearest-neighbour + 2-opt closed tour length from the depot (straight-line km)."""
    pts = [depot] + list(zip(xs, ys))
    n = len(pts)
    if n <= 1:
        return 0.0
    P = np.array(pts)
    D = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
    route = [0]
    left = set(range(1, n))
    while left:
        j = min(left, key=lambda q: D[route[-1], q])
        route.append(j)
        left.remove(j)
    route.append(0)
    improved = True
    while improved:
        improved = False
        for i in range(1, len(route) - 2):
            for j in range(i + 1, len(route) - 1):
                a, b, c, d = route[i - 1], route[i], route[j], route[j + 1]
                if D[a, c] + D[b, d] < D[a, b] + D[c, d] - 1e-9:
                    route[i:j + 1] = route[i:j + 1][::-1]
                    improved = True
    return float(sum(D[route[i], route[i + 1]] for i in range(len(route) - 1)))


def eligible_proxy(OKV, R, day, meta):
    """Simplified spatial-input eligibility for the 7 days before `day` (NOT eligibility-rules-1.1.0)."""
    e = CFG["eligibility_proxy"]
    w = OKV.loc[(OKV.index >= day - pd.Timedelta(days=7)) & (OKV.index < day)]
    rw = R.loc[w.index]
    okh = w.notna().sum()
    pr = rw.median()
    return (okh >= e["min_ok_hours_7d"]) & (pr.abs() <= e["max_abs_peer_log_ratio_7d"])


def save_json(obj, name):
    def conv(o):
        if isinstance(o, (np.floating,)):
            return None if not np.isfinite(o) else round(float(o), 5)
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, np.ndarray):
            return [conv(x) for x in o.tolist()]
        if isinstance(o, float):
            return None if not np.isfinite(o) else round(o, 5)
        if isinstance(o, dict):
            return {str(k): conv(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [conv(x) for x in o]
        return o
    with open(os.path.join(RES, name), "w") as f:
        json.dump(conv(obj), f, indent=1)
