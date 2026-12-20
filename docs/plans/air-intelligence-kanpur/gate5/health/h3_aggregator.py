"""Gate 5 / Task 3 -- aggregator-wide vs vendor-wide vs physical changes; timing; real events; injections.

    aq-venv/bin/python -W ignore h3_aggregator.py

Streams (registry G2): airveda / aurassure network medians (QA-ok, >=5 sensors), atmos (1 device), CPCB mean
(3 CAAQMS, via iDSS too), CAMS (independent of iDSS). Separate source: iDSS research workbook (never pooled; used
only as a second delivery path for the same sensors).
"""
import json, os, time
import numpy as np
import pandas as pd
import h_common as H
from h_common import D
import h_detectors as HD

T0 = time.time()
def log(*a): print(f"[{time.time()-T0:6.0f}s]", *a, flush=True)

W = H.load_all()
X0, OK, NET, P, meta = W["X"], W["ok"], W["net"], W["CPCB"], W["meta"]
IDX = X0.index
AUR, AV = W["AUR"], W["AV"]
Wb, netb = H.load_workbook(IDX)
OUT = {}
Z_THR, EFF = 3.0, 0.15          # fixed a priori (not tuned): robust z > 3 and |3-day step| > 0.15 log (~16 %)


def net_median(X, cols, min_n=5):
    Xs = X[cols]
    return Xs.median(axis=1).where(Xs.notna().sum(axis=1) >= min_n)


def build_streams(X, cpcb_mean, cams, atmos, atmos_shift_fix=True):
    """Hourly streams. Atmos registry timestamps are ~6 h late (finding below) -> corrected by -6 h for the
    cross-stream classifier when atmos_shift_fix (documented; the timing finding itself uses the raw labels)."""
    s = {"airveda": net_median(X.where(OK), AV), "aurassure": net_median(X.where(OK), AUR),
         "atmos": atmos.shift(-6) if atmos_shift_fix else atmos,
         "cpcb": HD.ref_aligned(cpcb_mean, H.REF_LAG), "cams": cams}
    return s


def daily_streams(s):
    return {k: HD.daily_log(v) for k, v in s.items()}


PAIRS = [(v, "cams") for v in ("airveda", "aurassure", "atmos")] + [(v, "cpcb") for v in ("airveda", "aurassure", "atmos")] + \
        [("cpcb", "cams"), ("airveda", "aurassure"), ("airveda", "atmos"), ("aurassure", "atmos")]


def pair_scores(s, lo=None, hi=None):
    """k-day pair-step statistic (h_detectors.pair_step, k=3, frozen 14-day fit) + causal robust z."""
    dev, z = {}, {}
    for a, b in PAIRS:
        A_, B_ = s[a], s[b]
        if lo is not None:
            A_, B_ = A_.loc[lo:hi], B_.loc[lo:hi]
        e = HD.pair_step(A_, B_)
        dev[(a, b)] = e; z[(a, b)] = HD.step_z(e)
    return dev, z


def classify_all(dev, z, days):
    out = {}
    for d in days:
        lab, ev = HD.attribute_day(dev, z, d, z_thr=Z_THR, eff=EFF)
        out[d] = (lab, ev)
    return out


def events_from_labels(lab):
    ev = []; cur = None
    for d in sorted(lab):
        l = lab[d][0]
        if l in ("none", "not_assessable"):
            cur = None; continue
        if cur and (d - cur["end"]).days == 1:
            cur["end"] = d; cur["labels"].append(l); cur["days"].append(d)
        else:
            cur = {"start": d, "end": d, "labels": [l], "days": [d]}; ev.append(cur)
    return ev


# ------------------------------------------------------------------ 1. timing (lag profiles; Atmos; ehaej1m3)
A_med = net_median(X0.where(OK), AUR); V_med = net_median(X0.where(OK), AV)
Ab = net_median(Wb, [c for c in Wb if netb.get(c) == "aurassure"]); Vb = net_median(Wb, [c for c in Wb if netb.get(c) == "airveda"])
Pb = Wb[[c for c in Wb if "caaqms" in c]].mean(axis=1)
Tb = Wb[[c for c in Wb if netb.get(c) == "atmos"][0]]
rnd = lambda dct: {int(k): (round(float(v), 3) if np.isfinite(v) else None) for k, v in dct.items()}
timing = {"convention": "corr of hourly log-differences, a(t) vs b(t+L); L>0 means a's label is earlier than b's for the same air",
          "registry": {"aurassure_vs_cpcb": rnd(HD.lag_profile(A_med, W["CPCB_MEAN"])),
                       "airveda_vs_cpcb": rnd(HD.lag_profile(V_med, W["CPCB_MEAN"])),
                       "airveda_vs_aurassure": rnd(HD.lag_profile(V_med, A_med)),
                       "atmos_vs_aurassure_wide": rnd(HD.lag_profile(W["ATMOS"], A_med, range(-8, 4))),
                       "atmos_vs_cpcb_wide": rnd(HD.lag_profile(W["ATMOS"], W["CPCB_MEAN"], range(-8, 4))),
                       "cpcb_vs_cams": rnd(HD.lag_profile(W["CPCB_MEAN"], W["CAMS"])),
                       "aurassure_vs_cams": rnd(HD.lag_profile(A_med, W["CAMS"]))},
          "workbook": {"aurassure_vs_cpcb": rnd(HD.lag_profile(Ab, Pb)), "airveda_vs_cpcb_from_27oct": rnd(HD.lag_profile(Vb.loc["2026-10-27":], Pb.loc["2026-10-27":])),
                       "atmos_vs_aurassure_wide": rnd(HD.lag_profile(Tb, Ab, range(-8, 4)))},
          "atmos_registry_vs_workbook_same_device": rnd(HD.lag_profile(Tb, W["ATMOS"], range(-8, 9)))}
ex = {}
for off in range(-7, 8):
    m = Tb.notna() & W["ATMOS"].shift(off).notna()
    ex[off] = round(float(((Tb - W["ATMOS"].shift(off)).abs()[m] < 1).mean()), 3)
timing["atmos_exact_match_fraction_wb_t_vs_registry_t_minus_off"] = ex
timing["atmos_monthly_best_lag_vs_aurassure_registry"] = {}
for mth in ("2026-08", "2026-09", "2026-10", "2026-11"):
    pr = HD.lag_profile(W["ATMOS"].loc[mth], A_med.loc[mth], range(-8, 4)); b = max(pr, key=pr.get)
    timing["atmos_monthly_best_lag_vs_aurassure_registry"][mth] = {"best_lag_h": int(b), "corr": round(float(pr[b]), 3)}
# registry vs workbook equality (same sensors) -> ingestion consistency
eq = {}
for netname in ("airveda", "aurassure"):
    fr = []
    for s in [c for c in X0.columns if NET[c] == netname and c in Wb]:
        a, b = X0[s], Wb[s]; m = a.notna() & b.notna()
        if m.sum() >= 100:
            fr.append(float(((a[m] - b[m]).abs() < 0.5).mean()))
    eq[netname] = {"sensors": len(fr), "median_fraction_hours_equal_within_0.5": round(float(np.median(fr)), 3),
                   "p10": round(float(np.percentile(fr, 10)), 3)}
cp = {}
for st in P.columns:
    if st in Wb:
        out = {}
        for off in (0, 1):
            a, b = P[st], Wb[st].shift(off); m = a.notna() & b.notna()
            out[off] = {"equal_frac": round(float(((a[m] - b[m]).abs() < 0.5).mean()), 3), "corr_diff": round(float(D.log1(a[m]).diff().corr(D.log1(b[m]).diff())), 3)}
        cp[st] = out
eq["cpcb_by_station_offset"] = cp
timing["registry_vs_workbook_equality"] = eq
# per-sensor lag vs nearest CPCB for near sensors (<=3 km) + ehaej1m3 verification case
near = meta[(meta.ref_km <= 3) & meta.net.isin(["airveda", "aurassure"])].index
C0 = D.consensus_leave_out(X0, OK, NET)
per = {}
for s in near:
    a = X0[s].where(OK[s]); pr = HD.lag_profile(a, P[meta.loc[s, "ref"]])
    fin = {k: v for k, v in pr.items() if np.isfinite(v)}
    if not fin:
        continue
    pc = HD.lag_profile(a, C0[s])
    per[s] = {"network": meta.loc[s, "net"], "km": round(float(meta.loc[s, "ref_km"]), 2), "best_lag_vs_cpcb": int(max(fin, key=fin.get)),
              "vs_cpcb": rnd(pr), "vs_own_consensus": rnd(pc)}
timing["near_cpcb_sensors"] = per
s = "idss-ehaej1m3"
eh = {"monthly": {}}
for mth in ("2026-10", "2026-11"):
    a = X0[s].where(OK[s]).loc[mth]
    eh["monthly"][mth] = {"vs_cpcb": rnd(HD.lag_profile(a, P[meta.loc[s, "ref"]].loc[mth])), "vs_consensus": rnd(HD.lag_profile(a, C0[s].loc[mth])),
                          "level_corr_log_vs_cpcb_t+1": round(float(D.log1(a).corr(D.log1(P[meta.loc[s, "ref"]].shift(-1).loc[mth]))), 3),
                          "hours": int(a.notna().sum())}
eh["workbook_vs_cpcb_wb"] = rnd(HD.lag_profile(Wb[s], Pb)) if s in Wb else None
eh["qa"] = {k: (float(v) if isinstance(v, (int, float, np.integer, np.floating)) else v) for k, v in W["flags"].loc[s].to_dict().items()}
# neighbours: other aurassure sensors at the same reference within 2 km: their lag-0 corr with ehaej1m3
nb = [c for c in AUR if c != s and meta.loc[c, "ref"] == meta.loc[s, "ref"] and meta.loc[c, "ref_km"] <= 2.5]
eh["corr_diff_with_nearby_aurassure_lag0"] = {c: round(float(D.log1(X0[s].where(OK[s])).diff().corr(D.log1(X0[c].where(OK[c])).diff())), 3) for c in nb}
eh["daily_lag_profile_vs_cpcb"] = HD.rolling_best_lag(X0[s].where(OK[s]), P[meta.loc[s, "ref"]]).loc["2026-10-14":, ["best", "cbest"]].dropna().assign(
    best=lambda d: d.best.astype(int), cbest=lambda d: d.cbest.round(3)).reset_index().astype({"day": str}).to_dict("records")
timing["verification_case_ehaej1m3"] = eh
OUT["timing"] = timing
log("timing done")

# ------------------------------------------------------------------ 2. real-data cross-stream classification
S_reg = build_streams(X0, W["CPCB_MEAN"], W["CAMS"], W["ATMOS"])
DS = daily_streams(S_reg)
DEV, Z = pair_scores(S_reg)
days = DS["aurassure"].index
LAB = classify_all(DEV, Z, days)
# workbook version (adds Airveda in November; CPCB from the workbook path)
S_wb = {"airveda": Vb, "aurassure": Ab, "atmos": Tb, "cpcb": HD.ref_aligned(Pb, H.REF_LAG), "cams": W["CAMS"]}
DSb = daily_streams(S_wb); DEVb, Zb = pair_scores(S_wb); LABb = classify_all(DEVb, Zb, days)
log("classification done")


def level_evidence(d, lab, ev, dev, ds):
    """Evidence table per level for a candidate day."""
    pre = lambda k: ds[k].loc[d - pd.Timedelta(days=7):d - pd.Timedelta(days=1)].median()
    lvl = lambda k: round(float(ds[k].get(d, np.nan) - pre(k)), 3) if np.isfinite(ds[k].get(d, np.nan)) else None
    # breadth: per-sensor conc-adjusted deviation vs CAMS, fraction moving in the event direction
    br = {}
    for netname, cols in (("aurassure", AUR), ("airveda", AV)):
        if not np.isfinite(ds[netname].get(d, np.nan)):
            continue
        sd = HD.daily_log(X0[cols].where(OK[cols])) if False else None
    rh = W["RH"][AUR].median(axis=1); rhd = rh.groupby(rh.index.floor("D")).median()
    e5 = W["ERA5_RH"].groupby(IDX.floor("D")).median()
    sp = P.groupby(IDX.floor("D")).median()
    spread = (np.log(sp.max(axis=1)) - np.log(sp.min(axis=1))).get(d, np.nan)
    return {
        "L1_physical": {"cams_level_change_log": lvl("cams"), "cpcb_level_change_log": lvl("cpcb")},
        "L2_environment": {"sensor_rh_pct": round(float(rhd.get(d, np.nan)), 1), "sensor_rh_prev7_pct": round(float(rhd.loc[d - pd.Timedelta(days=7):d - pd.Timedelta(days=1)].median()), 1),
                           "era5_rh_pct": round(float(e5.get(d, np.nan)), 1) if np.isfinite(e5.get(d, np.nan)) else None},
        "L3_L8_attribution": ev,
        "L8_reference": {"cpcb_station_spread_log": round(float(spread), 3) if np.isfinite(spread) else None},
        "label": lab,
    }


def breadth(d, sign, ref="cams"):
    """L3 vs L4: fraction of a vendor's sensors individually moving in the same direction vs CAMS on day d."""
    out = {}
    lref = DS[ref]
    for netname, cols in (("aurassure", AUR), ("airveda", AV)):
        Ld = HD.daily_log(X0[cols].where(OK[cols]).stack().groupby(level=[0, 1]).first().unstack()) if False else None
        Xd = D.log1(X0[cols].where(OK[cols])); g = Xd.groupby(Xd.index.floor("D")); Xd = g.median().where(g.count() >= 12)
        Xd = Xd.loc[d - pd.Timedelta(days=30):d]
        if Xd.loc[d].notna().sum() < 3 if d in Xd.index else True:
            continue
        mv = []
        for c in cols:
            e = HD.conc_adjusted(Xd[c], lref.reindex(Xd.index))
            v = e.get(d, np.nan)
            if np.isfinite(v):
                mv.append(np.sign(v) == sign and abs(v) > EFF)
        out[netname] = {"sensors": len(mv), "fraction_moving_same_direction": round(float(np.mean(mv)), 2) if mv else None}
    return out


events = events_from_labels(LAB)
ev_list = []
for e in events:
    d = e["start"]; lab, ev = LAB[d]
    sgn = np.sign(ev.get("delta_log", 0.0)) if ev else 0
    item = {"start": str(d.date()), "end": str(e["end"].date()), "n_days": len(e["days"]), "labels": e["labels"],
            "evidence_first_day": level_evidence(d, lab, ev, DEV, DS), "L3_breadth_vs_cams": breadth(d, sgn),
            "workbook_label_same_day": LABb[d][0] if d in LABb else None}
    ev_list.append(item)
lab_counts = pd.Series([v[0] for v in LAB.values()]).value_counts().to_dict()
lab_counts_b = pd.Series([v[0] for v in LABb.values()]).value_counts().to_dict()
OUT["real_events_registry"] = {"thresholds": {"z": Z_THR, "min_change_log": EFF, "rule": "fixed a priori, not tuned"},
                               "day_label_counts": lab_counts, "events": ev_list}
OUT["real_events_workbook_labels"] = {"day_label_counts": lab_counts_b,
                                      "events": [{"start": str(e["start"].date()), "end": str(e["end"].date()), "labels": e["labels"],
                                                  "pairs_first_day": LABb[e["start"]][1]} for e in events_from_labels(LABb)]}
log("events", len(ev_list), lab_counts)

# ------------------------------------------------------------------ 3. focus: 26 Oct and 3 Nov
q = pd.read_parquet(f"{H.SNAP}/qa_readings.parquet", columns=["sensor_id", "network", "hour_utc", "pm25", "pm10", "temperature", "humidity", "obs_window_stated"])
av_q = q[q.network == "airveda"]
last = av_q.groupby("sensor_id").hour_utc.max()
wb_av = Wb[[c for c in Wb if netb.get(c) == "airveda"]]
wb_av_daily = wb_av.notna().groupby(IDX.floor("D")).any().sum(axis=1)
oct26 = {"registry_last_airveda_hour_utc": str(av_q.hour_utc.max()),
         "sensors_whose_last_hour_is_that_hour": int((last == av_q.hour_utc.max()).sum()), "airveda_sensors_in_registry": int(last.size),
         "sensors_reporting_in_final_hour": int((av_q.hour_utc == av_q.hour_utc.max()).sum()),
         "median_sensors_per_hour_25oct": float(av_q[av_q.hour_utc.dt.floor("D") == pd.Timestamp("2026-10-25", tz="UTC")].groupby("hour_utc").size().median()),
         "channels_after_cut_in_registry": {c: int(av_q[av_q.hour_utc > av_q.hour_utc.max() - pd.Timedelta(hours=1)][c].notna().sum()) for c in ("pm25", "pm10", "temperature", "humidity")},
         "note_channels": "all Airveda channels (PM2.5, PM10, T, RH) end in the same hour in the registry",
         "workbook_airveda_sensors_per_day": {str(k.date()): int(v) for k, v in wb_av_daily.loc["2026-10-22":"2026-11-05"].items()},
         "workbook_vs_registry_equal_before_cut": eq["airveda"],
         "other_streams_hours_26oct": {n: int(q[(q.network == n) & (q.hour_utc.dt.floor("D") == pd.Timestamp("2026-10-26", tz="UTC"))].shape[0]) for n in ("aurassure", "atmos", "caaqms")},
         "other_streams_hours_25oct": {n: int(q[(q.network == n) & (q.hour_utc.dt.floor("D") == pd.Timestamp("2026-10-25", tz="UTC"))].shape[0]) for n in ("aurassure", "atmos", "caaqms")}}
# Airveda level in the workbook around 26 Oct (did anything change in the instruments when the live feed stopped?)
r = (D.log1(Vb) - D.log1(Ab)); rd = r.groupby(IDX.floor("D")).median()
oct26["workbook_airveda_minus_aurassure_daily_log"] = {str(k.date()): round(float(v), 3) for k, v in rd.loc["2026-10-19":"2026-11-02"].items()}
OUT["event_2026_10_26"] = oct26

# 3 Nov: hourly step location per stream and per sensor (ratio to aligned CPCB mean, and CPCB/CAMS)
def step_fit(y, lo, hi, guard_h=24):
    y = y.loc[lo:hi].dropna()
    if len(y) < 2 * guard_h:
        return None
    best = None; v = y.to_numpy(); tt = y.index
    for k in range(guard_h, len(v) - guard_h):
        a, b = v[:k], v[k:]
        sse = ((a - a.mean()) ** 2).sum() + ((b - b.mean()) ** 2).sum()
        if best is None or sse < best[0]:
            best = (sse, tt[k], b.mean() - a.mean())
    tot = ((v - v.mean()) ** 2).sum()
    return {"step_hour_utc": str(best[1]), "step_log": round(float(best[2]), 3), "var_explained": round(float(1 - best[0] / tot), 3)}


LO, HI = "2026-10-27", "2026-11-10 23:00"
cpal = HD.ref_aligned(W["CPCB_MEAN"], 1)
ratio = lambda a, b: D.log1(a) - D.log1(b)
nov = {"streams_vs_cpcb_t+1": {"aurassure_registry": step_fit(ratio(A_med, cpal), LO, HI),
                               "aurassure_workbook": step_fit(ratio(Ab, HD.ref_aligned(Pb, 1)), LO, HI),
                               "airveda_workbook": step_fit(ratio(Vb, HD.ref_aligned(Pb, 1)), LO, HI),
                               "atmos_registry_time_corrected": step_fit(ratio(W["ATMOS"].shift(-6), cpal), LO, HI),
                               "atmos_workbook": step_fit(ratio(Tb, HD.ref_aligned(Pb, 1)), LO, HI)},
       "streams_vs_cams": {"aurassure_registry": step_fit(ratio(A_med, W["CAMS"]), LO, HI), "airveda_workbook": step_fit(ratio(Vb, W["CAMS"]), LO, HI),
                           "cpcb_registry": step_fit(ratio(W["CPCB_MEAN"], W["CAMS"]), LO, HI), "cpcb_workbook": step_fit(ratio(Pb, W["CAMS"]), LO, HI),
                           "airveda_over_aurassure_workbook": step_fit(ratio(Vb, Ab), LO, HI)}}
per_s = []
for c in AUR:
    f = step_fit(ratio(X0[c].where(OK[c]), cpal), LO, HI)
    if f and f["var_explained"] >= 0.15:
        per_s.append({"sensor": c, "vendor": "aurassure", "path": "registry", **f})
for c in [c for c in Wb if netb.get(c) == "airveda"]:
    f = step_fit(ratio(Wb[c], HD.ref_aligned(Pb, 1)), LO, HI)
    if f and f["var_explained"] >= 0.15:
        per_s.append({"sensor": c, "vendor": "airveda", "path": "workbook", **f})
ps = pd.DataFrame(per_s)
if len(ps):
    ps["t"] = pd.to_datetime(ps.step_hour_utc)
    nov["per_sensor_step_timing"] = {v: {"sensors_with_clear_step": int(len(g)), "median_step_hour": str(g.t.median()),
                                         "iqr_hours": round(float((g.t.quantile(0.75) - g.t.quantile(0.25)) / pd.Timedelta(hours=1)), 1),
                                         "fraction_within_6h_of_median": round(float(((g.t - g.t.median()).abs() <= pd.Timedelta(hours=6)).mean()), 2),
                                         "median_step_log": round(float(g.step_log.median()), 3)} for v, g in ps.groupby("vendor")}
# concentration, hour-of-day, PM2.5/PM10, RH dependence of the step (Aurassure registry vs CPCB t+1)
dfh = pd.DataFrame({"aur": A_med, "cp": cpal, "aur10": net_median(W["PM10"].where(OK), AUR), "cp10": HD.ref_aligned(W["CPCB_PM10"], 1),
                    "rh": W["RH"][AUR].median(axis=1), "av_wb": Vb, "cp_wb": HD.ref_aligned(Pb, 1)})
pre, post = dfh.loc["2026-10-20":"2026-11-02 12:00"], dfh.loc["2026-11-03 12:00":"2026-11-16"]
bands = [(20, 60), (60, 110), (110, 200), (200, 400)]
nov["ratio_aur_over_cpcb_by_cpcb_band"] = {f"{a}-{b}": {"pre": round(float((pre.aur / pre.cp)[(pre.cp >= a) & (pre.cp < b)].median()), 2),
                                                        "post": round(float((post.aur / post.cp)[(post.cp >= a) & (post.cp < b)].median()), 2),
                                                        "hours_pre": int(((pre.cp >= a) & (pre.cp < b) & pre.aur.notna()).sum()), "hours_post": int(((post.cp >= a) & (post.cp < b) & post.aur.notna()).sum())} for a, b in bands}
nov["ratio_airveda_wb_over_cpcb_wb_by_band"] = {f"{a}-{b}": {"pre": round(float((pre.av_wb / pre.cp_wb)[(pre.cp_wb >= a) & (pre.cp_wb < b)].median()), 2),
                                                             "post": round(float((post.av_wb / post.cp_wb)[(post.cp_wb >= a) & (post.cp_wb < b)].median()), 2)} for a, b in bands}
hod = {}
for h in range(0, 24, 3):
    a_ = pre[pre.index.hour.isin([h, h + 1, h + 2])]; b_ = post[post.index.hour.isin([h, h + 1, h + 2])]
    hod[f"{h:02d}-{h+2:02d}"] = round(float(np.log((b_.aur / b_.cp).median() / (a_.aur / a_.cp).median())), 3)
nov["step_log_by_utc_hour_block"] = hod
nov["pm25_over_pm10"] = {"aurassure_pre": round(float((pre.aur / pre.aur10).median()), 3), "aurassure_post": round(float((post.aur / post.aur10).median()), 3),
                         "cpcb_pre": round(float((pre.cp / pre.cp10).median()), 3), "cpcb_post": round(float((post.cp / post.cp10).median()), 3)}
nov["sensor_rh_pct"] = {"pre": round(float(pre.rh.median()), 1), "post": round(float(post.rh.median()), 1)}
nov["registry_label_by_day"] = {str(d.date()): LAB[d][0] for d in days if pd.Timestamp("2026-10-31", tz="UTC") <= d <= pd.Timestamp("2026-11-08", tz="UTC")}
nov["workbook_label_by_day"] = {str(d.date()): LABb[d][0] for d in days if pd.Timestamp("2026-10-31", tz="UTC") <= d <= pd.Timestamp("2026-11-08", tz="UTC")}
nov["pairs_2026_11_03_workbook"] = LABb[pd.Timestamp("2026-11-03", tz="UTC")][1]
nov["pairs_2026_11_03_registry"] = LAB[pd.Timestamp("2026-11-03", tz="UTC")][1]
nov["pairs_2026_11_04_workbook"] = LABb[pd.Timestamp("2026-11-04", tz="UTC")][1]
OUT["event_2026_11_03"] = nov
log("focus events done")

# ------------------------------------------------------------------ 4. injections (aggregator / vendor / physical)
ONS = [str(d.date()) for d in pd.date_range("2026-09-01", "2026-11-23", freq="7D", tz="UTC")]
SCEN = [("aggregator_lowcost_x1.3", "aggregator_wide_lowcost"), ("aggregator_lowcost_x1.6", "aggregator_wide_lowcost"),
        ("aggregator_incl_cpcb_x1.3", "aggregator_wide_incl_ref"), ("aggregator_incl_cpcb_x1.6", "aggregator_wide_incl_ref"),
        ("vendor_aurassure_x1.3", "vendor_wide:aurassure"), ("vendor_aurassure_x1.6", "vendor_wide:aurassure"),
        ("physical_all_streams_x1.6", "none"), ("none", "none")]
inj = []


def scale_streams(base, kind, onset):
    s = {k: v.copy() for k, v in base.items()}
    if kind == "none":
        return s
    f = 1.6 if kind.endswith("1.6") else 1.3
    m = s["aurassure"].index >= onset
    if kind.startswith("aggregator"):
        for k in ("airveda", "aurassure", "atmos"):
            s[k][m] = s[k][m] * f
        if "incl_cpcb" in kind:
            s["cpcb"][m] = s["cpcb"][m] * f
    elif kind.startswith("vendor_aurassure"):
        s["aurassure"][m] = s["aurassure"][m] * f
    elif kind.startswith("physical"):
        for k in s:
            s[k][m] = s[k][m] * f
    return s


LOW = ["airveda", "aurassure", "atmos"]
for variant, base in (("registry", S_reg), ("workbook", S_wb)):
    for on in ONS:
        onset = pd.Timestamp(on, tz="UTC")
        if variant == "workbook" and onset < pd.Timestamp("2026-10-26", tz="UTC"):
            continue
        lo, hi = onset - pd.Timedelta(days=62), onset + pd.Timedelta(days=6, hours=23)
        win = [onset + pd.Timedelta(days=k) for k in range(0, 6)]
        for kind, expected in SCEN:
            sc = scale_streams(base, kind, onset)
            dv, zz = pair_scores(sc, lo, hi)
            labs = {d: HD.attribute_day(dv, zz, d, z_thr=Z_THR, eff=EFF)[0] for d in win}
            nonnone = [(d, l) for d, l in labs.items() if l not in ("none", "not_assessable")]
            present = [v for v in LOW + ["cpcb"] if base[v].loc[onset:onset + pd.Timedelta(days=3)].notna().sum() >= 24]
            inj.append({"variant": variant, "onset": on, "scenario": kind, "expected_label": expected, "streams_present": present,
                        "labels_days0_5": {str(d.date()): l for d, l in labs.items()},
                        "any_alarm": bool(nonnone), "first_alarm_day": (nonnone[0][0] - onset).days if nonnone else None,
                        "first_label": nonnone[0][1] if nonnone else "none",
                        "correct_label": (nonnone[0][1] == expected) if (nonnone and expected != "none") else (not nonnone if expected == "none" else False)})
        log("inject", variant, on)
# a window is 'confounded' when the unmodified streams already alarm in days 0-5
conf = {(t["variant"], t["onset"]): t["any_alarm"] for t in inj if t["scenario"] == "none"}
for t in inj:
    t["confounded_by_real_alarm"] = conf[(t["variant"], t["onset"])]


def summ(rows):
    n = len(rows)
    return {"n": n, "any_alarm": round(sum(r["any_alarm"] for r in rows) / n, 2) if n else None,
            "correct_first_label": round(sum(r["correct_label"] for r in rows) / n, 2) if n else None,
            "median_first_alarm_day": (float(np.median([r["first_alarm_day"] for r in rows if r["first_alarm_day"] is not None]))
                                       if any(r["first_alarm_day"] is not None for r in rows) else None),
            "first_labels": pd.Series([r["first_label"] for r in rows]).value_counts().to_dict()}


inj_summary = {}
for variant in ("registry", "workbook"):
    for kind, _ in SCEN:
        rows = [t for t in inj if t["variant"] == variant and t["scenario"] == kind]
        if not rows:
            continue
        inj_summary[f"{variant}|{kind}|all_onsets"] = summ(rows)
        inj_summary[f"{variant}|{kind}|unconfounded"] = summ([r for r in rows if not r["confounded_by_real_alarm"]])
        inj_summary[f"{variant}|{kind}|with_cpcb"] = summ([r for r in rows if "cpcb" in r["streams_present"] and not r["confounded_by_real_alarm"]])
        inj_summary[f"{variant}|{kind}|before_cpcb"] = summ([r for r in rows if "cpcb" not in r["streams_present"] and not r["confounded_by_real_alarm"]])
# timestamp shift +1 h: rolling 7-day best lag per pair; expected lag = mode of days d-14..d-3 (causal)
TLO, THI = 14, 3


def tmon(a, b, lo, hi):
    prof = HD.rolling_best_lag(a.loc[lo:hi], b.loc[lo:hi + pd.Timedelta(hours=3)])
    al, exp = HD.timing_monitor_auto(prof, lo_d=TLO, hi_d=THI)
    return prof, al, exp


def tstreams(variant, X, cp):
    if variant == "registry":
        return {"aurassure": net_median(X.where(OK), AUR), "airveda": net_median(X.where(OK), AV), "cpcb": cp, "cams": W["CAMS"]}
    return {"aurassure": net_median(X, [c for c in X if netb.get(c) == "aurassure"]), "airveda": net_median(X, [c for c in X if netb.get(c) == "airveda"]),
            "cpcb": cp, "cams": W["CAMS"]}


TPAIRS = [("aurassure", "cpcb"), ("airveda", "cpcb"), ("airveda", "aurassure"), ("aurassure", "cams")]
tinj = []
for variant, on in (("registry", "2026-09-10"), ("registry", "2026-10-19"), ("workbook", "2026-11-12"), ("workbook", "2026-11-19")):
    onset = pd.Timestamp(on, tz="UTC"); m = IDX >= onset
    lo, hi = onset - pd.Timedelta(days=24), onset + pd.Timedelta(days=7, hours=23)
    Xbase = X0 if variant == "registry" else Wb
    cpb = W["CPCB_MEAN"] if variant == "registry" else Pb
    for kind in ("aggregator_lowcost_shift_1h", "aggregator_incl_cpcb_shift_1h", "vendor_aurassure_shift_1h", "none"):
        X = Xbase.copy(); cp = cpb.copy()
        if kind.startswith("aggregator"):
            X = pd.concat([Xbase.loc[~m], Xbase.shift(1).loc[m]])
            if "incl_cpcb" in kind:
                cp = pd.concat([cpb.loc[~m], cpb.shift(1).loc[m]])
        elif kind.startswith("vendor"):
            au = [c for c in Xbase if (NET.get(c) if variant == "registry" else netb.get(c)) == "aurassure"]
            X.loc[m, au] = Xbase.shift(1).loc[m, au]
        st = tstreams(variant, X, cp)
        res = {"variant": variant, "onset": on, "scenario": kind, "pairs": {}}
        for a, b in TPAIRS:
            if st[a].loc[onset - pd.Timedelta(days=10):onset + pd.Timedelta(days=7)].notna().sum() < 200 or st[b].loc[onset - pd.Timedelta(days=10):onset + pd.Timedelta(days=7)].notna().sum() < 200:
                res["pairs"][f"{a}/{b}"] = "not assessable"; continue
            prof, al, exp = tmon(st[a], st[b], lo, hi)
            aft = al[(al.index >= onset.floor("D"))]; aft = aft[aft]
            res["pairs"][f"{a}/{b}"] = {"alarm_days_before_onset": int(al[al.index < onset.floor("D")].sum()),
                                        "first_alarm_day": (aft.index[0] - onset.floor("D")).days if len(aft) else None,
                                        "expected_lag_at_onset": (float(exp.get(onset.floor("D"), np.nan)) if np.isfinite(exp.get(onset.floor("D"), np.nan)) else None),
                                        "best_lag_day7": (float(prof.best.iloc[-1]) if np.isfinite(prof.best.iloc[-1]) else None)}
        P_ = res["pairs"]
        fired = lambda p: isinstance(P_.get(p), dict) and P_[p]["first_alarm_day"] is not None
        assess = lambda p: isinstance(P_.get(p), dict)
        vc = [p for p in ("aurassure/cpcb", "airveda/cpcb") if assess(p)]
        if fired("airveda/aurassure"):
            res["attribution"] = "vendor-specific timing change"
        elif vc and all(fired(p) for p in vc) and len(vc) >= 2:
            res["attribution"] = "aggregator-wide timing change (every vendor vs CPCB moved; vendors still agree)"
        elif vc and all(fired(p) for p in vc):
            res["attribution"] = "low-cost vs CPCB timing change (one vendor assessable: vendor vs aggregator not separable)"
        elif any(fired(p) for p in vc):
            res["attribution"] = "partial (some vendor/CPCB pairs moved)"
        elif fired("aurassure/cams"):
            res["attribution"] = "only the CAMS pair moved"
        else:
            res["attribution"] = "no timing alarm"
        tinj.append(res)
    log("timing inject", variant, on)
OUT["injection_aggregator"] = {"level_faults": inj, "timestamp_shift": tinj, "summary": inj_summary}
# real-data timing monitor (unmodified) -> false-alarm days and real timing events
real_t = {}
for nm, a, b in (("aurassure_vs_cpcb", A_med, W["CPCB_MEAN"]), ("airveda_vs_cpcb", V_med, W["CPCB_MEAN"]), ("airveda_vs_aurassure", V_med, A_med),
                 ("aurassure_vs_cams", A_med, W["CAMS"]), ("wb_airveda_vs_wb_aurassure", Vb, Ab), ("wb_aurassure_vs_wb_cpcb", Ab, Pb), ("wb_airveda_vs_wb_cpcb", Vb, Pb)):
    prof = HD.rolling_best_lag(a, b); al, exp = HD.timing_monitor_auto(prof, lo_d=TLO, hi_d=THI); v = prof.best.notna() & exp.notna()
    real_t[nm] = {"days_assessed": int(v.sum()), "alarm_days": int(al[v].sum()), "alarm_dates": [str(d.date()) for d in al[al & v].index],
                  "best_lag_counts": {int(k): int(c) for k, c in prof.best.dropna().value_counts().items()}}
OUT["timing_monitor_real_data"] = real_t

# ------------------------------------------------------------------ 5. further real-data candidates
# 5a. Airveda vs Aurassure relative timing change around 25 Aug: which vendor moved?
def prof_win(a, b, lo, hi, lags=range(-3, 4)):
    return rnd(HD.lag_profile(a.loc[lo:hi], b.loc[lo:hi], lags))
Tb_al = Tb   # workbook Atmos is aligned with workbook Aurassure at lag 0 (timing section)
aug = {}
for nm, (lo, hi) in {"pre_2026-08-10..08-24": ("2026-08-10", "2026-08-24 23:00"), "post_2026-08-27..09-10": ("2026-08-27", "2026-09-10 23:00")}.items():
    aug[nm] = {"reg_airveda_vs_reg_aurassure": prof_win(V_med, A_med, lo, hi), "wb_airveda_vs_wb_aurassure": prof_win(Vb, Ab, lo, hi),
               "reg_airveda_vs_wb_atmos": prof_win(V_med, Tb_al, lo, hi), "reg_aurassure_vs_wb_atmos": prof_win(A_med, Tb_al, lo, hi),
               "reg_airveda_vs_cams": prof_win(V_med, W["CAMS"], lo, hi), "reg_aurassure_vs_cams": prof_win(A_med, W["CAMS"], lo, hi)}
prof = HD.rolling_best_lag(V_med, A_med)
aug["daily_best_lag_airveda_vs_aurassure"] = {str(d.date()): (int(b) if np.isfinite(b) else None) for d, b in prof.best.loc["2026-08-15":"2026-09-05"].items()}
OUT["event_2026_08_25_timing"] = aug

# 5b. registry vs workbook value identity per vendor per day (delivery-path change)
def eq_daily(cols):
    E = []
    for c in cols:
        if c in Wb:
            a, b = X0[c], Wb[c]; mm = a.notna() & b.notna()
            E.append(((a - b).abs() < 0.5).where(mm))
    E = pd.concat(E, axis=1)
    return E.groupby(IDX.floor("D")).mean().mean(axis=1)
eqa, eqv = eq_daily(AUR), eq_daily(AV)
def first_drop(sr, thr=0.6):
    x = sr.dropna(); x = x[x.index >= pd.Timestamp("2026-09-01", tz="UTC")]
    bad = x[x < thr]
    return str(bad.index[0].date()) if len(bad) else None
def noise_ratio(cols, lo, hi):
    r = []
    for c in cols:
        if c in Wb:
            a, b = D.log1(X0[c].loc[lo:hi]).diff(), D.log1(Wb[c].loc[lo:hi]).diff()
            if a.notna().sum() > 100 and b.notna().sum() > 100:
                r.append(a.std() / b.std())
    return round(float(np.median(r)), 3) if r else None
OUT["event_2026_10_14_path_divergence"] = {
    "daily_fraction_equal_registry_vs_workbook": {"aurassure": {str(k.date()): round(float(v), 3) for k, v in eqa.loc["2026-10-06":"2026-10-24"].dropna().items()},
                                                   "airveda": {str(k.date()): round(float(v), 3) for k, v in eqv.loc["2026-10-06":"2026-10-26"].dropna().items()}},
    "first_day_below_0.6": {"aurassure": first_drop(eqa), "airveda": first_drop(eqv)},
    "mean_equal_fraction": {"aurassure_pre_2026-10-12": round(float(eqa.loc["2026-09-01":"2026-10-12"].mean()), 3), "aurassure_post_2026-10-16": round(float(eqa.loc["2026-10-16":].mean()), 3),
                            "airveda_pre_2026-10-12": round(float(eqv.loc["2026-09-01":"2026-10-12"].mean()), 3), "airveda_post_2026-10-16": round(float(eqv.loc["2026-10-16":].mean()), 3)},
    "hourly_noise_ratio_registry_over_workbook": {"aurassure_pre": noise_ratio(AUR, "2026-09-15", "2026-10-12"), "aurassure_post": noise_ratio(AUR, "2026-10-16", "2026-11-30"),
                                                  "airveda_pre": noise_ratio(AV, "2026-09-15", "2026-10-12"), "airveda_post": noise_ratio(AV, "2026-10-16", "2026-10-26")},
    "pre_vs_post_recovery_registry_identical": "checked in exploration: >=93.6 % of shared sensor-hours identical in every network-month (aq-out2 vs v2)"}

# 5c. 3-Nov step vs upwind fire exposure (physical aerosol change vs constant processing step)
fire = pd.read_parquet(H.cd.G2, columns=["hour_utc", "emi_fire_frp_50_150km_0_24h"]).groupby("hour_utc").emi_fire_frp_50_150km_0_24h.median().reindex(IDX)
fd = fire.groupby(IDX.floor("D")).median()
rat = (D.log1(A_med) - D.log1(cpal)); rd = rat.groupby(IDX.floor("D")).median()
ratv = (D.log1(Vb) - D.log1(HD.ref_aligned(Pb, 1))); rdv = ratv.groupby(IDX.floor("D")).median()
from scipy.stats import spearmanr
def sp(x, y):
    m = x.notna() & y.notna()
    if m.sum() < 8:
        return None
    r, p = spearmanr(x[m], y[m]); return {"rho": round(float(r), 3), "p": round(float(p), 4), "days": int(m.sum())}
OUT["event_2026_11_03"]["fire_vs_lowcost_over_cpcb_daily"] = {
    "aurassure_registry_2026-10-08..11-30": sp(rd.loc["2026-10-08":], fd.loc["2026-10-08":]),
    "aurassure_registry_post_2026-11-03_only": sp(rd.loc["2026-11-03":], fd.loc["2026-11-03":]),
    "aurassure_registry_pre_2026-11-02_only": sp(rd.loc["2026-10-08":"2026-11-02"], fd.loc["2026-10-08":"2026-11-02"]),
    "airveda_workbook_post_2026-11-03_only": sp(rdv.loc["2026-11-03":], fd.loc["2026-11-03":]),
    "daily_table": {str(d.date()): {"aur_over_cpcb_log": round(float(rd.get(d, np.nan)), 3), "frp_50_150km_24h": round(float(fd.get(d, np.nan)), 1)} for d in pd.date_range("2026-10-28", "2026-11-12", tz="UTC")}}
OUT["event_2026_11_03"]["hourly_ratio_2026-11-02T12..11-03T18"] = {str(t): {"aur_over_cpcb_t+1": round(float(v), 2) if np.isfinite(v) else None,
                                                                           "airveda_wb_over_aurassure_wb": round(float(w), 2) if np.isfinite(w) else None}
                                                                     for t, v, w in zip(IDX, (A_med / cpal).to_numpy(), (Vb / Ab).to_numpy()) if pd.Timestamp("2026-11-02 12:00", tz="UTC") <= t <= pd.Timestamp("2026-11-03 18:00", tz="UTC")}
log("further candidates done")
OUT["meta"] = {"dataset_refs": H.dataset_refs(("G2_sensor_hour.parquet", "research_readings_ist.parquet", "qa_readings.parquet", "sensors.parquet")),
               "seed": H.SEED, "detector_version": HD.VERSION, "c6_detector_version": D.VERSION,
               "code_sha256": H.code_hash(["h_common.py", "h_detectors.py", "h3_aggregator.py", "detectors.py", "c6_data.py"]),
               "score_semantics": "deviation statistics (log ratios, robust z, correlations); NOT probabilities of fault"}
json.dump(OUT, open(os.path.join(H.HERE, "h3_aggregator_results.json"), "w"), indent=1, default=str)
log("written")
