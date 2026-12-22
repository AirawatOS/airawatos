"""P1 scoring (protocol 4 + stats_methodology.md): joins committed predictions with CPCB truth stored AFTER the
prediction and reports
  * protocol metrics on the common population and per model (Model Lab experiment scorer, vendored unchanged),
  * paired comparisons on identical populations with moving-block bootstrap CIs (24 h blocks = primary, 168 h blocks),
  * strata: station, ISO week, regime, network, gain age, fire tertile, and robustness strata (anchors in use, hours
    since the last anchor pair, a reference station offline),
  * high-pollution episodes (CPCB >= 120 for >= 3 consecutive hours): episode MAE and peak error,
  * interval coverage and width,
  * the M8-M7 test against the pre-registered practical threshold (2 ug/m3) and an approximate power note,
  * availability: (a) source, (b) conditional model, (c) end-to-end estimate (fallback E), plus latency/staleness,
  * the fallback estimate E scored per method used (separate Model Lab bundle; never pooled with the models),
  * acceptance criteria A1-A6 and the fault-injection shadow (reported separately).

Usage:
  python score.py --out OUT_DIR --truth readings.csv --from 2026-12-21T00:00Z --to 2027-02-15T00:00Z --emit DIR
                  [--fire fire.csv] [--replay] [--name p1]
--truth: a later registry extract in the readings.csv format (origin caaqms rows). A reference's availability time
         (tx_from) is the EARLIEST stored_at of its (station, hour); its value is the latest version.
--replay: committed_at = predicted_at (simulated clock). Otherwise committed_at = max(predicted_at, written_at).
"""
import argparse
import hashlib
import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p1runner import ledger as L  # noqa: E402
from p1runner import modellab_scorer as S  # noqa: E402
from p1runner import qa as Q  # noqa: E402
from p1runner.runner import load_configs, station_of, km  # noqa: E402

MODELS = ["M0", "M1", "M2", "M2c", "M3", "M4", "M5", "M6", "M7", "M8"]
CRIT_MODELS = ["M1", "M6", "M7", "M8"]
REGIMES = [(0, 60, "<60"), (60, 90, "60-90"), (90, 120, "90-120"), (120, 250, "120-250"), (250, 1e9, ">250")]
SEED = 20261220
N_BOOT = 2000
BLOCKS_H = {"24h (primary)": 24, "168h": 168}
PRACTICAL_THRESHOLD = 2.0                    # pre-registered: a practically meaningful MAE difference (ug/m3)
EPISODE = {"threshold": 120.0, "min_hours": 3}
PAIRS = {"H1 M7-M1": ("M7", "M1"), "H2 M6-M5": ("M6", "M5"), "H3 M7-M6": ("M7", "M6"), "H4 M8-M7": ("M8", "M7"),
         "H6 M2-M7": ("M2", "M7"), "M2c-M7": ("M2c", "M7"), "M8-M1": ("M8", "M1")}


def regime(y):
    for lo, hi, n in REGIMES:
        if lo <= y < hi:
            return n
    return "n/a"


def r2(x, nd=2):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), nd)


def load_truth(path, stations, qa_cfg):
    r = pd.read_csv(path, dtype={"sensor_id": str, "origin": str})
    r = r[r.origin.str.lower().str.contains("caaqms|cpcb", regex=True)].copy()
    r["observed_at"] = pd.to_datetime(r.observed_at, utc=True, format="ISO8601")
    r["stored_at"] = pd.to_datetime(r.stored_at, utc=True, format="ISO8601")
    r["pm25"] = pd.to_numeric(r.pm25, errors="coerce")
    r["station"] = r.sensor_id.map(lambda s: station_of(s, stations))
    r = r[r.station.notna()]
    tx = r[r.pm25.notna()].groupby(["station", "observed_at"]).stored_at.min()   # availability of a VALUE (an empty row is not truth)
    last = r.sort_values("stored_at").drop_duplicates(["station", "observed_at"], keep="last").set_index(["station", "observed_at"])
    W = last.pm25.unstack("station")
    W = W.reindex(pd.date_range(W.index.min(), W.index.max(), freq="h")).reindex(columns=stations)
    ok, _ = Q.qa_ok(W, pd.Series(dtype=object), {**qa_cfg, "clip": {**qa_cfg["clip"], "networks": []}})
    coords = r.sort_values("stored_at").drop_duplicates("station", keep="last").set_index("station")[["lat", "lon"]]
    return W, ok, tx, coords


# --------------------------------------------------------------------------------------------- statistics helpers
def hourly_sums(df, a, b, hours):
    """Per-hour paired sums over stations: |err a|, |err b|, count (rows where both a and b exist)."""
    d = df[df[a].notna() & df[b].notna()]
    g = d.assign(ea=(d[a] - d.y).abs(), eb=(d[b] - d.y).abs()).groupby("H")[["ea", "eb"]].agg(["sum", "count"])
    sa = g[("ea", "sum")].reindex(hours, fill_value=0.0).to_numpy(float)
    sb = g[("eb", "sum")].reindex(hours, fill_value=0.0).to_numpy(float)
    c = g[("ea", "count")].reindex(hours, fill_value=0).to_numpy(float)
    return sa, sb, c


def moving_block(sa, sb, c, block, n=N_BOOT, seed=SEED):
    """Circular moving-block bootstrap of MAE(a) - MAE(b) over the hourly series: blocks of `block` consecutive hours
    (wrapping at the end, so every hour is equally likely), all stations of an hour kept together."""
    T = len(c)
    if T < block or c.sum() == 0:
        return None
    rng = np.random.default_rng(seed)
    k = int(math.ceil(T / block))
    starts = rng.integers(0, T, size=(n, k))
    idx = ((starts[:, :, None] + np.arange(block)[None, None, :]) % T).reshape(n, -1)[:, :T]
    A, B, C = sa[idx].sum(1), sb[idx].sum(1), c[idx].sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        d = A / C - B / C
    d = d[np.isfinite(d)]
    return {"ci95": [r2(np.percentile(d, 2.5)), r2(np.percentile(d, 97.5))], "se": r2(d.std(ddof=1), 3), "resamples": int(len(d))}


def paired(df, a, b, hours):
    sa, sb, c = hourly_sums(df, a, b, hours)
    n = int(c.sum())
    out = {"n": n, "mae_a": r2(sa.sum() / n) if n else None, "mae_b": r2(sb.sum() / n) if n else None,
           "diff": r2((sa.sum() - sb.sum()) / n) if n else None}
    for name, bl in BLOCKS_H.items():
        out[f"bootstrap_{name}"] = moving_block(sa, sb, c, bl)
    return out


def practical_conclusion(ci, thr=PRACTICAL_THRESHOLD, a="M8", b="M7"):
    if not ci:
        return "not estimable"
    lo, hi = ci
    if hi < -thr:
        return f"{a} better than {b} by more than the practical threshold ({thr} ug/m3)"
    if lo > thr:
        return f"{a} worse than {b} by more than the practical threshold ({thr} ug/m3)"
    if -thr <= lo and hi <= thr:
        return (f"no practically meaningful difference (CI within +/-{thr} ug/m3)"
                + ("; statistically different from 0" if (hi < 0 or lo > 0) else ""))
    return f"inconclusive: the 95% CI spans the practical threshold of +/-{thr} ug/m3"


def episodes(df, stations):
    """A priori: CPCB >= 120 ug/m3 for >= 3 consecutive hours (QA-ok population hours) at a station."""
    out = []
    for s in stations:
        d = df[df.station == s].sort_values("H")
        hi = d[d.y >= EPISODE["threshold"]]
        if hi.empty:
            continue
        brk = hi.H.diff() != pd.Timedelta(hours=1)
        for _, g in hi.groupby(brk.cumsum()):
            if len(g) >= EPISODE["min_hours"]:
                out.append(g)
    return out


def episode_metrics(eps, models):
    res = {}
    for m in models:
        maes, peaks = [], []
        for g in eps:
            v = g[g[m].notna()]
            if v.empty:
                continue
            maes.append(float((v[m] - v.y).abs().mean()))
            pk = g.loc[g.y.idxmax()]
            if pd.notna(pk[m]):
                peaks.append(float(pk[m] - pk.y))
        res[m] = {"episodes": len(maes), "episode_mae_mean": r2(np.mean(maes)) if maes else None,
                  "peak_error_mean": r2(np.mean(peaks)) if peaks else None,
                  "peak_abs_error_mean": r2(np.mean(np.abs(peaks))) if peaks else None}
    return res


def dist(x):
    x = pd.Series(x, dtype=float).dropna()
    return None if x.empty else {"n": int(len(x)), "median": r2(x.median()), "p90": r2(x.quantile(0.9)), "max": r2(x.max())}


def worst_week(df, m):
    d = df[df[m].notna()]
    if d.empty:
        return (None, None)
    g = (d[m] - d.y).abs().groupby(d.week).mean()
    return (float(g.max()), str(g.idxmax()))


def bin_hours_since(h):
    if h is None or (isinstance(h, float) and math.isnan(h)):
        return "no anchor pair"
    return "<=24h" if h <= 24 else ("24-72h" if h <= 72 else ">72h")


# --------------------------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True); ap.add_argument("--truth", required=True)
    ap.add_argument("--from", dest="t0", required=True); ap.add_argument("--to", dest="t1", required=True)
    ap.add_argument("--emit", required=True); ap.add_argument("--fire"); ap.add_argument("--replay", action="store_true")
    ap.add_argument("--name", default="p1")
    a = ap.parse_args(argv)
    cfgs, config_sha, code_sha, file_sha = load_configs()
    rc = cfgs["p1_runner_config.json"]; stations = rc["stations"]
    t0, t1 = pd.Timestamp(a.t0), pd.Timestamp(a.t1)
    t0 = t0.tz_localize("UTC") if t0.tzinfo is None else t0; t1 = t1.tz_localize("UTC") if t1.tzinfo is None else t1
    os.makedirs(a.emit, exist_ok=True)
    hours = pd.date_range(t0, t1 - pd.Timedelta(hours=1), freq="h")

    # 0. integrity of the append-only logs
    integ = {}
    for d in ("predictions", "estimates", "eligibility", "faults"):
        p = os.path.join(a.out, d)
        integ[d] = dict(zip(("ok", "lines", "problem"), L.verify(p))) if os.path.isdir(p) else {"ok": True, "lines": 0, "problem": None}
    for d in ("predictions", "estimates"):
        if not integ[d]["ok"]:
            raise SystemExit(f"{d} log hash chain broken: {integ[d]['problem']}")

    # 1. truth and predictions
    W, okW, tx, coords = load_truth(a.truth, stations, rc["qa"])

    def prep(rows):
        P = pd.DataFrame(rows)
        if P.empty:
            return P
        P["H"] = pd.to_datetime(P.target_hour, utc=True)
        P = P[(P.H >= t0) & (P.H < t1)].copy()
        pa = pd.to_datetime(P.predicted_at, utc=True)
        P["pa"] = pa
        P["committed_at"] = pa if a.replay else np.maximum(pa, pd.to_datetime(P.written_at, utc=True))
        P["tx_from"] = [tx.get((s, h), pd.NaT) for s, h in zip(P.station, P.H)]
        P["primary"] = (~P.truth_known_at_prediction.astype(bool)) & (P.tx_from.isna() | (P.committed_at < P.tx_from))
        P["row_id"] = P.station + "@" + P.H.dt.strftime("%Y-%m-%dT%H")
        return P
    P = prep(L.read_all(os.path.join(a.out, "predictions")))
    Est = prep(L.read_all(os.path.join(a.out, "estimates")))
    leak = P[(~P.truth_known_at_prediction.astype(bool)) & P.tx_from.notna() & (P.tx_from <= P.pa)]

    # 2. population: QA-ok truth in the window; rows whose predictions were all committed after the truth was stored
    #    are excluded and counted
    rows = [(s, h, float(W.at[h, s])) for s in stations for h in hours
            if h in W.index and okW.at[h, s] and np.isfinite(W.at[h, s])]
    T = pd.DataFrame(rows, columns=["station", "H", "y"])
    T["row_id"] = T.station + "@" + T.H.dt.strftime("%Y-%m-%dT%H")
    any_pred = set(P.row_id); prim_rows = set(P.row_id[P.primary])
    excluded_truth_known = sorted((set(T.row_id) & any_pred) - prim_rows)
    T = T[~T.row_id.isin(excluded_truth_known)].copy()
    Pp = P[P.primary & P.row_id.isin(set(T.row_id))]

    # strata from the M7 / M1 lines of each row
    m7 = Pp[Pp.model == "M7"].drop_duplicates("row_id").set_index("row_id")
    m1 = Pp[Pp.model == "M1"].drop_duplicates("row_id").set_index("row_id")

    def m7_strata(rid):
        if rid not in m7.index:
            return "no M7 line", "no M7 line", "no M7 line", "no M7 line"
        inp = m7.at[rid, "inputs"]
        g = inp.get("gains", {})
        ages = [v.get("age_days") for v in g.values() if v.get("age_days") is not None]
        na = inp.get("n_anchors_weighted")
        return ("+".join(sorted(g)) or "none", (f"{min(ages)}d" if ages else "no gain"),
                ("n/a" if na is None else ("3+" if na >= 3 else str(na))), bin_hours_since(inp.get("hours_since_anchor_pair")))
    st = [m7_strata(r) for r in T.row_id]
    T["network"] = [x[0] for x in st]; T["ref_avail"] = [x[1] for x in st]
    T["n_anchors"] = [x[2] for x in st]; T["since_anchor_pair"] = [x[3] for x in st]
    T["ref_offline"] = [("no M1 line" if r not in m1.index else
                         ("all other refs fresh (<=3h)" if m1.at[r, "inputs"].get("stations_offline", 0) == 0 else ">=1 other ref offline >3h"))
                        for r in T.row_id]
    iso = T.H.dt.isocalendar(); T["week"] = iso.year.astype(str) + "-W" + iso.week.astype(str).str.zfill(2)
    T["regime"] = T.y.map(regime)
    if a.fire:
        F = pd.read_csv(a.fire); F["hour"] = pd.to_datetime(F.hour, utc=True, format="ISO8601")
        fi = F.set_index("hour").upwind_index.reindex(T.H)
        q = fi.quantile([1 / 3, 2 / 3]).to_numpy()
        T["fire_tertile"] = np.where(fi.isna(), "n/a", np.where(fi <= q[0], "low", np.where(fi <= q[1], "mid", "high")))
    else:
        T["fire_tertile"] = "n/a (no fire input)"
    groups = ["station", "week", "regime", "ref_avail", "network", "fire_tertile", "n_anchors", "since_anchor_pair", "ref_offline"]

    # 3. Model Lab files (models) + a separate bundle for the fallback estimate E
    sha = lambda p: "sha256:" + hashlib.sha256(open(p, "rb").read()).hexdigest()
    tpath, ppath, cpath = (os.path.join(a.emit, f"{a.name}_{k}") for k in ("truth.ndjson", "predictions.ndjson", "config.json"))
    with open(tpath, "w") as fh:
        for r in T.itertuples():
            fh.write(json.dumps({"row_id": r.row_id, "y_true": r.y, **{g: getattr(r, g) for g in groups}}) + "\n")

    def write_preds(path, D, model_of=lambda r: r.model):
        with open(path, "w") as fh:
            for r in D.itertuples():
                if r.y_pred is None or (isinstance(r.y_pred, float) and math.isnan(r.y_pred)):
                    continue
                d = {"row_id": r.row_id, "model": model_of(r), "y_pred": r.y_pred}
                lo, hi = getattr(r, "pred_lo", None), getattr(r, "pred_hi", None)
                if lo is not None and hi is not None and not (isinstance(lo, float) and math.isnan(lo)):
                    d["pred_lo"], d["pred_hi"] = lo, hi
                fh.write(json.dumps(d) + "\n")
    write_preds(ppath, Pp)
    base_cfg = {"task_type": "regression", "objective": "spatial_pollution",
                "estimand": "ambient_pm25_at_location (CPCB-equivalent hourly PM2.5)",
                "truth_set": "cpcb_reference_leave_station_out (prospective: truth stored after the committed prediction)",
                "availability": "operational_nowcast",
                "split": {"kind": "prospective + leave-station-out (M0: at-station persistence ceiling)", "window": [str(t0), str(t1)]},
                "exclusion_policy": "rows whose CPCB value was stored before the prediction was committed are excluded and counted; nulls are never imputed",
                "code_version": f"{rc['runner_version']} code_sha256={code_sha}", "config_sha256": config_sha,
                "config_files_sha256": file_sha, "seed": SEED}
    cfg = dict(base_cfg, dataset_refs=[{"id": os.path.basename(a.truth), "sha256": sha(a.truth)}, {"id": "truth.ndjson", "sha256": sha(tpath)}],
               models=MODELS, group_by=groups, ablation_baseline="M1")
    probs = S.validate_config(cfg)
    json.dump(cfg, open(cpath, "w"), indent=1)
    truth_rows = [json.loads(l) for l in open(tpath)]; pred_rows = [json.loads(l) for l in open(ppath)]
    res = S.score(cfg, truth_rows, pred_rows)
    res_crit = S.score(dict(cfg, models=CRIT_MODELS, group_by=["station", "week"]), truth_rows, pred_rows)

    # E bundle: the fallback estimate, scored per method used (group E_method); never pooled with the models
    Ep = Est[Est.primary & Est.row_id.isin(set(T.row_id))] if not Est.empty else Est
    e_res = None
    if not Ep.empty:
        em = Ep.drop_duplicates("row_id").set_index("row_id").method
        et_path, ep_path, ec_path = (os.path.join(a.emit, f"{a.name}_E_{k}") for k in ("truth.ndjson", "predictions.ndjson", "config.json"))
        with open(et_path, "w") as fh:
            for r in T.itertuples():
                fh.write(json.dumps({"row_id": r.row_id, "y_true": r.y, "station": r.station, "E_method": str(em.get(r.row_id))}) + "\n")
        write_preds(ep_path, Ep, model_of=lambda r: "E")
        ecfg = dict(base_cfg, dataset_refs=[{"id": "E_truth.ndjson", "sha256": sha(et_path)}], models=["E"], group_by=["E_method", "station"],
                    estimand="ambient_pm25_at_location via the fallback hierarchy (mixed methods; NOT the primary model)")
        json.dump(ecfg, open(ec_path, "w"), indent=1)
        e_res = S.score(ecfg, [json.loads(l) for l in open(et_path)], [json.loads(l) for l in open(ep_path)])

    # 4. wide frame for paired statistics
    Wd = T.set_index("row_id")[["station", "H", "y", "week", "regime"]].copy()
    for m in MODELS:
        sub = Pp[Pp.model == m].drop_duplicates("row_id").set_index("row_id")
        Wd[m] = pd.to_numeric(sub.y_pred, errors="coerce").reindex(Wd.index)
        if m in ("M6", "M7", "M8") and "pred_lo" in sub:
            Wd[m + "_lo"] = pd.to_numeric(sub.pred_lo, errors="coerce").reindex(Wd.index)
            Wd[m + "_hi"] = pd.to_numeric(sub.pred_hi, errors="coerce").reindex(Wd.index)
    com_all = Wd[MODELS + ["y"]].notna().all(axis=1)
    com = Wd[CRIT_MODELS + ["y"]].notna().all(axis=1)
    C = Wd[com].copy()
    Wr = Wd.reset_index()

    comparisons = {k: paired(Wr, x, y, hours) for k, (x, y) in PAIRS.items()}
    for k, (x, y) in PAIRS.items():
        comparisons[k]["by_station"] = {s: paired(Wr[Wr.station == s], x, y, hours) for s in stations}
    # M8 vs M7: explicit test against the pre-registered practical threshold
    m87 = comparisons["H4 M8-M7"]
    ci = (m87.get("bootstrap_24h (primary)") or {}).get("ci95")
    m8m7 = {"diff": m87["diff"], "ci95_24h": ci, "ci95_168h": (m87.get("bootstrap_168h") or {}).get("ci95"),
            "practical_threshold": PRACTICAL_THRESHOLD, "conclusion": practical_conclusion(ci)}
    # power note: minimum detectable difference at 8 weeks from this window's 24 h-block SE (approximate)
    power = {}
    for k in ("H1 M7-M1", "H4 M8-M7"):
        se = (comparisons[k].get("bootstrap_24h (primary)") or {}).get("se")
        if se:
            se8 = se * math.sqrt(len(hours) / (56 * 24))
            power[k] = {"se_this_window": se, "se_8_weeks_approx": r2(se8, 3), "mdd_80pct_power_alpha05": r2(2.8 * se8)}
    power["note"] = ("approximate: SE from the 24 h moving-block bootstrap of this window, scaled by sqrt(window / 8 weeks); "
                     "MDD = (1.96 + 0.84) x SE. Assumes the 8-week error process resembles this window's (it will not if "
                     "winter episodes dominate).")

    by_regime = {g: {m: r2((d[m] - d.y).abs().mean()) for m in MODELS} | {"n": int(len(d))} for g, d in C.groupby("regime")}
    by_week = {g: {m: r2((d[m] - d.y).abs().mean()) for m in MODELS} | {"n": int(len(d))} for g, d in C.groupby("week")}
    eps = episodes(Wr[Wr.row_id.isin(C.index)], stations)
    ep = {"definition": f"CPCB >= {EPISODE['threshold']} ug/m3 for >= {EPISODE['min_hours']} consecutive QA-ok hours at a station (a priori)",
          "n_episodes": len(eps), "hours": int(sum(len(g) for g in eps)), "models": episode_metrics(eps, MODELS)}

    def cov(df, m):
        if m + "_lo" not in df:
            return None, 0, None
        k = df[m + "_lo"].notna() & df[m + "_hi"].notna()
        if not k.any():
            return None, 0, None
        d = df[k]
        return float(((d.y >= d[m + "_lo"]) & (d.y <= d[m + "_hi"])).mean()), int(k.sum()), float((d[m + "_hi"] - d[m + "_lo"]).mean())
    intervals = {m: {"overall": dict(zip(("coverage", "n", "mean_width"), [r2(x, 3) if isinstance(x, float) else x for x in cov(C, m)])),
                     "by_station": {s: dict(zip(("coverage", "n", "mean_width"), [r2(x, 3) if isinstance(x, float) else x for x in cov(C[C.station == s], m)])) for s in stations},
                     "by_regime": {g: dict(zip(("coverage", "n", "mean_width"), [r2(x, 3) if isinstance(x, float) else x for x in cov(d, m)])) for g, d in C.groupby("regime")}}
                 for m in ("M6", "M7", "M8")}

    stab = {}
    for m in MODELS:
        X = Wd[Wd[m].notna()]
        db = (X[m] - X.y).groupby(X.H.dt.floor("D")).mean()
        ww = worst_week(Wd[com_all], m)
        stab[m] = {"sd_daily_bias_own": r2(db.std()) if len(db) > 1 else None, "worst_week_mae_common_all": r2(ww[0]), "worst_week": ww[1]}

    # 5. availability (a) source, (b) conditional model, (c) end-to-end E; latency and staleness
    Pw = P  # every committed line in the window, primary or not
    avail = {}
    if not Est.empty:
        E1 = Est.drop_duplicates(["target_hour", "station"])
        src = E1.drop_duplicates("target_hour").set_index("H").input_freshness
        lc_present = src.map(lambda f: bool(f["lowcost"]["present"])).reindex(hours, fill_value=False)
        cams = src.map(lambda f: f["cams_age_h"]).reindex(hours)
        cp = {s: src.map(lambda f, s=s: f["cpcb_age_h"].get(s)).reindex(hours) for s in stations}
        avail["a_source"] = {
            "definition": "share of window hours whose input was present and fresh at issuance (lowcost: hour H-1; CPCB: label H-1; CAMS: hour H); 'within limits' = usable by the models (CPCB <= 24 h, CAMS <= 6 h)",
            "lowcost_fresh": r2(lc_present.mean(), 4),
            "cams_fresh": r2((cams == 0).mean(), 4), "cams_within_limits": r2(cams.notna().mean(), 4),
            "cpcb_fresh": {s: r2((v == 1).mean(), 4) for s, v in cp.items()},
            "cpcb_within_limits": {s: r2(v.notna().mean(), 4) for s, v in cp.items()}}
    cond = {}
    for m in MODELS:
        d = Pw[Pw.model == m]
        n_sh = len(stations) * len(hours)
        ip = d[d.inputs_present.astype(bool)] if "inputs_present" in d else d
        cond[m] = {"lines": int(len(d)), "inputs_present": int(len(ip)),
                   "value_given_inputs_present": r2(ip.y_pred.notna().mean(), 4) if len(ip) else None,
                   "value_share_of_station_hours": r2(d.y_pred.notna().sum() / n_sh, 4) if n_sh else None}
    avail["b_conditional_model"] = {"definition": "share of lines with a value among lines whose input streams were present at issuance", "models": cond}
    if not Est.empty:
        E1 = Est.drop_duplicates(["target_hour", "station"])
        n_sh = len(stations) * len(hours)
        mix = E1.method.fillna("none").value_counts().to_dict()
        avail["c_end_to_end_E"] = {"definition": "share of window station-hours with a usable fallback estimate E", "share": r2(E1.y_pred.notna().sum() / n_sh, 4),
                                   "issued_before_truth_stored": r2(E1.primary.sum() / n_sh, 4),
                                   "method_mix": {k: int(v) for k, v in mix.items()}}
    lat = (Pw.pa - (Pw.H + pd.Timedelta(hours=1))) / pd.Timedelta(minutes=1)
    stale = {}
    if not Est.empty:
        f = Est.drop_duplicates("target_hour").input_freshness
        stale = {"lowcost_newest_hour_age_h": dist(f.map(lambda x: x["lowcost"]["newest_hour_age_h"])),
                 "cams_age_h": dist(f.map(lambda x: x["cams_age_h"])),
                 "cpcb_age_h": {s: dist(f.map(lambda x, s=s: x["cpcb_age_h"].get(s))) for s in stations}}
    avail["latency"] = {"predicted_at_minus_end_of_target_hour_min": dist(lat),
                        "note": "the target hour H is the CPCB label hour [H, H+1h); negative = issued before that hour ended",
                        "input_staleness": stale}
    committed_hours = Pw.H.nunique()

    # 6. acceptance criteria (on the common population of M1, M6, M7, M8)
    mae = lambda df, m: float((df[m] - df.y).abs().mean()) if len(df) else float("nan")
    st_wins = {s: (mae(C[C.station == s], "M7") < mae(C[C.station == s], "M1")) for s in stations if (C.station == s).any()}
    wk = {w: (mae(g, "M7"), mae(g, "M1")) for w, g in C.groupby("week")}
    c7, c8 = cov(C, "M7"), cov(C, "M8")
    A = {
        "A1": {"pass": bool(mae(C, "M7") < mae(C, "M1") and sum(st_wins.values()) >= 2), "M7_mae": r2(mae(C, "M7")),
               "M1_mae": r2(mae(C, "M1")), "stations_M7_better": st_wins},
        "A2": {"pass": bool(c7[0] is not None and c8[0] is not None and 0.75 <= c7[0] <= 0.85 and 0.75 <= c8[0] <= 0.85),
               "M7_coverage": r2(c7[0], 3), "M7_interval_n": c7[1], "M8_coverage": r2(c8[0], 3), "M8_interval_n": c8[1],
               "note": "rows without an interval (fewer than 3 days of residuals) are not counted"},
        "A3": {"pass": bool(mae(C, "M7") <= 30 and abs(float((C.M7 - C.y).mean())) <= 10), "M7_mae": r2(mae(C, "M7")),
               "M7_bias": r2(float((C.M7 - C.y).mean())) if len(C) else None},
        "A4": {"pass": bool(len(C) and worst_week(C, "M7")[0] <= worst_week(C, "M6")[0]),
               "M7_worst_week": worst_week(C, "M7"), "M6_worst_week": worst_week(C, "M6")},
        "A5": {"pass": bool(all(v[0] <= 2 * v[1] for v in wk.values())), "weekly_M7_M1": {w: [r2(x), r2(y)] for w, (x, y) in wk.items()}},
        "A6": {"pass": bool(committed_hours / len(hours) >= 0.9) if len(hours) else False,
               "definition": "pipeline availability: share of window hours with committed prediction lines (baselines are issued even when low-cost data are missing)",
               "hours_with_committed_predictions": int(committed_hours), "hours_in_window": len(hours),
               "share": r2(committed_hours / len(hours), 4) if len(hours) else None},
    }
    # retrospective diagnostic only (NOT a P1 model, never in the criteria): same-hour M1, as the offline references
    diag = {}
    if len(coords) == len(stations):
        r1 = []
        for _, r in C.iterrows():
            vs, ws = [], []
            for o in stations:
                if o != r.station and r.H in W.index and okW.at[r.H, o] and np.isfinite(W.at[r.H, o]):
                    dk = km(coords.at[r.station, "lat"], coords.at[r.station, "lon"], coords.at[o, "lat"], coords.at[o, "lon"])
                    vs.append(W.at[r.H, o]); ws.append(1 / dk ** 2)
            r1.append(np.dot(vs, ws) / sum(ws) if vs else np.nan)
        C["M1_retro_same_hour"] = r1
        k = C.M1_retro_same_hour.notna()
        diag = {"M1_retro_same_hour_mae_on_common": r2((C.M1_retro_same_hour[k] - C.y[k]).abs().mean()),
                "M1_mae_same_rows": r2((C.M1[k] - C.y[k]).abs().mean()), "rows": int(k.sum())}
    report = {"window": [str(t0), str(t1)], "replay": a.replay, "integrity": integ, "config_problems": probs,
              "population": {"truth_qa_ok_rows": int(len(T) + len(excluded_truth_known)), "excluded_truth_known_at_prediction": len(excluded_truth_known),
                             "scored_rows": int(len(T)), "common_all_models": int(com_all.sum()), "common_criteria_models": int(com.sum())},
              "leakage_check": {"lines_marked_truth_unknown_but_truth_stored_before_predicted_at": int(len(leak))},
              "metrics": res, "metrics_criteria_models": res_crit,
              "paired_comparisons": comparisons, "M8_vs_M7": m8m7, "power_note": power,
              "by_regime_common": by_regime, "by_week_common": by_week, "episodes": ep, "intervals": intervals,
              "stability": stab, "availability": avail, "fallback_E": e_res, "acceptance": A, "diagnostics_retrospective": diag}
    # fault-injection shadow (reported separately, never mixed with primary)
    Fl = L.read_all(os.path.join(a.out, "faults"))
    if Fl:
        F = pd.DataFrame(Fl); F["H"] = pd.to_datetime(F.target_hour, utc=True); F = F[(F.H >= t0) & (F.H < t1)]
        F["row_id"] = F.station + "@" + F.H.dt.strftime("%Y-%m-%dT%H")
        F = F[F.row_id.isin(set(T.row_id))]
        yv = T.set_index("row_id").y
        out = {}
        for (wk_, fault, anchor), g in F.groupby([F.fault.map(lambda x: x["iso_week"]), F.fault.map(lambda x: x["fault"]), F.fault.map(lambda x: x["anchor"])]):
            e = {}
            for m in ("M6", "M7"):
                sh = pd.to_numeric(g[g.model == f"{m}_fault"].set_index("row_id").y_pred, errors="coerce").dropna()
                pr = Wd[m].reindex(sh.index)
                k = pr.notna()
                e[m] = {"n": int(k.sum()), "mae_injected": r2((sh[k] - yv[sh.index[k]]).abs().mean()) if k.any() else None,
                        "mae_clean_same_rows": r2((pr[k] - yv[sh.index[k]]).abs().mean()) if k.any() else None}
            out[wk_] = {"fault": fault, "anchor": anchor, **e}
        report["fault_injection_contamination_robustness"] = out
    json.dump(report, open(os.path.join(a.emit, f"{a.name}_report.json"), "w"), indent=1, default=str)
    short = {m: {k: res["models"][m]["common"].get(k) for k in ("n", "mae", "bias", "rmse", "r2", "interval_coverage")} for m in MODELS}
    print(json.dumps({"population": report["population"], "common": short, "acceptance": {k: v["pass"] for k, v in A.items()},
                      "M8_vs_M7": m8m7, "leakage_check": report["leakage_check"]}, indent=1, default=str))
    return report


if __name__ == "__main__":
    main()
