"""Gate 5 eligibility experiments (a) leave-one-anchor-out, (b) contaminated anchors, (c) robust network gain,
(d) eligibility-aware spatial estimation. Truth A = CPCB leave-station-out (physical). Primary alignment: low-cost t
-> CPCB t+1; lag 0 = sensitivity. Rules are frozen in eligibility.py (tuning period Aug-Oct) before any November run.
Usage: python -W ignore run_experiments.py [--quick]"""
import hashlib, json, sys, time, itertools, pickle, os
import numpy as np, pandas as pd

HERE = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/gate5/eligibility"
sys.path.insert(0, HERE); sys.path.insert(0, "/Users/manishsv/.claude/jobs/8ad4875a/tmp/gate4/c6_sensor_health")
from c6_data import load, SNAP  # noqa: E402
import eligibility as E  # noqa: E402
import detectors as Dt  # noqa: E402

SEED = 20261220; RNG = np.random.default_rng(SEED); L_KM = 9.0
QUICK = "--quick" in sys.argv
sha = {l.split()[1]: l.split()[0] for l in open(f"{SNAP}/SHA256SUMS")}
CODE = {f: hashlib.sha256(open(f"{HERE}/{f}", "rb").read()).hexdigest()[:12] for f in ("eligibility.py", "run_experiments.py")}
T0 = time.time(); log = lambda *a: print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)

W = load(); S = pd.read_parquet(f"{SNAP}/sensors.parquet").set_index("sensor_id"); meta = W["meta"]
X, OK, NET, CP = W["X"], W["ok"], W["net"], W["CPCB"]
REFS = list(CP.columns); short = lambda r: r.replace("idss-caaqms_", "").replace("_kanpur_uppcb", "")
DAYS = pd.date_range("2026-08-08", "2026-11-30", freq="D", tz="UTC")
NOV = (pd.Timestamp("2026-11-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC"))
OCT = (pd.Timestamp("2026-10-14", tz="UTC"), pd.Timestamp("2026-11-01", tz="UTC"))   # tuning period (in-sample)
GAIN_START = pd.Timestamp("2026-10-08", tz="UTC")   # CPCB starts 7 Oct: no pairs before
cpd = CP.notna().groupby(CP.index.floor("D")).sum().shift(1).reindex(DAYS)


def km(lat1, lon1, lat2, lon2):
    p = np.pi / 180; a = 0.5 - np.cos((lat2 - lat1) * p) / 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * (1 - np.cos((lon2 - lon1) * p)) / 2
    return 12742 * np.arcsin(np.sqrt(a))


# ------------------------------------------------------------------ evidence + frozen classification (all variants)
cache = f"{HERE}/_cache_evidence.pkl"
if os.path.exists(cache):
    H, C, RF, LRH, CAND, CLS = pickle.load(open(cache, "rb"))
else:
    H, C = E.health_evidence(X, OK, NET, DAYS); log("health evidence")
    RF, LRH = {}, {}
    for lag in (1, 0):
        RF[lag], LRH[lag], CAND = E.reference_evidence(X, OK, CP, meta, DAYS, lag=lag)
    log("reference evidence")
    CLS = {}
    for lag in (1, 0):
        for held in [None] + REFS:
            CLS[(lag, held)] = E.classify(H, RF[lag], meta, DAYS, list(X.columns), CAND, exclude_ref=held, cpcb_ids=REFS, cp_prev_day_ok=cpd)
    log("classified")
    pickle.dump((H, C, RF, LRH, CAND, CLS), open(cache, "wb"))
SENSORS = list(X.columns)
A_ALL = CLS[(1, None)]


def classes_wide(df):
    return df.pivot(index="day", columns="sensor_id", values="class")


# ------------------------------------------------------------------ evaluation machinery (truth A, leave-station-out)
lc_long = X.stack().rename("y").reset_index().rename(columns={"level_0": "hour_utc", "level_1": "sensor_id"})
lc_long.columns = ["hour_utc", "sensor_id", "y"]
okl = OK.stack(); lc_long = lc_long[okl.reindex(pd.MultiIndex.from_frame(lc_long[["hour_utc", "sensor_id"]])).values]
lc_long = lc_long[lc_long.y.between(0.5, 2000)]
lc_long["net"] = lc_long.sensor_id.map(NET); lc_long = lc_long.join(S[["lat", "lon"]], on="sensor_id")


def ref_idw(held, Tidx):
    hl = S.loc[held, ["lat", "lon"]]; others = [r for r in REFS if r != held]
    w = np.array([1 / km(hl.lat, hl.lon, S.loc[r, "lat"], S.loc[r, "lon"]) ** 2 for r in others])
    V = CP.loc[Tidx, others]; m = V.notna().to_numpy()
    return pd.Series((np.nan_to_num(V.to_numpy()) * w * m).sum(1) / np.where((w * m).sum(1) > 0, (w * m).sum(1), np.nan), index=Tidx)


def carry(gs):
    """gs: Series over DAYS of log gain; carry the last finite value forward <= gain_carry_forward_days."""
    return gs.ffill(limit=E.RULES["gain_carry_forward_days"])


def evaluate(held, gain, period=NOV, lag=1, spatial_ok=None, Xover=None):
    """gain: dict vendor -> Series(day -> log gain). spatial_ok: wide bool (day x sensor) or None (= all QA-ok)."""
    L = lc_long if Xover is None else Xover
    hl = S.loc[held, ["lat", "lon"]]
    T = L.hour_utc + pd.Timedelta(hours=lag)
    m = (T >= period[0]) & (T < period[1]); Z = L[m].copy(); Z["T"] = T[m]; Z["day"] = Z["T"].dt.floor("D")
    lg = np.full(len(Z), np.nan)
    for v, gs in gain.items():
        mv = (Z.net == v).to_numpy()
        lg[mv] = gs.reindex(Z.day[mv]).to_numpy()
    Z["cal"] = Z.y / np.exp(lg); Z = Z[np.isfinite(Z.cal)]
    if spatial_ok is not None:
        st = spatial_ok.stack(); st = st[st]
        keys = pd.MultiIndex.from_arrays([Z.day, Z.sensor_id]); Z = Z[keys.isin(st.index)]
    Z["dist"] = km(hl.lat, hl.lon, Z.lat.values, Z.lon.values)
    n = Z.groupby("T").cal.transform("size"); Z = Z[n >= 5]
    city = Z.groupby("T").cal.median(); Z["lres"] = np.log(Z.cal / Z["T"].map(city))
    Z = Z.sort_values(["T", "dist"]); Z["rk"] = Z.groupby("T").cumcount(); N8 = Z[Z.rk < 8].copy()
    N8["w"] = np.exp(-N8.dist / L_KM) * 0.35; N8["wr"] = N8.w * N8.lres
    agg = N8.groupby("T")[["w", "wr"]].sum(); res = agg.wr / (1 + agg.w)
    N8["wi"] = 1 / np.maximum(N8.dist, 0.2) ** 2; N8["wic"] = N8.wi * N8.cal; ai = N8.groupby("T")[["wi", "wic"]].sum()
    out = pd.DataFrame({"regional_lc_cal": city, "regional_plus_residual": city * np.exp(res), "cal_idw": ai.wic / ai.wi})
    y = CP[held]; idx = y[(y.index >= period[0]) & (y.index < period[1])].dropna().index
    out = out.reindex(idx); out["y"] = y.reindex(idx); out["station"] = short(held)
    out["row_id"] = out.station + "@" + idx.strftime("%Y-%m-%dT%H")
    return out


def gains_for(held, lag, anchor_rule, method, cls_df=None, LRHx=None, Hx=None, RFx=None, base=None):
    """anchor_rule: 'all' | 'hand_excl' | 'gated' | ('minus', a) | ('gated_minus', a) | ('set', [..])."""
    LR = LRH[lag] if LRHx is None else LRHx; Hh = H if Hx is None else Hx; Rr = RF[lag] if RFx is None else RFx
    cls = classes_wide(cls_df if cls_df is not None else CLS[(lag, held)])
    pool = [a for a in (CAND if base is None else base) if meta.at[a, "ref"] != held]
    out = {}
    for v in E.LC:
        pv = [a for a in pool if meta.at[a, "net"] == v]; vals = []
        for d in DAYS:
            if d < GAIN_START: vals.append(np.nan); continue
            if anchor_rule == "all": an = pv
            elif anchor_rule == "hand_excl": an = [a for a in pv if a != "idss-ehaej1m3"]
            elif anchor_rule == "gated": an = [a for a in pv if a in cls.columns and cls.at[d, a] == "anchor_eligible"]
            elif anchor_rule[0] == "minus": an = [a for a in pv if a != anchor_rule[1]]
            elif anchor_rule[0] == "gated_minus": an = [a for a in pv if a != anchor_rule[1] and a in cls.columns and cls.at[d, a] == "anchor_eligible"]
            wts = {a: E.reliability_weight(Hh, Rr, d, a) for a in an} if method == "reliability_weighted" else None
            vals.append(E.network_gain(LR, d, an, method, wts)[0] if an else np.nan)
        out[v] = carry(pd.Series(vals, index=DAYS))
    return out


def spatial_mask(cls_df):
    c = classes_wide(cls_df)
    return c.isin(["anchor_eligible", "spatial_eligible"])


def met(y, p):
    e = p - y; return {"n": int(len(y)), "mae": round(float(np.abs(e).mean()), 2), "bias": round(float(e.mean()), 2),
                       "rmse": round(float(np.sqrt((e ** 2).mean())), 2)}


def pop_hash(ids):
    h = hashlib.sha256()
    for r in sorted(map(str, ids)): h.update(r.encode()); h.update(b"\n")
    return "sha256:" + h.hexdigest()


def boot_diff(df, a, b, n=1000):
    """Station-day block bootstrap of MAE(a) - MAE(b) on a common population df."""
    k = df.station + df.index.strftime("%Y-%m-%d") if isinstance(df.index, pd.DatetimeIndex) else df.row_id.str[:-3]
    g = pd.DataFrame({"k": k.values, "ea": (df[a] - df.y).abs().values, "eb": (df[b] - df.y).abs().values}).groupby("k").agg(["sum", "count"])
    sa, sb, c = g[("ea", "sum")].values, g[("eb", "sum")].values, g[("ea", "count")].values; out = []
    for _ in range(n):
        i = RNG.integers(0, len(c), len(c)); out.append(sa[i].sum() / c[i].sum() - sb[i].sum() / c[i].sum())
    return [round(float(np.percentile(out, 2.5)), 2), round(float(np.percentile(out, 97.5)), 2)]


def run_arms(arms, lag=1, period=NOV, models=("regional_plus_residual", "regional_lc_cal")):
    """arms: name -> fn(held) -> (gain dict, spatial mask|None, Xover|None). Returns wide frame per station-hour."""
    frames = []
    for held in REFS:
        parts = {}
        for name, fn in arms.items():
            g, sm, xo = fn(held)
            o = evaluate(held, g, period, lag, sm, xo); parts[name] = o
        base = next(iter(parts.values()))[["y", "station", "row_id"]].copy()
        for name, o in parts.items():
            for m in models: base[f"{name}|{m}"] = o[m]
        base["reference_only_idw|ref"] = ref_idw(held, base.index)
        frames.append(base)
    return pd.concat(frames)


def summarise(F, cols, primary_pop_cols=None):
    cc = primary_pop_cols or cols
    common = F[cc + ["y"]].notna().all(axis=1)
    return {"common_rows": int(common.sum()), "population_hash": pop_hash(F.row_id[common]),
            "overall": {c: met(F.y[common].values, F[c][common].values) | {"coverage": round(float(F[c].notna().mean()), 3)} for c in cols if F[c][common].notna().all()},
            "own_population": {c: met(F.y[F[c].notna() & F.y.notna()].values, F[c][F[c].notna() & F.y.notna()].values) for c in cols},
            "by_station": {st: {c: met(F.y[common & (F.station == st)].values, F[c][common & (F.station == st)].values)["mae"] for c in cols if F[c][common].notna().all()} | {"n": int((common & (F.station == st)).sum())} for st in F.station.unique()}}, common


def write_modellab(name, F, cols, common, objective, extra_cfg, group_by=("station",), extra_groups=()):
    with open(f"{HERE}/{name}_truth.ndjson", "w") as f:
        for _, r in F[common].iterrows():
            f.write(json.dumps({"row_id": r.row_id, "y_true": float(r.y), "station": r.station, **{g: (r[g].item() if hasattr(r[g], "item") else r[g]) for g in extra_groups}}) + "\n")
    with open(f"{HERE}/{name}_predictions.ndjson", "w") as f:
        for c in cols:
            sub = F[common & F[c].notna()]
            for rid, v in zip(sub.row_id, sub[c]): f.write(json.dumps({"row_id": rid, "model": c, "y_pred": float(v)}) + "\n")
    cfg = {"task_type": "regression", "objective": objective, "estimand": "ambient_pm25_at_location (CPCB-equivalent hourly PM2.5)",
           "truth_set": "cpcb_reference_leave_station_out", "availability": "operational",
           "dataset_refs": [{"id": "G2_sensor_hour.parquet", "sha256": "sha256:" + sha["G2_sensor_hour.parquet"]},
                            {"id": "sensors.parquet", "sha256": "sha256:" + sha["sensors.parquet"]}],
           "split": {"kind": "leave-station-out + chronological", "rules_tuning_period": E.TUNING_PERIOD, "test": ["2026-11-01", "2026-11-30"]},
           "exclusion_policy": "held-out station's CPCB and every anchor near it excluded from rules and gains; no CPCB from day D used for day D",
           "models": list(cols), "code_version": f"eligibility.py@{CODE['eligibility.py']}+run_experiments.py@{CODE['run_experiments.py']} ({E.VERSION})",
           "seed": SEED, "group_by": list(group_by)} | extra_cfg
    json.dump(cfg, open(f"{HERE}/{name}_config.json", "w"), indent=1)


R = {"version": E.VERSION, "code": CODE, "dataset": {"path": SNAP, "G2_sha256": sha["G2_sensor_hour.parquet"], "sensors_sha256": sha["sensors.parquet"]},
     "seed": SEED, "rules": {k: (float(v) if isinstance(v, (float, np.floating)) else v) for k, v in E.RULES.items()},
     "tuning_period": E.TUNING_PERIOD, "alignment": {"primary": "low-cost t -> CPCB t+1", "sensitivity": "lag 0"},
     "candidate_anchors": {a: {"network": meta.at[a, "net"], "ref": short(meta.at[a, "ref"]), "km": round(float(meta.at[a, "ref_km"]), 3)} for a in CAND}}

# ------------------------------------------------------------------ 0. class tables + ehaej1m3 verification case
cw = classes_wide(A_ALL)
R["class_counts_by_month"] = {str(m): A_ALL[A_ALL.day.dt.month == m]["class"].value_counts().to_dict() for m in (8, 9, 10, 11)}
R["anchor_classes_by_week"] = {a: {str(d.date()): cw.at[d, a] for d in DAYS[::7]} for a in CAND}
eh = A_ALL[A_ALL.sensor_id == "idss-ehaej1m3"].set_index("day")
R["verification_case_ehaej1m3"] = {
    "note": "verification case, NOT a confirmed fault; no maintenance record exists",
    "class_counts": eh["class"].value_counts().to_dict(),
    "first_suspected_faulty_day": str(eh.index[eh["class"] == "suspected_faulty"].min().date()) if (eh["class"] == "suspected_faulty").any() else None,
    "classes_aug_oct": eh.loc[:"2026-10-31", "class"].value_counts().to_dict(), "classes_nov": eh.loc["2026-11-01":, "class"].value_counts().to_dict(),
    "weekly": {str(d.date()): {"class": eh.at[d, "class"], "reasons": eh.at[d, "reasons"],
                               "peer_ratio_x": round(float(np.exp(eh.at[d, "evidence"]["peer_ratio_log_7d"])), 3) if np.isfinite(eh.at[d, "evidence"].get("peer_ratio_log_7d", np.nan)) else None,
                               "ok_hours_7d": eh.at[d, "evidence"].get("ok_hours_7d")} for d in DAYS[::7]},
    "ratio_to_reference_x_weekly": {str(d.date()): round(float(np.exp(RF[1]["ref_ratio_log_7d"].at[d, "idss-ehaej1m3"])), 3) for d in DAYS[::7] if np.isfinite(RF[1]["ref_ratio_log_7d"].at[d, "idss-ehaej1m3"])},
    "other_aurassure_anchor_ratio_to_reference_x_weekly": {str(d.date()): round(float(np.exp(np.nanmedian(RF[1]["ref_ratio_log_7d"].loc[d, [a for a in CAND if a != "idss-ehaej1m3" and meta.at[a, 'net'] == 'aurassure']]))), 3) for d in DAYS[::7] if d >= pd.Timestamp('2026-10-14', tz='UTC')}}
nov = CLS[(1, None)]; nov = nov[(nov.day >= NOV[0]) & nov.sensor_id.isin(CAND) & (nov["class"] != "anchor_eligible")]
rs = nov.reasons.explode().str.replace(r"[0-9.+-]+", "#", regex=True)
R["nov_candidate_anchor_days_not_eligible_reasons"] = rs.value_counts().head(20).to_dict()
R["nov_anchor_eligible_days"] = {a: int(((CLS[(1, None)].sensor_id == a) & (CLS[(1, None)].day >= NOV[0]) & (CLS[(1, None)]["class"] == "anchor_eligible")).sum()) for a in CAND}
# Aug-Oct distributions behind thresholds
pr = H["peer_ratio_log_7d"].loc[:"2026-10-31"]
R["threshold_evidence_aug_oct"] = {n: {"abs_peer_ratio_log_quantiles": {str(q): round(float(pr[NET[NET == n].index].stack().abs().quantile(q)), 3) for q in (.5, .75, .9, .95, .99)},
                                       "share_beyond_log2": round(float((pr[NET[NET == n].index].stack().abs() > np.log(2)).mean()), 4),
                                       "share_beyond_log3": round(float((pr[NET[NET == n].index].stack().abs() > np.log(3)).mean()), 4)} for n in E.LC}
tl = RF[1]["timing_best_lag_h"].loc["2026-10-14":"2026-10-31", CAND].stack()
R["threshold_evidence_aug_oct"]["anchor_timing_best_lag_oct_share"] = tl.value_counts(normalize=True).round(3).to_dict()
with open(f"{HERE}/eligibility_assessments.ndjson", "w") as f:
    for _, r in A_ALL.iterrows():
        f.write(json.dumps({"day": str(r.day.date()), "sensor_id": r.sensor_id, "class": r["class"], "reasons": r.reasons, "window_utc": r.window,
                            "evidence": {k: (round(float(v), 4) if v is not None and np.isfinite(v) else None) for k, v in r.evidence.items()},
                            "rules_version": E.VERSION}) + "\n")
log("class tables")

# ------------------------------------------------------------------ (d) + (c): real data, Nov, primary lag 1
def arm(rule, method, spatial=False, lag=1):
    def f(held):
        return gains_for(held, lag, rule, method), (spatial_mask(CLS[(lag, held)]) if spatial else None), None
    return f


METHODS = ["pooled_median", "median_of_anchors", "huber", "trimmed_mean", "reliability_weighted"]
armsD = {"all_anchors_pooled_median(C5)": arm("all", "pooled_median"),
         "c5_hand_exclusion": arm("hand_excl", "pooled_median"),
         "eligibility_gain_only": arm("gated", "pooled_median"),
         "eligibility_aware(gain+spatial)": arm("gated", "pooled_median", spatial=True)}
armsC = {f"all_anchors_{m}": arm("all", m) for m in METHODS[1:]} | {"gated_median_of_anchors": arm("gated", "median_of_anchors")}
RES = {}
for lag in (1, 0):
    F = run_arms(armsD | (armsC if lag == 1 else {}), lag=lag); F["lag"] = lag
    RES[lag] = F; log("arms lag", lag)
F1 = RES[1]
dcols = [f"{a}|regional_plus_residual" for a in armsD] + [f"{a}|regional_lc_cal" for a in armsD] + ["reference_only_idw|ref"]
SD, comD = summarise(F1, dcols)
SD["bootstrap_95ci_mae_diff"] = {f"eligibility_aware - {b}": boot_diff(F1[comD], "eligibility_aware(gain+spatial)|regional_plus_residual", f"{b}|regional_plus_residual")
                                 for b in ["all_anchors_pooled_median(C5)", "c5_hand_exclusion"]}
SD["bootstrap_95ci_mae_diff"]["eligibility_aware - reference_only_idw"] = boot_diff(F1[comD], "eligibility_aware(gain+spatial)|regional_plus_residual", "reference_only_idw|ref")
F0 = RES[0]; d0 = [f"{a}|regional_plus_residual" for a in armsD] + [f"{a}|regional_lc_cal" for a in armsD] + ["reference_only_idw|ref"]
SD0, _ = summarise(F0, d0)
# tuning-period (Oct 14-31) in-sample view, for reference only
FO = run_arms(armsD, lag=1, period=OCT); SDO, _ = summarise(FO, dcols)
R["d_spatial"] = {"question": "Does eligibility-aware calibration (rules frozen before Nov) improve leave-station-out CPCB estimation vs all anchors and vs the C5 hand exclusion?",
                  "truth": "A: CPCB leave-station-out, Nov 2026", "primary_lag1": SD, "sensitivity_lag0": SD0,
                  "tuning_period_oct14_31_in_sample_lag1": SDO}
write_modellab("eligibility_spatial", F1, dcols, comD, "spatial_pollution", {"ablation_baseline": "all_anchors_pooled_median(C5)|regional_plus_residual"})
ccols = [f"{a}|regional_plus_residual" for a in (["all_anchors_pooled_median(C5)"] + list(armsC) + ["eligibility_gain_only"])]
SC, comC = summarise(F1, ccols)
SC["bootstrap_95ci_mae_diff_vs_all_anchors_pooled_median"] = {c: boot_diff(F1[comC], c, "all_anchors_pooled_median(C5)|regional_plus_residual") for c in ccols[1:]}
R["c_robust_aggregation_real"] = {"question": "Which network-gain aggregation is most robust on the real network (incl. the natural outlier anchor)?",
                                  "note": "eligibility_gain_only = eligibility-gated pooled median; gated_median_of_anchors = gated median of per-anchor medians",
                                  "lag1": SC}
write_modellab("eligibility_robust", F1, ccols, comC, "spatial_pollution", {"ablation_baseline": "all_anchors_pooled_median(C5)|regional_plus_residual"})
log("d/c done")

# ------------------------------------------------------------------ (a) leave-one-anchor-out (Nov, lag 1)
nov_active = [a for a in CAND if LRH[1].loc["2026-10-25":, a].notna().sum() > 48]
armsA = {"all": arm("all", "pooled_median"), "gated": arm("gated", "pooled_median")}
for a in nov_active:
    armsA[f"all_minus_{a}"] = (lambda a: (lambda held: (gains_for(held, 1, ("minus", a), "pooled_median"), None, None)))(a)
    armsA[f"gated_minus_{a}"] = (lambda a: (lambda held: (gains_for(held, 1, ("gated_minus", a), "pooled_median"), None, None)))(a)
FA = run_arms(armsA, models=("regional_plus_residual",))
acols = [c for c in FA.columns if c.endswith("|regional_plus_residual")]
SA, comA = summarise(FA, acols)
ov = SA["overall"]; base_all = ov["all|regional_plus_residual"]["mae"]; base_g = ov["gated|regional_plus_residual"]["mae"]
R["a_leave_one_anchor_out"] = {"question": "How much does each anchor move held-out CPCB MAE (regional + residual), with and without gating?",
                               "nov_active_anchors": nov_active, "summary": SA,
                               "delta_mae_when_removed": {a: {"ungated": round(ov.get(f"all_minus_{a}|regional_plus_residual", {}).get("mae", np.nan) - base_all, 2),
                                                              "gated": round(ov.get(f"gated_minus_{a}|regional_plus_residual", {}).get("mae", np.nan) - base_g, 2),
                                                              "affects_held_stations": [short(r) for r in REFS if r != meta.at[a, "ref"]]} for a in nov_active}}
write_modellab("eligibility_loao", FA, acols, comA, "spatial_pollution", {"ablation_baseline": "all|regional_plus_residual"})
log("a done")

# ------------------------------------------------------------------ (b) contaminated anchors (synthetic faults)
ON = pd.Timestamp("2026-11-05", tz="UTC"); BASE = [a for a in nov_active if a != "idss-ehaej1m3"]
FAULTS = ["gain_x0.4", "gain_x2", "drift_to_x0.5_14d", "shift_+1h", "shift_-1h", "frozen"]
AUR = list(NET[NET == "aurassure"].index)


def inject(x, kind):
    x = x.copy(); m = x.index >= ON
    if kind == "gain_x0.4": x[m] *= 0.4
    elif kind == "gain_x2": x[m] *= 2.0
    elif kind.startswith("drift"):
        f = np.clip((x.index[m] - ON) / pd.Timedelta(days=14), 0, 1); x[m] = x[m] * np.exp(np.log(0.5) * f)
    elif kind == "shift_+1h": x[m] = x.shift(1)[m]          # reports 1 h late
    elif kind == "shift_-1h": x[m] = x.shift(-1)[m]
    elif kind == "frozen": v = x[x.index < ON].dropna().iloc[-1]; x[m] = np.where(x[m].notna(), v, np.nan)
    return x


Xa = X[AUR]; OKa = OK[AUR]; NETa = NET[AUR]
scen = [(k, (a,)) for k in FAULTS for a in BASE] + [(k, p) for k in FAULTS for p in itertools.combinations(BASE, 2)]
if QUICK: scen = scen[:3]
rowsB = []; detect = []; framesB = []
ARMS_B = ["ungated_pooled_median", "ungated_median_of_anchors", "ungated_huber", "ungated_trimmed_mean", "reliability_weighted", "gated_pooled_median", "gated_median_of_anchors"]
for si, (kind, targets) in enumerate(scen):
    Xc = Xa.copy()
    for a in targets: Xc[a] = inject(Xa[a], kind)
    Cc = Dt.consensus_leave_out(Xc, OKa, NETa)
    Hc = dict(H); cols = BASE
    Hsub, _ = E.health_evidence_cols(Xc, OKa, Cc, DAYS, cols)
    for k in Hsub: Hc[k] = H[k].copy(); Hc[k][cols] = Hsub[k][cols]
    Rc, LRc, _ = E.reference_evidence(Xc[cols], OKa[cols], CP, meta.loc[cols], DAYS, lag=1)
    RFc = {k: RF[1][k].copy() for k in RF[1]}; LRHc = LRH[1].copy()
    for k in Rc: RFc[k][cols] = Rc[k][cols]
    LRHc[cols] = LRc[cols]
    Xl = lc_long.copy()
    for a in targets:
        mm = Xl.sensor_id == a; Xl.loc[mm, "y"] = Xc[a].reindex(Xl.loc[mm, "hour_utc"]).to_numpy()
    Xl = Xl[np.isfinite(Xl.y)]
    for held in REFS:
        clsc = E.classify(Hc, RFc, meta, DAYS[DAYS >= "2026-10-20"], cols, cols, exclude_ref=held)
        clsfull = pd.concat([CLS[(1, held)][~CLS[(1, held)].sensor_id.isin(cols) | (CLS[(1, held)].day < "2026-10-20")], clsc])
        clsfull = clsfull[clsfull.sensor_id.isin(CAND)]
        kw = dict(LRHx=LRHc, Hx=Hc, RFx=RFc, base=BASE)
        G = {"ungated_pooled_median": gains_for(held, 1, "all", "pooled_median", clsfull, **kw),
             "ungated_median_of_anchors": gains_for(held, 1, "all", "median_of_anchors", clsfull, **kw),
             "ungated_huber": gains_for(held, 1, "all", "huber", clsfull, **kw),
             "ungated_trimmed_mean": gains_for(held, 1, "all", "trimmed_mean", clsfull, **kw),
             "reliability_weighted": gains_for(held, 1, "all", "reliability_weighted", clsfull, **kw),
             "gated_pooled_median": gains_for(held, 1, "gated", "pooled_median", clsfull, **kw),
             "gated_median_of_anchors": gains_for(held, 1, "gated", "median_of_anchors", clsfull, **kw)}
        per = (ON, NOV[1])
        base = None
        for nm, g in G.items():
            o = evaluate(held, g, per, 1, None, Xl)
            if base is None: base = o[["y", "station"]].copy()
            base[nm] = o["regional_plus_residual"]
        base["reference_only_idw"] = ref_idw(held, base.index)
        base["scenario"] = f"{kind}|{'+'.join(t[-8:] for t in targets)}"; base["fault"] = kind; base["n_contaminated"] = len(targets)
        base["row_id"] = base.scenario + "/" + base.station + "@" + base.index.strftime("%Y-%m-%dT%H")
        framesB.append(base)
        cw2 = classes_wide(clsc)
        for a in targets:
            if meta.at[a, "ref"] == held: continue
            post = cw2.loc[cw2.index >= ON, a]; pre = cw2.loc[(cw2.index < ON) & (cw2.index >= ON - pd.Timedelta(days=5)), a]
            cl0 = classes_wide(CLS[(1, held)]).reindex(post.index)[a]          # same anchor, same days, no injection
            div = post.index[(post != "anchor_eligible") & (cl0 == "anchor_eligible")]
            detect.append({"fault": kind, "anchor": a, "held": short(held), "pre_onset_classes": pre.value_counts().to_dict(),
                           "post_onset_classes": post.value_counts().to_dict(), "post_onset_classes_without_injection": cl0.value_counts().to_dict(),
                           "anchor_days_without_injection": int((cl0 == "anchor_eligible").sum()),
                           "anchor_days_with_injection": int((post == "anchor_eligible").sum()),
                           "days_to_first_rejection_attributable_to_fault": (div.min() - ON).days if len(div) else None})
    log(f"scenario {si + 1}/{len(scen)} {kind} {targets}")
FB = pd.concat(framesB)
bcols = ARMS_B + ["reference_only_idw"]
common_b = FB[bcols + ["y"]].notna().all(axis=1)
SB = {"common_rows": int(common_b.sum()), "population_hash": pop_hash(FB.row_id[common_b]), "onset": str(ON),
      "base_anchors": BASE, "design": "clean-start network: synthetic faults injected into 1 or 2 of the November-active anchors other than ehaej1m3 "
      "(ehaej1m3 removed from the anchor pool of THIS experiment only, so the injected effect is not confounded by the natural outlier); "
      "injected values keep their original QA label (worst case: QA does not catch the fault); spatial inputs = all QA-ok sensors incl. the contaminated ones, identical across arms",
      "coverage": {c: round(float(FB[c].notna().mean()), 3) for c in bcols}, "by_fault_and_n": {}}
for (k, n), g in FB[common_b].groupby(["fault", "n_contaminated"]):
    SB["by_fault_and_n"][f"{k}|{n}"] = {c: round(float((g[c] - g.y).abs().mean()), 2) for c in bcols} | {"rows": int(len(g))}
SB["overall_by_n"] = {str(n): {c: round(float((g[c] - g.y).abs().mean()), 2) for c in bcols} for n, g in FB[common_b].groupby("n_contaminated")}
# clean (no injection) reference for the same base set & period
clean = []
for held in REFS:
    o = evaluate(held, gains_for(held, 1, "all", "pooled_median", base=BASE), (ON, NOV[1]), 1)
    og = evaluate(held, gains_for(held, 1, "gated", "pooled_median", base=BASE), (ON, NOV[1]), 1)
    clean.append(pd.DataFrame({"y": o.y, "ungated": o.regional_plus_residual, "gated": og.regional_plus_residual}))
CL = pd.concat(clean).dropna(); SB["no_injection_same_base"] = {"rows": int(len(CL)), "ungated_mae": round(float((CL.ungated - CL.y).abs().mean()), 2), "gated_mae": round(float((CL.gated - CL.y).abs().mean()), 2)}
dd = pd.DataFrame(detect)
SB["detection"] = {"note": "a rejection is attributable to the fault when the injected anchor is not anchor_eligible on a day the same anchor IS anchor_eligible without injection",
                   "per_fault": {k: {"median_days_to_first_attributable_rejection": (float(g.days_to_first_rejection_attributable_to_fault.median()) if g.days_to_first_rejection_attributable_to_fault.notna().any() else None),
                                     "share_never_rejected": round(float(g.days_to_first_rejection_attributable_to_fault.isna().mean()), 3),
                                     "anchor_days_kept_share": round(float(g.anchor_days_with_injection.sum() / max(1, g.anchor_days_without_injection.sum())), 3),
                                     "cases": int(len(g))} for k, g in dd.groupby("fault")},
                   "cases": detect}
R["b_contaminated_anchors"] = SB
FB["station"] = FB.station
write_modellab("eligibility_contam", FB, bcols, common_b, "spatial_pollution", {"ablation_baseline": "ungated_pooled_median"},
               group_by=("fault", "n_contaminated", "station"), extra_groups=("fault", "n_contaminated"))
log("b done")
json.dump(R, open(f"{HERE}/eligibility_results.json", "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
log("written")
