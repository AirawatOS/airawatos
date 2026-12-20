"""P1 scoring (protocol 4): joins committed predictions with CPCB truth stored AFTER the prediction, computes the
protocol metrics, strata and acceptance criteria A1-A6, and emits Model Lab files (config JSON, truth.ndjson,
predictions.ndjson) for the generic experiment scorer (vendored unchanged as p1runner/modellab_scorer.py).

Usage:
  python score.py --out OUT_DIR --truth readings.csv --from 2026-12-21T00:00Z --to 2027-02-15T00:00Z --emit DIR
                  [--fire fire.csv] [--replay] [--name p1]
--truth: a later registry extract in the readings.csv format (only origin caaqms rows are used). The reference's
         availability time (tx_from) is the EARLIEST stored_at of that (station, hour); its value is the latest version.
--replay: committed_at = predicted_at (the replay's simulated clock). Otherwise committed_at = max(predicted_at,
          written_at), so a line written late can never be scored as if it were committed earlier.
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


def regime(y):
    for lo, hi, n in REGIMES:
        if lo <= y < hi:
            return n
    return "n/a"


def load_truth(path, stations, qa_cfg):
    r = pd.read_csv(path, dtype={"sensor_id": str, "origin": str})
    r = r[r.origin == "caaqms"].copy()
    r["observed_at"] = pd.to_datetime(r.observed_at, utc=True, format="ISO8601")
    r["stored_at"] = pd.to_datetime(r.stored_at, utc=True, format="ISO8601")
    r["pm25"] = pd.to_numeric(r.pm25, errors="coerce")
    r["station"] = r.sensor_id.map(lambda s: station_of(s, stations))
    r = r[r.station.notna()]
    tx = r.groupby(["station", "observed_at"]).stored_at.min()
    last = r.sort_values("stored_at").drop_duplicates(["station", "observed_at"], keep="last").set_index(["station", "observed_at"])
    W = last.pm25.unstack("station")
    W = W.reindex(pd.date_range(W.index.min(), W.index.max(), freq="h")).reindex(columns=stations)
    ok, _ = Q.qa_ok(W, pd.Series(dtype=object), {**qa_cfg, "clip": {**qa_cfg["clip"], "networks": []}})
    coords = r.sort_values("stored_at").drop_duplicates("station", keep="last").set_index("station")[["lat", "lon"]]
    return W, ok, tx, coords


def worst_week(df, m):
    g = df.groupby("week").apply(lambda x: (x[m] - x.y).abs().mean(), include_groups=False)
    return (float(g.max()), str(g.idxmax())) if len(g) else (None, None)


def boot_week(df, a, b, n=2000, seed=SEED):
    """Weekly block bootstrap 95% CI of MAE(a) - MAE(b) (protocol 4)."""
    rng = np.random.default_rng(seed)
    g = df.assign(ea=(df[a] - df.y).abs(), eb=(df[b] - df.y).abs()).groupby("week")[["ea", "eb"]].agg(["sum", "count"])
    sa, sb, c = g[("ea", "sum")].to_numpy(), g[("eb", "sum")].to_numpy(), g[("ea", "count")].to_numpy()
    if len(c) < 2:
        return None
    out = []
    for _ in range(n):
        i = rng.integers(0, len(c), len(c))
        out.append(sa[i].sum() / c[i].sum() - sb[i].sum() / c[i].sum())
    return [round(float(np.percentile(out, 2.5)), 2), round(float(np.percentile(out, 97.5)), 2)]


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

    # 0. integrity of the append-only logs
    integ = {}
    for d in ("predictions", "eligibility", "faults"):
        p = os.path.join(a.out, d)
        integ[d] = dict(zip(("ok", "lines", "problem"), L.verify(p))) if os.path.isdir(p) else {"ok": True, "lines": 0, "problem": None}
    if not integ["predictions"]["ok"]:
        raise SystemExit(f"prediction log hash chain broken: {integ['predictions']['problem']}")

    # 1. truth
    W, okW, tx, coords = load_truth(a.truth, stations, rc["qa"])
    # 2. predictions
    P = pd.DataFrame(L.read_all(os.path.join(a.out, "predictions")))
    P["H"] = pd.to_datetime(P.target_hour, utc=True)
    P = P[(P.H >= t0) & (P.H < t1)].copy()
    pa = pd.to_datetime(P.predicted_at, utc=True)
    P["committed_at"] = pa if a.replay else np.maximum(pa, pd.to_datetime(P.written_at, utc=True))
    P["tx_from"] = [tx.get((s, h), pd.NaT) for s, h in zip(P.station, P.H)]
    leak = P[(~P.truth_known_at_prediction) & P.tx_from.notna() & (P.tx_from <= pd.to_datetime(P.predicted_at, utc=True))]
    P["primary"] = (~P.truth_known_at_prediction) & (P.tx_from.isna() | (P.committed_at < P.tx_from))

    # 3. population: QA-ok truth (station, hour) in the window; rows whose predictions were all committed after the
    #    reference was stored are excluded and counted
    hours = pd.date_range(t0, t1 - pd.Timedelta(hours=1), freq="h")
    rows = []
    for s in stations:
        for h in hours:
            if h in W.index and okW.at[h, s] and np.isfinite(W.at[h, s]):
                rows.append((s, h, float(W.at[h, s])))
    T = pd.DataFrame(rows, columns=["station", "H", "y"])
    T["row_id"] = T.station + "@" + T.H.dt.strftime("%Y-%m-%dT%H")
    P["row_id"] = P.station + "@" + P.H.dt.strftime("%Y-%m-%dT%H")
    any_pred = set(P.row_id); prim_rows = set(P.row_id[P.primary])
    excluded_truth_known = sorted((set(T.row_id) & any_pred) - prim_rows)
    T = T[~T.row_id.isin(excluded_truth_known)].copy()
    Pp = P[P.primary & P.row_id.isin(set(T.row_id))]

    # strata from the M7 line of each row
    m7 = Pp[Pp.model == "M7"].set_index("row_id")
    def m7_strata(rid):
        if rid not in m7.index:
            return "no M7 line", "no M7 line"
        g = m7.at[rid, "inputs"].get("gains", {})
        nets = "+".join(sorted(g)) or "none"
        ages = [v.get("age_days") for v in g.values() if v.get("age_days") is not None]
        return nets, (f"{min(ages)}d" if ages else "no gain")
    st = [m7_strata(r) for r in T.row_id]
    T["network"] = [x[0] for x in st]; T["ref_avail"] = [x[1] for x in st]
    iso = T.H.dt.isocalendar(); T["week"] = iso.year.astype(str) + "-W" + iso.week.astype(str).str.zfill(2)
    T["regime"] = T.y.map(regime)
    if a.fire:
        F = pd.read_csv(a.fire); F["hour"] = pd.to_datetime(F.hour, utc=True, format="ISO8601")
        fi = F.set_index("hour").upwind_index.reindex(T.H)
        q = fi.quantile([1 / 3, 2 / 3]).to_numpy()
        T["fire_tertile"] = np.where(fi.isna(), "n/a", np.where(fi <= q[0], "low", np.where(fi <= q[1], "mid", "high")))
    else:
        T["fire_tertile"] = "n/a (no fire input)"
    groups = ["station", "week", "regime", "ref_avail", "network", "fire_tertile"]

    # 4. Model Lab files
    tpath, ppath, cpath = (os.path.join(a.emit, f"{a.name}_{k}") for k in ("truth.ndjson", "predictions.ndjson", "config.json"))
    with open(tpath, "w") as fh:
        for r in T.itertuples():
            fh.write(json.dumps({"row_id": r.row_id, "y_true": r.y, **{g: getattr(r, g) for g in groups}}) + "\n")
    with open(ppath, "w") as fh:
        for r in Pp.itertuples():
            if r.y_pred is None or (isinstance(r.y_pred, float) and math.isnan(r.y_pred)):
                continue
            d = {"row_id": r.row_id, "model": r.model, "y_pred": r.y_pred}
            lo, hi = getattr(r, "pred_lo", None), getattr(r, "pred_hi", None)
            if lo is not None and hi is not None and not (isinstance(lo, float) and math.isnan(lo)):
                d["pred_lo"], d["pred_hi"] = lo, hi
            fh.write(json.dumps(d) + "\n")
    sha = lambda p: "sha256:" + hashlib.sha256(open(p, "rb").read()).hexdigest()
    cfg = {"task_type": "regression", "objective": "spatial_pollution",
           "estimand": "ambient_pm25_at_location (CPCB-equivalent hourly PM2.5)",
           "truth_set": "cpcb_reference_leave_station_out (prospective: truth stored after the committed prediction)",
           "availability": "operational_nowcast",
           "dataset_refs": [{"id": os.path.basename(a.truth), "sha256": sha(a.truth)}, {"id": "truth.ndjson", "sha256": sha(tpath)}],
           "split": {"kind": "prospective + leave-station-out (M0: at-station persistence ceiling)", "window": [str(t0), str(t1)]},
           "exclusion_policy": "rows whose CPCB value was stored before the prediction was committed are excluded and counted; nulls are never imputed",
           "models": MODELS, "code_version": f"{rc['runner_version']} code_sha256={code_sha}", "config_sha256": config_sha,
           "config_files_sha256": file_sha, "seed": SEED, "group_by": groups, "ablation_baseline": "M1"}
    probs = S.validate_config(cfg)
    json.dump(cfg, open(cpath, "w"), indent=1)
    truth_rows = [json.loads(l) for l in open(tpath)]; pred_rows = [json.loads(l) for l in open(ppath)]
    res = S.score(cfg, truth_rows, pred_rows)
    res_crit = S.score(dict(cfg, models=CRIT_MODELS, group_by=["station", "week"]), truth_rows, pred_rows)

    # 5. temporal stability, worst week, bootstrap, acceptance
    Wd = T.set_index("row_id")[["station", "H", "y", "week"]].copy()
    for m in MODELS:
        Wd[m] = Pp[Pp.model == m].drop_duplicates("row_id").set_index("row_id").y_pred.reindex(Wd.index).astype(float)
    lohi = {m: Pp[Pp.model == m].drop_duplicates("row_id").set_index("row_id")[["pred_lo", "pred_hi"]].reindex(Wd.index).astype(float)
            for m in ("M6", "M7", "M8") if "pred_lo" in Pp}
    com_all = Wd[MODELS + ["y"]].notna().all(axis=1)
    com = Wd[CRIT_MODELS + ["y"]].notna().all(axis=1)
    C = Wd[com].copy()
    stab = {}
    for m in MODELS:
        X = Wd[Wd[m].notna()]
        db = (X[m] - X.y).groupby(X.H.dt.floor("D")).mean()
        ww = worst_week(Wd[com_all], m) if com_all.any() else (None, None)
        stab[m] = {"sd_daily_bias_own": round(float(db.std()), 2) if len(db) > 1 else None,
                   "worst_week_mae_common_all": None if ww[0] is None else round(ww[0], 2), "worst_week": ww[1]}
    boots = {"H1 M7-M1": boot_week(C, "M7", "M1"), "H2 M6-M5": boot_week(Wd[Wd[["M6", "M5"]].notna().all(axis=1)], "M6", "M5"),
             "H3 M7-M6": boot_week(C, "M7", "M6"), "H4 M8-M7": boot_week(C, "M8", "M7"),
             "H6 M2-M7": boot_week(Wd[Wd[["M2", "M7"]].notna().all(axis=1)], "M2", "M7")}
    mae = lambda df, m: float((df[m] - df.y).abs().mean()) if len(df) else float("nan")
    def cov(df, m):
        if m not in lohi:
            return None
        lh = lohi[m].reindex(df.index)
        k = lh.notna().all(axis=1)
        return (float(((df.y[k] >= lh.pred_lo[k]) & (df.y[k] <= lh.pred_hi[k])).mean()), int(k.sum())) if k.any() else (None, 0)
    st_wins = {s: (mae(C[C.station == s], "M7") < mae(C[C.station == s], "M1")) for s in stations if (C.station == s).any()}
    wk = {w: (mae(g, "M7"), mae(g, "M1")) for w, g in C.groupby("week")}
    c7, c8 = cov(C, "M7"), cov(C, "M8")
    hours_all = len(hours)
    committed_hours = P.drop_duplicates("H").H.nunique()
    m7_nonnull = Pp[(Pp.model == "M7") & Pp.y_pred.notna()].row_id.nunique()
    A = {
        "A1": {"pass": bool(mae(C, "M7") < mae(C, "M1") and sum(st_wins.values()) >= 2), "M7_mae": round(mae(C, "M7"), 2),
               "M1_mae": round(mae(C, "M1"), 2), "stations_M7_better": st_wins},
        "A2": {"pass": bool(c7 and c8 and c7[0] is not None and c8[0] is not None and 0.75 <= c7[0] <= 0.85 and 0.75 <= c8[0] <= 0.85),
               "M7_coverage": None if not c7 or c7[0] is None else round(c7[0], 3), "M7_interval_n": c7[1] if c7 else 0,
               "M8_coverage": None if not c8 or c8[0] is None else round(c8[0], 3), "M8_interval_n": c8[1] if c8 else 0,
               "note": "rows without an interval (fewer than 3 days of residuals) are not counted"},
        "A3": {"pass": bool(mae(C, "M7") <= 30 and abs(float((C.M7 - C.y).mean())) <= 10), "M7_mae": round(mae(C, "M7"), 2),
               "M7_bias": round(float((C.M7 - C.y).mean()), 2) if len(C) else None},
        "A4": {"pass": bool(worst_week(C, "M7")[0] <= worst_week(C, "M6")[0]) if len(C) else False,
               "M7_worst_week": worst_week(C, "M7"), "M6_worst_week": worst_week(C, "M6")},
        "A5": {"pass": bool(all(v[0] <= 2 * v[1] for v in wk.values())), "weekly_M7_M1": {w: [round(x, 2), round(y, 2)] for w, (x, y) in wk.items()}},
        "A6": {"pass": bool(committed_hours / hours_all >= 0.9) if hours_all else False, "hours_with_committed_predictions": int(committed_hours),
               "hours_in_window": hours_all, "share": round(committed_hours / hours_all, 4) if hours_all else None,
               "M7_nonnull_station_hours_in_population": int(m7_nonnull), "population_station_hours": int(len(T))},
    }
    # retrospective diagnostic only (NOT a P1 model, never in the criteria): M1 with the other stations' SAME-hour
    # values (as the Gate 4/5 offline reference interpolation used); quantifies the cost of operational latency.
    diag = {}
    if len(coords) == len(stations):
        r1 = []
        for rid, r in C.iterrows():
            vs, ws = [], []
            for o in stations:
                if o != r.station and r.H in W.index and okW.at[r.H, o] and np.isfinite(W.at[r.H, o]):
                    d = km(coords.at[r.station, "lat"], coords.at[r.station, "lon"], coords.at[o, "lat"], coords.at[o, "lon"])
                    vs.append(W.at[r.H, o]); ws.append(1 / d ** 2)
            r1.append(np.dot(vs, ws) / sum(ws) if vs else np.nan)
        C["M1_retro_same_hour"] = r1
        k = C.M1_retro_same_hour.notna()
        diag["M1_retro_same_hour_mae_on_common"] = round(float((C.M1_retro_same_hour[k] - C.y[k]).abs().mean()), 2)
        diag["M1_mae_same_rows"] = round(float((C.M1[k] - C.y[k]).abs().mean()), 2)
        diag["rows"] = int(k.sum())
    report = {"window": [str(t0), str(t1)], "replay": a.replay, "integrity": integ, "config_problems": probs,
              "population": {"truth_qa_ok_rows": int(len(T) + len(excluded_truth_known)), "excluded_truth_known_at_prediction": len(excluded_truth_known),
                             "scored_rows": int(len(T)), "common_all_models": int(com_all.sum()), "common_criteria_models": int(com.sum())},
              "leakage_check": {"lines_marked_truth_unknown_but_truth_stored_before_predicted_at": int(len(leak))},
              "metrics": res, "metrics_criteria_models": res_crit, "stability": stab, "bootstrap_week_95ci_mae_diff": boots,
              "acceptance": A, "diagnostics_retrospective": diag}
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
                sh = g[g.model == f"{m}_fault"].set_index("row_id").y_pred.dropna().astype(float)
                pr = Wd[m].reindex(sh.index)
                k = pr.notna()
                e[m] = {"n": int(k.sum()), "mae_injected": round(float((sh[k] - yv[sh.index[k]]).abs().mean()), 2) if k.any() else None,
                        "mae_clean_same_rows": round(float((pr[k] - yv[sh.index[k]]).abs().mean()), 2) if k.any() else None}
            out[wk_] = {"fault": fault, "anchor": anchor, **e}
        report["fault_injection_contamination_robustness"] = out
    json.dump(report, open(os.path.join(a.emit, f"{a.name}_report.json"), "w"), indent=1, default=str)
    short = {m: {k: res["models"][m]["common"].get(k) for k in ("n", "mae", "bias", "rmse", "r2", "interval_coverage")} for m in MODELS}
    print(json.dumps({"population": report["population"], "common": short, "acceptance": {k: v["pass"] for k, v in A.items()},
                      "leakage_check": report["leakage_check"]}, indent=1))
    return report


if __name__ == "__main__":
    main()
