"""Dynamic sensor calibration experiments (Gate 3). Inverse response: estimate the reference (CPCB) from a sensor's
reported PM2.5 (+ RH). Every method is strictly OUT-OF-SAMPLE: the prediction for hour t uses only data before t (days
before d for the daily refits); the reference at t updates a model only AFTER t has been scored.
Methods: static (first 7 days), rolling window (7 / 14 days), exponentially weighted (half-life 3 / 7 days), Kalman
state-space (time-varying gain + offset, random walk), and change-point detection on the daily log-ratio.
Usage: python dyn_calib.py <built dir> <out json>"""
import json, sys
import numpy as np, pandas as pd

B, OUT = sys.argv[1], sys.argv[2]
G2 = pd.read_parquet(f"{B}/G2_sensor_hour.parquet"); S = pd.read_parquet(f"{B}/sensors.parquet"); RR = pd.read_parquet(f"{B}/research_readings_ist.parquet")
G1 = pd.read_parquet(f"{B}/G1_context.parquet"); ctx = G1.groupby("hour_utc")[["atm_rh2m_pct", "atm_t2m_c", "atm_pblh_m"]].mean()


def pairs(src, sensor, ref):
    if src == "G":
        a = G2[(G2.sensor_id == sensor) & (G2.qa_pm25 == "ok")].set_index("hour_utc")[["y_pm25", "sen_humidity_pct"]].rename(columns={"y_pm25": "x"})
        c = G2[(G2.sensor_id == ref) & (G2.qa_pm25 == "ok")].set_index("hour_utc").y_pm25.rename("y")
        z = a.join(c, how="inner").join(ctx); z["rh"] = z.sen_humidity_pct.where(z.sen_humidity_pct.between(1, 99.5)).fillna(z.atm_rh2m_pct)
    else:
        a = RR[(RR.sensor_id == sensor) & RR.pm25.between(0.5, 999)].set_index("obs_window_start").pm25.rename("x")
        c = RR[(RR.sensor_id == ref) & RR.pm25.between(0.5, 999)].set_index("obs_window_start").pm25.rename("y")
        z = pd.concat([a, c], axis=1, join="inner"); e = ctx.copy(); e.index = e.index + pd.Timedelta(minutes=30); z = z.join(e); z["rh"] = z.atm_rh2m_pct
    z = z.dropna(subset=["x", "y", "rh"]).sort_index(); z = z[(z.x > 0.5) & (z.y > 0.5)]
    z["day"] = z.index.floor("D")
    return z


def design(z, kind):
    o = np.ones(len(z)); x = z.x.values
    return np.column_stack([o, x]) if kind == "linear" else np.column_stack([o, x, x * np.clip(z.rh.values, 1, 97) / (100 - np.clip(z.rh.values, 1, 97))])


def wls(X, y, w=None):
    w = np.ones(len(y)) if w is None else np.asarray(w, dtype=float)
    W = np.sqrt(w)[:, None]; b, *_ = np.linalg.lstsq(X * W, y * W[:, 0], rcond=None); return b


def metrics(y, p, lo=None, hi=None):
    y, p = np.asarray(y), np.asarray(p); e = p - y; m = np.isfinite(p)
    out = {"n": int(m.sum()), "mae": round(float(np.abs(e[m]).mean()), 2), "bias": round(float(e[m].mean()), 2), "rmse": round(float(np.sqrt((e[m] ** 2).mean())), 2)}
    if lo is not None:
        mm = m & np.isfinite(lo); out["interval80_coverage"] = round(float(((y[mm] >= lo[mm]) & (y[mm] <= hi[mm])).mean()), 3) if mm.any() else None
    return out


def daily_refit(z, kind, mode, warm_days=7, window=None, half_life=None):
    """Refit each day on data strictly BEFORE that day; predict the day. → preds, lo, hi (80% from in-fit residuals)."""
    days = sorted(z.day.unique()); P = np.full(len(z), np.nan); LO = P.copy(); HI = P.copy(); coefs = []
    for d in days[warm_days:]:
        past = z[z.day < d]
        if mode == "static": past = z[z.day < days[warm_days]]
        if mode == "rolling": past = past[past.day >= d - pd.Timedelta(days=window)]
        if len(past) < 24: continue
        w = None
        if mode == "ewm":
            age = (d - past.index).total_seconds() / 86400; w = 0.5 ** (age / half_life)
        X = design(past, kind); b = wls(X, past.y.values, w)
        res = past.y.values - X @ b; q = np.quantile(res, [0.1, 0.9]) if w is None else np.quantile(res, [0.1, 0.9])
        idx = np.flatnonzero((z.day == d).values); Xd = design(z.iloc[idx], kind)
        P[idx] = Xd @ b; LO[idx] = P[idx] + q[0]; HI[idx] = P[idx] + q[1]; coefs.append({"day": str(d.date()), "coef": [round(float(c), 4) for c in b]})
    return P, LO, HI, coefs


def kalman(z, q_gain=1e-4, q_off=1.0, r_scale=0.15, warm=48):
    """State [offset, gain] as a random walk; observation y_t = offset + gain·x_t + v_t, Var(v)=(r_scale·y)^2.
    Predict y_t (+ variance) from the state at t−1, score, THEN update with y_t."""
    first = z.iloc[:warm]; b0 = wls(design(first, "linear"), first.y.values)
    s = b0.astype(float); P = np.diag([100.0, 0.05]); Q = np.diag([q_off, q_gain])
    pred = np.full(len(z), np.nan); var = np.full(len(z), np.nan); states = []
    for i in range(len(z)):
        P = P + Q
        h = np.array([1.0, z.x.values[i]]); yhat = h @ s; R = (r_scale * max(z.y.values[i - 1] if i else yhat, 5)) ** 2
        S_ = h @ P @ h + R
        if i >= warm: pred[i] = yhat; var[i] = S_
        K = P @ h / S_; s = s + K * (z.y.values[i] - yhat); P = P - np.outer(K, h) @ P      # update AFTER scoring
        if i % 24 == 0: states.append({"t": str(z.index[i]), "offset": round(float(s[0]), 2), "gain": round(float(s[1]), 4)})
    sd = np.sqrt(var); return pred, pred - 1.2816 * sd, pred + 1.2816 * sd, states


def change_points(z, min_size=4, penalty=None):
    """Binary segmentation on the daily median log-ratio (sensor/reference). Returns change dates + segment means."""
    d = (np.log(z.x) - np.log(z.y)).groupby(z.day).median()
    v = d.values; n = len(v)
    if n < 2 * min_size: return {"days": n, "changes": []}
    pen = penalty or 2 * np.log(n) * np.var(v)
    def cost(a, b): seg = v[a:b]; return ((seg - seg.mean()) ** 2).sum()
    cps = []; stack = [(0, n)]
    while stack:
        a, b = stack.pop()
        if b - a < 2 * min_size: continue
        best, k = min(((cost(a, k) + cost(k, b), k) for k in range(a + min_size, b - min_size + 1)))
        if cost(a, b) - best > pen: cps.append(k); stack += [(a, k), (k, b)]
    cps = sorted(cps); bounds = [0] + cps + [n]
    segs = [{"from": str(d.index[a].date()), "to": str(d.index[b - 1].date()), "median_ratio": round(float(np.exp(v[a:b].mean())), 2)} for a, b in zip(bounds, bounds[1:])]
    return {"days": n, "changes": [str(d.index[k].date()) for k in cps], "segments": segs}


def explain_drift(z):
    """Is the daily ratio explained by environment? Regress daily log-ratio on daily RH, T, BLH and PM level."""
    g = z.assign(lr=np.log(z.x) - np.log(z.y)).groupby("day").agg(lr=("lr", "median"), rh=("rh", "mean"), t=("atm_t2m_c", "mean"), blh=("atm_pblh_m", "mean"), lvl=("y", "median")).dropna()
    if len(g) < 10: return None
    X = np.column_stack([np.ones(len(g)), g.rh, g.t, np.log(g.blh.clip(20)), np.log(g.lvl.clip(1))]); b = wls(X, g.lr.values)
    res = g.lr.values - X @ b; r2 = 1 - res.var() / g.lr.var()
    trend = np.arange(len(g)); Xt = np.column_stack([X, trend]); bt = wls(Xt, g.lr.values); r2t = 1 - (g.lr.values - Xt @ bt).var() / g.lr.var()
    return {"days": len(g), "r2_environment": round(float(r2), 3), "r2_environment_plus_trend": round(float(r2t), 3),
            "trend_per_day_after_environment": round(float(bt[-1]), 4)}


R = {}
PAIRS = [("G", "idss-1203260031", "idss-caaqms_fti_kidwai_nagar_kanpur_uppcb", "Airveda 16 m from FTI"),
         ("R", "idss-1203260031", "idss-caaqms_fti_kidwai_nagar_kanpur_uppcb", "Airveda 16 m from FTI (research source)"),
         ("G", "idss-zqqzb912", "idss-caaqms_fti_kidwai_nagar_kanpur_uppcb", "Aurassure 1.2 km from FTI"),
         ("G", "idss-3c59flib", "idss-caaqms_nsi_kalyanpur_kanpur_uppcb", "Aurassure (co-location site) 1.7 km from NSI"),
         ("R", "idss-1205260005", "idss-caaqms_nsi_kalyanpur_kanpur_uppcb", "Airveda (co-location site) 1.7 km from NSI (research source)")]
for src, s, ref, label in PAIRS:
    z = pairs(src, s, ref)
    if len(z) < 24 * 10: R[f"{label}"] = {"hours": len(z)}; continue
    res = {"source": src, "hours": len(z), "period": [str(z.index.min()), str(z.index.max())], "raw": metrics(z.y.values[24 * 7:], z.x.values[24 * 7:])}
    scored = slice(None)
    out = {}
    for name, kw in (("static_linear", dict(kind="linear", mode="static")), ("rolling7_linear", dict(kind="linear", mode="rolling", window=7)),
                     ("rolling14_linear", dict(kind="linear", mode="rolling", window=14)), ("ewm3_linear", dict(kind="linear", mode="ewm", half_life=3)),
                     ("ewm7_linear", dict(kind="linear", mode="ewm", half_life=7)), ("rolling14_rh", dict(kind="rh", mode="rolling", window=14))):
        P, LO, HI, coefs = daily_refit(z, **kw); out[name] = (P, LO, HI); res[name] = metrics(z.y.values, P, LO, HI)
        if name == "rolling14_linear": res["rolling14_coef_trajectory"] = coefs[::7]
    P, LO, HI, states = kalman(z); out["kalman"] = (P, LO, HI); res["kalman"] = metrics(z.y.values, P, LO, HI); res["kalman_states_daily"] = states[::3]
    common = np.all([np.isfinite(v[0]) for v in out.values()], axis=0)
    res["common_rows"] = int(common.sum())
    res["common"] = {k: metrics(z.y.values[common], v[0][common], v[1][common], v[2][common]) for k, v in out.items()} | {"raw": metrics(z.y.values[common], z.x.values[common])}
    res["change_points"] = change_points(z); res["drift_explained"] = explain_drift(z)
    R[label] = res
json.dump(R, open(OUT, "w"), indent=1, default=str)
for k, v in R.items():
    if "common" not in v: print(k, v); continue
    print(f"\n== {k} [{v['source']}] hours {v['hours']} common {v['common_rows']} | {v['period'][0][:10]}..{v['period'][1][:10]}")
    for m, x in v["common"].items(): print(f"   {m:18s} mae {x['mae']:7.2f} bias {x['bias']:7.2f} cov80 {x.get('interval80_coverage')}")
    print("   change points:", v["change_points"].get("changes"), "| segments:", [(s_['from'][5:], s_['to'][5:], s_['median_ratio']) for s_ in v["change_points"].get("segments", [])])
    print("   drift explained:", v["drift_explained"])
