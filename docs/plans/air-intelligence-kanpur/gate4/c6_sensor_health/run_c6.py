"""C6 -- sensor health & fault detection, independent of adaptive calibration. Reproduces every C6 number.

    /Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-venv/bin/python -W ignore run_c6.py

Reads the immutable G2 snapshot (read-only), works on IN-MEMORY copies, writes only into this folder.
Stages: 1 tune thresholds on unmodified clean data (Aug-Sep) -> 2 baseline alarm rates (Aug-Sep tune, Oct-Nov hold-out)
-> 3 synthetic fault injection -> 4 simultaneous / whole-network faults -> 5 real-data findings
-> 6 adaptive calibration vs a slow drift (concealment test) -> 7 outputs (JSON, Model Lab configs, separated
corrected-concentration and degradation-evidence files).
"""
import json, os, sys, time, hashlib
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import detectors as D
import c6_data as cd

SEED = 20261220
TARGET_RATE = 0.02            # tuning rule: smallest threshold whose sensor-day alarm rate on clean Aug-Sep <= 2 %
TUNE_END = pd.Timestamp("2026-10-01", tz="UTC")
OUT = HERE
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


# ----------------------------------------------------------------------------------------------------------- data
W = cd.load()
X0, OK, NET, RH = W["X"], W["ok"], W["net"], W["RH"]
IDX = X0.index
CLEAN = cd.clean_sensors(W["flags"])
OBS_D = (X0.notna().groupby(IDX.floor("D")).sum() >= 12)
POP = OBS_D[CLEAN]                                   # evaluation population: clean sensor-days with >=12 observed hours
DAYS = POP.index
TUNE_D = DAYS < TUNE_END
pop_ids = [f"{s}|{d.date()}" for s in CLEAN for d in DAYS[POP[s].to_numpy()]]
log("clean sensors", len(CLEAN), NET[CLEAN].value_counts().to_dict(), "pop sensor-days", len(pop_ids))


def sday(A):
    return A.groupby(A.index.floor("D")).any()


def rate(A, mask_days=None):
    Ad = sday(A)[CLEAN].reindex(DAYS, fill_value=False) & POP
    m = POP if mask_days is None else POP & pd.DataFrame({c: mask_days for c in CLEAN}, index=DAYS)
    return float((Ad & m).to_numpy().sum() / max(1, m.to_numpy().sum()))


# ------------------------------------------------------------------------------------------- detector battery
PARAMS = {k: dict(v) for k, v in D.DEFAULTS.items()}
SENSOR_DETECTORS = ["missing", "delay", "frozen", "clip", "replay", "spike", "bias", "drift", "rh", "gain_cp"]


def run_detectors(X, params, with_replay=True):
    C = D.consensus_leave_out(X, OK, NET)
    R = D.residual(X, C)
    A, S = {}, {}
    g, _ = D.detect_gap(X, **params["gap"]); c, _ = D.detect_completeness(X, **params["completeness"])
    A["missing"] = g | c
    A["delay"], S["delay"] = D.detect_delay(X, C, **params["delay"])
    A["frozen"], S["frozen"] = D.detect_frozen(X, **params["frozen"])
    A["clip"], S["clip"] = D.detect_clipping(X, C, **params["clip"])
    if with_replay:
        A["replay"], S["replay"], S["replay_info"] = D.detect_replay(X, **params["replay"])
    A["spike"], S["spike"] = D.detect_spike(R, **params["spike"])
    A["bias"], S["bias"] = D.detect_bias(R, **params["bias"])
    A["drift"], S["drift"] = D.detect_drift(R, C=C, **params["drift"])
    A["rh"], S["rh"] = D.detect_rh_response(R, RH, **params["rh"])
    A["gain_cp"], S["gain_cp"] = D.detect_gain_changepoint(X, C, **params["gain_cp"])
    return A, S, C, R


# ------------------------------------------------------------------------------------------- 1. tuning
def tune():
    C = D.consensus_leave_out(X0, OK, NET); R = D.residual(X0, C)
    grids = {
        "frozen": ("min_run_h", list(range(4, 25)), lambda v: D.detect_frozen(X0, min_run_h=v)[0]),
        "spike": ("floor", list(np.round(np.arange(0.5, 3.01, 0.05), 2)), None),
        "bias": ("thr", list(np.round(np.arange(0.25, 1.51, 0.02), 2)), None),
        "drift": ("thr", list(np.round(np.arange(0.12, 0.61, 0.01), 2)), lambda v: D.detect_drift(R, C=C, **D.p("drift", thr=v))[0]),
        "rh": ("thr", list(np.round(np.arange(0.3, 1.51, 0.02), 2)), None),
        "gain_cp": ("thr", list(np.round(np.arange(0.25, 1.51, 0.02), 2)), None),
        "delay": ("min_gain", list(np.round(np.arange(0.25, 0.81, 0.05), 2)), lambda v: D.detect_delay(X0, C, **D.p("delay", min_gain=v))[0]),
        "clip": ("min_cons_range", list(np.round(np.arange(0.3, 1.51, 0.1), 2)), lambda v: D.detect_clipping(X0, C, **D.p("clip", min_cons_range=v))[0]),
        "replay": ("min_corr", list(np.round(np.arange(0.97, 0.9951, 0.005), 3)), None),
    }
    sc = {"spike": D.detect_spike(R, **D.p("spike", floor=0))[1].abs(),
          "bias": D.detect_bias(R)[1].abs(), "rh": D.detect_rh_response(R, RH)[1].abs(),
          "gain_cp": D.detect_gain_changepoint(X0, C)[1].abs(), "replay": D.detect_replay(X0, min_corr=0.9)[1]}
    out = {}
    for name, (par, grid, fn) in grids.items():
        chosen = None; trail = []
        for v in grid:
            A = fn(v) if fn else (sc[name] > v if name != "replay" else sc[name] >= v)
            r = rate(A, TUNE_D); trail.append((v, round(r, 4)))
            if r <= TARGET_RATE:
                chosen = v; break
        if chosen is None:
            chosen = grid[-1]
        PARAMS[name][par] = float(chosen) if not isinstance(chosen, int) else chosen
        out[name] = {"param": par, "value": chosen, "tune_rate_at_value": trail[-1][1], "grid_tried": len(trail)}
        log("tuned", name, par, chosen, trail[-1][1])
    return out


TUNED = tune()

# ------------------------------------------------------------------------------------------- 2. baseline
A0, S0, C0, R0 = run_detectors(X0, PARAMS)
baseline = {}
union0 = None
for k in SENSOR_DETECTORS:
    baseline[k] = {"alarm_rate_tune_AugSep": round(rate(A0[k], TUNE_D), 4),
                   "alarm_rate_holdout_OctNov": round(rate(A0[k], ~TUNE_D), 4), "alarm_rate_all": round(rate(A0[k]), 4)}
    if k != "missing":
        union0 = A0[k] if union0 is None else (union0 | A0[k])
baseline["any_except_missing"] = {"alarm_rate_tune_AugSep": round(rate(union0, TUNE_D), 4),
                                  "alarm_rate_holdout_OctNov": round(rate(union0, ~TUNE_D), 4), "alarm_rate_all": round(rate(union0), 4)}
_ug = D.detect_drift(R0, **{**PARAMS["drift"], "level_guard": None})[0]
baseline["drift_without_level_guard"] = {"alarm_rate_tune_AugSep": round(rate(_ug, TUNE_D), 4),
                                         "alarm_rate_holdout_OctNov": round(rate(_ug, ~TUNE_D), 4), "alarm_rate_all": round(rate(_ug), 4)}
log("baseline", json.dumps(baseline))

# ------------------------------------------------------------------------------------------- 3. injection
FAULTS = {   # type: (magnitudes, duration_h, events per sensor, target detector)
    "missing": (["outage_6h", "outage_48h", "intermittent_40pct_72h"], None, 2, "missing"),
    "delay": ([2, 4, 6], 7 * 24, 1, "delay"),
    "frozen": ([6, 12, 48], None, 2, "frozen"),
    "clip": ([0.10, 0.25, 0.50], 14 * 24, 1, "clip"),
    "replay": ([0.0, 0.03, 0.10], 48, 2, "replay"),
    "spike": ([2.5, 5.0, 10.0], None, 3, "spike"),
    "bias": ([1.15, 1.3, 1.6], 7 * 24, 1, "bias"),
    "drift": ([0.005, 0.01, 0.02], 30 * 24, 1, "drift"),
    "rh": ([0.3, 0.6, 1.2], 21 * 24, 1, "rh"),
    "gain_change": ([1.3, 1.6, 0.6], 21 * 24, 1, "gain_cp"),
}
EARLIEST = pd.Timestamp("2026-08-22", tz="UTC")


def duration(ft, mag, rng):
    if ft == "missing":
        return {"outage_6h": 6, "outage_48h": 48, "intermittent_40pct_72h": 72}[mag]
    if ft == "frozen":
        return int(mag)
    if ft == "spike":
        return int(rng.integers(1, 4))
    return FAULTS[ft][1]


def pick_onset(X, s, dur, rng, taken):
    avail = X[s].notna().to_numpy()
    lo = IDX.get_loc(EARLIEST); hi = len(IDX) - dur - 24
    for _ in range(400):
        t = int(rng.integers(lo, hi))
        if not avail[t]:
            continue
        a, b = max(0, t - 14 * 24), t + dur
        if avail[a:t].mean() < 0.7 or avail[t:b].mean() < 0.7:
            continue
        if any(abs(t - u) < (dur + du + 5 * 24) for u, du in taken):
            continue
        return t
    return None


COLS = list(X0.columns)


def inject(A, s, ft, mag, t, dur, rng):
    """Apply one fault to column s of the in-memory numpy copy A (hours x sensors, columns = COLS). Returns event."""
    j = COLS.index(s)
    seg = slice(t, t + dur)
    x = A[seg, j].copy()
    ev = {"sensor": s, "type": ft, "mag": mag, "onset": t, "end": t + dur}
    if ft == "missing":
        if mag.startswith("outage"):
            A[seg, j] = np.nan
        else:
            m = rng.random(dur) < 0.4; x[m] = np.nan; A[seg, j] = x
    elif ft == "delay":
        A[seg, j] = A[t - mag:t - mag + dur, j]
    elif ft == "frozen":
        A[seg, j] = A[t, j]
    elif ft == "clip":
        cap = np.nanquantile(x, 1 - mag); A[seg, j] = np.where(np.isfinite(x), np.minimum(x, cap), np.nan); ev["cap"] = float(cap)
    elif ft == "replay":
        if rng.random() < 0.5:
            src = s; off = int(rng.integers(7 * 24, 30 * 24))
        else:
            src = str(rng.choice([c for c in CLEAN if c != s])); off = int(rng.integers(24, 30 * 24))
        off = min(off, t)
        y = A[t - off:t - off + dur, COLS.index(src)] * np.exp(rng.normal(0, mag, dur)) if mag > 0 else A[t - off:t - off + dur, COLS.index(src)].copy()
        A[seg, j] = y; ev.update({"source": src, "offset_h": off})
    elif ft == "spike":
        f = mag if rng.random() < 0.5 else 1.0 / mag
        A[seg, j] = x * f; ev["factor"] = f
    elif ft == "bias":
        f = mag if rng.random() < 0.5 else 1.0 / mag
        A[seg, j] = x * f; ev["factor"] = f
    elif ft == "drift":
        sg = 1 if rng.random() < 0.5 else -1
        days = np.arange(dur) / 24.0
        A[seg, j] = x * np.clip(1 + sg * mag * days, 0.05, None); ev["sign"] = sg
    elif ft == "rh":
        h = ((RH[s].to_numpy()[seg] - 60) / 40).clip(0, 1)
        h = np.where(np.isfinite(h), h, 0)
        A[seg, j] = x * (1 + mag * h)
    elif ft == "gain_change":
        pre = A[max(0, t - 14 * 24):t, j]; m = np.nanmedian(pre)
        A[seg, j] = np.exp(np.log(m) + mag * (np.log(np.clip(x, 1, None)) - np.log(m)))
    return ev


def make_trial(ft, mag, rng, sensors):
    A = X0.to_numpy(copy=True); events = []
    n_ev = FAULTS[ft][2]
    for s in sensors:
        taken = []
        for _ in range(n_ev):
            dur = duration(ft, mag, rng)
            t = pick_onset(X0, s, dur, rng, taken)
            if t is None:
                continue
            taken.append((t, dur)); events.append(inject(A, s, ft, mag, t, dur, rng))
    return pd.DataFrame(A, index=IDX, columns=COLS), events


def evaluate(A, events, target, grace_h=24):
    """Event recall / time-to-detection for target detector and for any detector; sensor-day precision."""
    union = None
    for k in A:
        if k != "missing":
            union = A[k] if union is None else (union | A[k])
    rec_t, rec_any, ttd = [], [], []
    fault_days = pd.DataFrame(False, index=DAYS, columns=CLEAN)
    for ev in events:
        s, a, b = ev["sensor"], ev["onset"], min(len(IDX), ev["end"] + grace_h)
        hit = np.where(A[target][s].to_numpy()[a:b])[0]
        rec_t.append(len(hit) > 0)
        if len(hit):
            ttd.append(int(hit[0]))
        rec_any.append(bool(union[s].to_numpy()[a:b].any()) or len(hit) > 0)
        fd = IDX[a:b].floor("D").unique()
        if s in fault_days.columns:
            fault_days.loc[fault_days.index.isin(fd), s] = True
    Ad = sday(A[target])[CLEAN].reindex(DAYS, fill_value=False) & POP
    tp = int((Ad & fault_days).to_numpy().sum()); fp = int((Ad & ~fault_days).to_numpy().sum())
    prev = float((fault_days & POP).to_numpy().sum() / POP.to_numpy().sum())
    return {"events": len(events), "recall": round(float(np.mean(rec_t)), 3) if events else None,
            "recall_any_detector": round(float(np.mean(rec_any)), 3) if events else None,
            "median_ttd_h": float(np.median(ttd)) if ttd else None,
            "precision_sensor_day": round(tp / (tp + fp), 3) if tp + fp else None,
            "tp_days": tp, "fp_days": fp, "fault_day_prevalence": round(prev, 4)}


rng = np.random.default_rng(SEED)
inj_results = {}; all_events = []
for ft, (mags, _, _, target) in FAULTS.items():
    for mag in mags:
        agg = []
        for rep in range(2):
            sensors = list(rng.choice(CLEAN, size=10, replace=False))
            X, events = make_trial(ft, mag, rng, sensors)
            A, _, _, _ = run_detectors(X, PARAMS, with_replay=(ft == "replay"))
            if ft != "replay":
                A["replay"] = A0["replay"]            # replay search only run where relevant (cost); baseline kept
            r = evaluate(A, events, target); r["rep"] = rep; agg.append(r)
            for ev in events:
                all_events.append({**{k: (str(v) if k == "mag" else v) for k, v in ev.items()},
                                   "onset_utc": str(IDX[ev["onset"]]), "rep": rep})
        tot = sum(a["events"] for a in agg)
        far_h = baseline[target]["alarm_rate_holdout_OctNov"]
        mean_days = float(np.mean([(e["end"] - e["onset"] + 24) / 24 for e in all_events if e["type"] == ft and str(e["mag"]) == str(mag)]))
        tp = sum(a["tp_days"] for a in agg); fp = sum(a["fp_days"] for a in agg)
        ttds = [a["median_ttd_h"] for a in agg if a["median_ttd_h"] is not None]
        inj_results[f"{ft}|{mag}"] = {
            "fault": ft, "magnitude": mag, "target_detector": target, "events": tot,
            "recall": round(sum(a["recall"] * a["events"] for a in agg) / tot, 3),
            "recall_any_detector": round(sum(a["recall_any_detector"] * a["events"] for a in agg) / tot, 3),
            "chance_recall_from_alarm_rate": round(1 - (1 - far_h) ** mean_days, 3),
            "false_alarm_rate_clean_sensor_day_holdout": far_h,
            "precision_sensor_day": round(tp / (tp + fp), 3) if tp + fp else None,
            "fault_day_prevalence": round(float(np.mean([a["fault_day_prevalence"] for a in agg])), 4),
            "median_ttd_h": float(np.median(ttds)) if ttds else None}
        log("inject", ft, mag, json.dumps(inj_results[f"{ft}|{mag}"]))

# ------------------------------------------------------------------------------------------- 4. simultaneous faults
special = {}
# 4a: the same +60% bias in 10/30/50 % of the Airveda network at the same onset (consensus contamination)
av_active = [s for s in X0.columns if NET[s] == "airveda" and X0[s].loc["2026-09-01":"2026-09-30"].notna().mean() > 0.6]
onset = IDX.get_loc(pd.Timestamp("2026-09-10", tz="UTC"))
for frac in (0.1, 0.3, 0.5):
    rs = np.random.default_rng(SEED + int(frac * 100))
    sel = list(rs.choice(av_active, size=max(1, int(round(frac * len(av_active)))), replace=False))
    Am = X0.to_numpy(copy=True); events = []
    for s in sel:
        j = COLS.index(s); Am[onset:onset + 168, j] *= 1.6
        events.append({"sensor": s, "onset": onset, "end": onset + 168})
    X = pd.DataFrame(Am, index=IDX, columns=COLS)
    A, _, _, _ = run_detectors(X, PARAMS, with_replay=False)
    det = [bool(A["bias"][e["sensor"]].to_numpy()[onset:onset + 192].any()) for e in events]
    det_d = [bool(A["drift"][e["sensor"]].to_numpy()[onset:onset + 192].any()) for e in events]
    special[f"same_bias_x1.6_{int(frac*100)}pct_of_airveda"] = {"n_injected": len(sel), "n_network_active": len(av_active),
                                                              "bias_recall": round(float(np.mean(det)), 3)}
    log("simultaneous", frac, special[f"same_bias_x1.6_{int(frac*100)}pct_of_airveda"])

# 4b: mixed -- 10 clean sensors, each a different fault type (middle magnitude), same onset
rs = np.random.default_rng(SEED + 7)
mix_onset = IDX.get_loc(pd.Timestamp("2026-09-08 06:00", tz="UTC"))
cand = [s for s in CLEAN if X0[s].iloc[mix_onset - 14 * 24:mix_onset + 30 * 24].notna().mean() > 0.7 and np.isfinite(X0[s].iloc[mix_onset])]
sel = list(rs.choice(cand, size=min(10, len(cand)), replace=False))
Am = X0.to_numpy(copy=True); events = []
for s, (ft, (mags, _, _, target)) in zip(sel, FAULTS.items()):
    dur = duration(ft, mags[1], rs)
    ev = inject(Am, s, ft, mags[1], mix_onset, dur, rs); ev["target"] = target; events.append(ev)
X = pd.DataFrame(Am, index=IDX, columns=COLS)
A, _, _, _ = run_detectors(X, PARAMS, with_replay=True)
mixed = []
for ev in events:
    a, b = ev["onset"], min(len(IDX), ev["end"] + 24)
    fired = {k: int(np.argmax(A[k][ev["sensor"]].to_numpy()[a:b])) for k in A if A[k][ev["sensor"]].to_numpy()[a:b].any()}
    mixed.append({"sensor": ev["sensor"], "fault": ev["type"], "magnitude": str(ev["mag"]), "target": ev["target"],
                  "target_detected": ev["target"] in fired, "ttd_h": fired.get(ev["target"]), "detectors_fired": sorted(fired)})
special["mixed_10_faults_same_onset"] = {"onset": str(IDX[mix_onset]), "n": len(mixed),
                                         "target_recall": round(float(np.mean([m["target_detected"] for m in mixed])), 3), "events": mixed}
log("mixed", special["mixed_10_faults_same_onset"]["target_recall"])

# 4c: whole-network (common-mode) faults
CPCB_MEAN = W["CPCB"].mean(axis=1)
CAMS = W["CAMS"]
AUR = [s for s in X0.columns if NET[s] == "aurassure"]
AV = [s for s in X0.columns if NET[s] == "airveda"]
cm = PARAMS["common_mode"]


def cm_run(X, sensors, ref, start):
    al, dev, frac, eps = D.detect_common_mode(X.loc[start:], OK.loc[start:], sensors, ref.loc[start:], **cm)
    return al, dev, frac, eps


CM_TARGET = 0.10
for thr in np.round(np.arange(0.25, 1.01, 0.05), 2):
    rates = []
    for sens, ref, start in ((AUR, CPCB_MEAN, "2026-10-08"), (AV, CAMS, "2026-08-01")):
        a_, d_, _, _ = D.detect_common_mode(X0.loc[start:], OK.loc[start:], sens, ref.loc[start:], **{**cm, "thr": float(thr)})
        rates.append(float(a_[d_.notna()].mean()))
    if max(rates) <= CM_TARGET:
        break
PARAMS["common_mode"]["thr"] = float(thr); cm = PARAMS["common_mode"]
log("common-mode thr", thr, rates)
net_trials = []
scen = [("aurassure", AUR, CPCB_MEAN, "2026-10-08", o) for o in ("2026-10-24", "2026-11-14", "2026-11-20")] + \
       [("airveda", AV, CAMS, "2026-08-01", o) for o in ("2026-08-25", "2026-09-10", "2026-09-25")]
kinds = [("transient", 1.5, 48), ("transient", 1.3, 72), ("persistent", 1.3, None), ("persistent", 1.6, None)]
for netname, sens, ref, start, on in scen:
    al0, _, _, _ = cm_run(X0, sens, ref, start)
    for kind, f, dur in kinds:
        Am = X0.to_numpy(copy=True); t = IDX.get_loc(pd.Timestamp(on, tz="UTC"))
        end = len(IDX) if dur is None else t + dur
        if netname == "airveda" and dur is None:
            end = min(end, IDX.get_loc(pd.Timestamp("2026-10-01", tz="UTC")))
        cols = [COLS.index(s) for s in sens]
        Am[t:end, cols] *= f
        X = pd.DataFrame(Am, index=IDX, columns=COLS)
        al, dev, frac, eps = cm_run(X, sens, ref, start)
        d0 = pd.Timestamp(on, tz="UTC")
        ep = [e for e in eps if pd.Timestamp(e["onset_day"], tz="UTC") >= d0 and pd.Timestamp(e["onset_day"], tz="UTC") <= d0 + pd.Timedelta(days=2)]
        base_eps = [e for e in cm_run(X0, sens, ref, start)[3] if d0 <= pd.Timestamp(e["onset_day"], tz="UTC") <= d0 + pd.Timedelta(days=2)]
        expected = "transient" if kind == "transient" else "persistent"
        # sensor-level bias detector on the same injected network (should be blind to a common-mode fault)
        A_b, _ = D.detect_bias(D.residual(X, D.consensus_leave_out(X, OK, NET)), **PARAMS["bias"])
        frac_bias = float(A_b[sens].iloc[t:t + 72].any().mean())
        net_trials.append({"network": netname, "reference": "CPCB" if netname == "aurassure" else "CAMS", "onset": on,
                           "kind": kind, "factor": f, "duration_h": dur, "detected": bool(ep), "unmodified_data_also_alarmed_here": bool(base_eps),
                           "ttd_days": (pd.Timestamp(ep[0]["onset_day"], tz="UTC") - d0).days if ep else None,
                           "label": ep[0]["label"] if ep else None,
                           "label_correct": bool(ep and ep[0]["label"].startswith(expected)),
                           "sensor_level_bias_detector_fraction_flagged": round(frac_bias, 3)})
    log("network trials", netname, on)
cm_far = {}
for netname, sens, ref, start in (("aurassure", AUR, CPCB_MEAN, "2026-10-08"), ("airveda", AV, CAMS, "2026-08-01"), ("aurassure", AUR, CAMS, "2026-08-01")):
    al0, dev0, _, eps0 = cm_run(X0, sens, ref, start)
    valid = dev0.notna()
    cm_far[f"{netname}_vs_{'CPCB' if ref is CPCB_MEAN else 'CAMS'}"] = {
        "network_days_scored": int(valid.sum()), "alarm_days": int(al0[valid].sum()),
        "alarm_rate": round(float(al0[valid].mean()), 4) if valid.any() else None, "episodes_real_data": eps0}
special["whole_network"] = {"trials": net_trials,
                            "recall": round(float(np.mean([t["detected"] for t in net_trials])), 3),
                            "recall_excluding_confounded_onsets": round(float(np.mean([t["detected"] for t in net_trials if not t["unmodified_data_also_alarmed_here"]])), 3) if any(not t["unmodified_data_also_alarmed_here"] for t in net_trials) else None,
                            "threshold_rule": f"smallest thr with real network-day alarm rate <= {CM_TARGET} for both networks",
                            "label_accuracy_when_detected": round(float(np.mean([t["label_correct"] for t in net_trials if t["detected"]])), 3) if any(t["detected"] for t in net_trials) else None,
                            "real_data_alarm_rates_and_episodes": cm_far}
log("network recall", special["whole_network"]["recall"], special["whole_network"]["label_accuracy_when_detected"])

# ------------------------------------------------------------------------------------------- 5. real-data findings
real = {}
lc = list(X0.columns)
for k in SENSOR_DETECTORS:
    Ad = sday(A0[k])[lc] & OBS_D[lc]
    per_net = {n: int(Ad[[s for s in lc if NET[s] == n]].to_numpy().sum()) for n in ("airveda", "aurassure")}
    top = Ad.sum().sort_values(ascending=False).head(5)
    real[k] = {"sensor_days_alarmed": int(Ad.to_numpy().sum()), "of_sensor_days": int(OBS_D[lc].to_numpy().sum()),
               "by_network": per_net, "top_sensors": {s: int(v) for s, v in top.items() if v > 0}}
# frozen vs QA
qf = W["qa_flags_wide"].fillna("")
qa_frozen = qf.apply(lambda c: c.str.contains("pm25:frozen"))
fz = A0["frozen"]
real["frozen"]["qa_frozen_hours"] = int(qa_frozen.to_numpy().sum())
real["frozen"]["qa_frozen_hours_also_alarmed"] = int((qa_frozen & fz).to_numpy().sum())
real["frozen"]["sensors_with_qa_frozen"] = {s: int(v) for s, v in qa_frozen.sum().sort_values(ascending=False).items() if v > 0}
# clipping on PM10 and RH channels
P10 = W["PM10"]; C10 = D.consensus_leave_out(P10, P10.notna(), NET)
cl10, n10 = D.detect_clipping(P10, C10, **PARAMS["clip"])
qa_cap = qf.apply(lambda c: c.str.contains("pm10:at_cap"))
real["clip_pm10"] = {"sensor_days_alarmed": int(sday(cl10).to_numpy().sum()),
                     "sensors": {s: int(v) for s, v in sday(cl10).sum().sort_values(ascending=False).items() if v > 0},
                     "value_at_alarm_hours_p50": float(np.nanmedian(P10.where(cl10).stack())) if cl10.to_numpy().any() else None,
                     "qa_pm10_cap_hours": int(qa_cap.to_numpy().sum()),
                     "qa_cap_sensors_found": int(len(set(s for s in qa_cap.columns if qa_cap[s].any()) & set(s for s in cl10.columns if cl10[s].any()))),
                     "qa_cap_sensors": int(qa_cap.any().sum())}
CRH = D.consensus_leave_out(RH, RH.notna(), NET)
clrh, _ = D.detect_clipping(RH, CRH, **D.p("clip", min_cons_range=0.05))
real["clip_rh"] = {"by_network": {n: int(sday(clrh)[[s for s in lc if NET[s] == n]].to_numpy().sum()) for n in ("airveda", "aurassure")},
                   "rh_value_at_alarm_p50": float(np.nanmedian(RH.where(clrh).stack())) if clrh.to_numpy().any() else None}
real["replay"]["matches"] = S0["replay_info"]
dl = S0["delay"].where(A0["delay"])
real["delay"]["sensors_lag_mode"] = {s: float(dl[s].dropna().mode().iloc[0]) for s in lc if dl[s].notna().sum() >= 24}
# hour-level network glitches
gl = {}
for netname, sens, ref in (("aurassure", AUR, CPCB_MEAN.fillna(CAMS)), ("airveda", AV, CPCB_MEAN.fillna(CAMS))):
    ga, gd = D.detect_network_hour_glitch(X0, OK, sens, ref)
    gl[netname] = {"hours": int(ga.sum()), "examples": [str(t) for t in ga[ga].index[:8]],
                   "utc_hour_histogram": {int(h): int(v) for h, v in ga[ga].groupby(ga[ga].index.hour).size().items()}}
real["network_hour_glitch"] = gl
# environmental channel plausibility vs ERA5 (retrospective: ERA5 ~5 days late)
tdiff = W["TEMP"].sub(W["ERA5_T"], axis=0); tdd = tdiff.groupby(IDX.floor("D")).median()
tch = (tdd - tdd.rolling(14, min_periods=7).median().shift(1)).abs() > 5
rhflat = (RH.rolling(24, min_periods=20).std() < 0.5) & (RH < 95)
real["env_channels"] = {"temp_offset_shift_gt5C_sensor_days": int(tch.to_numpy().sum()),
                        "temp_shift_sensors": {s: int(v) for s, v in tch.sum().sort_values(ascending=False).head(5).items() if v > 0},
                        "rh_flatline_24h_sensor_days_below95": int(sday(rhflat).to_numpy().sum()),
                        "rh_flat_sensors": {s: int(v) for s, v in sday(rhflat).sum().sort_values(ascending=False).head(5).items() if v > 0}}

# Nov-3 step: reference behaviour
d = pd.DataFrame({"aur": X0[AUR].where(OK[AUR]).median(axis=1), "cpcb": CPCB_MEAN, "cams": CAMS})
dd = d.groupby(IDX.floor("D")).median().loc["2026-10-20":"2026-11-16"]
dd["aur_over_cpcb"] = dd.aur / dd.cpcb; dd["cpcb_over_cams"] = dd.cpcb / dd.cams
h = d.dropna()
pre = h.loc["2026-10-08":"2026-11-01"]; post = h.loc["2026-11-03":"2026-11-30"]
band = lambda z: z[(z.cpcb >= 60) & (z.cpcb <= 110)]
real["nov03_step"] = {
    "daily_table": {str(k.date()): {c: round(float(v), 2) for c, v in r.items()} for k, r in dd.iterrows()},
    "conc_matched_ratio_cpcb_60_110": {"pre_Oct08_Nov01": {"median_aur_over_cpcb": round(float((band(pre).aur / band(pre).cpcb).median()), 2), "hours": len(band(pre))},
                                       "post_Nov03_Nov30": {"median_aur_over_cpcb": round(float((band(post).aur / band(post).cpcb).median()), 2), "hours": len(band(post))}},
    "cpcb_over_cams_median": {"pre": round(float((pre.cpcb / pre.cams).median()), 2), "post": round(float((post.cpcb / post.cams).median()), 2)},
    "common_mode_episodes_aurassure_vs_cpcb": [e for e in cm_far["aurassure_vs_CPCB"]["episodes_real_data"] if "2026-10-30" <= e["onset_day"] <= "2026-11-07"],
}
nov = {}
for refname, ref, start in (("CPCB", CPCB_MEAN, "2026-10-08"), ("CAMS", CAMS, "2026-08-01")):
    for adj in (True, False):
        for thr in (0.25, PARAMS["common_mode"]["thr"]):
            _, dv, fr, eps = D.detect_common_mode(X0.loc[start:], OK.loc[start:], AUR, ref.loc[start:], **{**cm, "thr": thr, "conc_adjust": adj})
            nov[f"aurassure_vs_{refname}|conc_adjust={adj}|thr={thr}"] = {
                "episodes_2026-10-30..11-07": [e for e in eps if "2026-10-30" <= e["onset_day"] <= "2026-11-07"],
                "score_2026-11-01..11-08": {str(k.date()): round(float(v), 3) for k, v in dv.loc["2026-11-01":"2026-11-08"].dropna().items()}}
real["nov03_step"]["common_mode_variants"] = nov
# cross-vendor check (Atmos, a third vendor, single device) and humidity before/after the step
_g = pd.read_parquet(cd.G2, columns=["hour_utc", "y_pm25", "qa_pm25", "sen_network", "sen_humidity_pct"])
_at = _g[(_g.sen_network == "atmos") & (_g.qa_pm25 == "ok")].set_index("hour_utc").y_pm25.reindex(IDX)
_rh = RH[AUR].median(axis=1)
def _win(a, b):
    m = pd.DataFrame({"atm": _at, "aur": d.aur, "cpcb": CPCB_MEAN, "rh": _rh}).loc[a:b]
    return {"atmos_over_cpcb_median": round(float((m.atm / m.cpcb).median()), 2), "aurassure_over_cpcb_median": round(float((m.aur / m.cpcb).median()), 2),
            "aurassure_rh_median_pct": round(float(m.rh.median()), 1), "hours_atmos_cpcb": int((m.atm.notna() & m.cpcb.notna()).sum())}
real["nov03_step"]["cross_vendor_and_humidity"] = {"2026-10-20..11-01": _win("2026-10-20", "2026-11-01 23:00"), "2026-11-03..11-15": _win("2026-11-03", "2026-11-15 23:00")}
log("real data done")

# ------------------------------------------------------------------------------------------- 6. adaptive calibration
meta = W["meta"]
PAIRED = [s for s in AUR if meta.loc[s, "ref_km"] <= 2.5 and W["flags"].loc[s, "bad"] < 0.10
          and (X0[s].where(OK[s]).loc["2026-10-07":].notna() & W["CPCB"][meta.loc[s, "ref"]].loc["2026-10-07":].notna()).sum() >= 600]
log("paired", PAIRED)
CAL_START = pd.Timestamp("2026-10-07", tz="UTC")
x_ok = X0.where(OK)


def calibrate(x, y):
    rp, rpar = D.rolling_calibration(x, y)
    kp, kst = D.kalman_calibration(x, y)
    tr = pd.DataFrame({"x": x, "y": y}).dropna(); tr = tr[tr.index < CAL_START + pd.Timedelta(days=14)]
    b, a = np.polyfit(tr.x, tr.y, 1); fp = a + b * x
    return {"rolling7d": rp, "kalman": kp, "fixed14d": fp, "raw": x}, rpar, kst


DRIFTS = [("+1%/day", 0.01, "2026-10-21"), ("+2%/day", 0.02, "2026-10-21"), ("+1%/day", 0.01, "2026-11-08"),
          ("+2%/day", 0.02, "2026-11-08"), ("-1%/day", -0.01, "2026-11-08")]
cal_clean = {}; gains_clean_roll = {}; gains_clean_kal = {}
for s in PAIRED:
    x = x_ok[s].loc[CAL_START:]; y = W["CPCB"][meta.loc[s, "ref"]].loc[CAL_START:]
    preds, rpar, kst = calibrate(x, y)
    cal_clean[s] = (preds, y)
    gains_clean_roll[s] = np.log(rpar.gain.clip(lower=1e-3))
    gains_clean_kal[s] = np.log(kst.gain.groupby(kst.index.floor("D")).last().clip(lower=1e-3))
GR = pd.DataFrame(gains_clean_roll); GK = pd.DataFrame(gains_clean_kal)
MON = {"ref_lo_d": 21, "ref_hi_d": 7}


def tune_monitor(G):
    for thr in np.round(np.arange(0.10, 1.01, 0.02), 2):
        al, ch = D.parameter_trajectory_monitor(G, thr=thr, **MON)
        v = ch.notna()
        r_ = (al & v).to_numpy().sum() / max(1, v.to_numpy().sum())
        if r_ <= TARGET_RATE:
            return float(thr), float(r_), int(v.to_numpy().sum())
    return 1.0, None, 0


thr_roll = tune_monitor(GR); thr_kal = tune_monitor(GK)
log("monitor thresholds", thr_roll, thr_kal)
conceal = []; evidence = {}; corrected_rows = []


def metrics(p, y, mask):
    e = (p - y)[mask].dropna()
    return {"n": int(len(e)), "bias": round(float(e.mean()), 2), "mae": round(float(e.abs().mean()), 2)}


for s in PAIRED:
    preds_c, y = cal_clean[s]
    for name, r, on in DRIFTS:
        t0 = pd.Timestamp(on, tz="UTC")
        x = x_ok[s].loc[CAL_START:].copy()
        days = ((x.index - t0) / pd.Timedelta(days=1)).to_numpy()
        fac = np.where(days >= 0, np.clip(1 + r * days, 0.05, None), 1.0)
        xd = x * fac
        preds_d, rpar_d, kst_d = calibrate(xd, y)
        win = (x.index >= t0)
        late = x.index >= t0 + pd.Timedelta(days=14)
        row = {"sensor": s, "drift": name, "onset": on,
               "raw_injected_excess_median_pct": round(100 * float(np.median(fac[win] - 1)), 1)}
        for m in ("raw", "fixed14d", "rolling7d", "kalman"):
            pc, pdft = preds_c[m], preds_d[m]
            vis = (pdft / pc - 1)[win & pc.notna().to_numpy() & (pc.abs() > 5).to_numpy()]
            row[f"{m}_visible_excess_median_pct"] = round(100 * float(vis.median()), 1) if len(vis) else None
            row[f"{m}_bias_vs_cpcb_clean"] = metrics(pc, y, win)["bias"]
            row[f"{m}_bias_vs_cpcb_drifted"] = metrics(pdft, y, win)["bias"]
            row[f"{m}_mae_vs_cpcb_clean"] = metrics(pc, y, win)["mae"]
            row[f"{m}_mae_vs_cpcb_drifted"] = metrics(pdft, y, win)["mae"]
        # degradation evidence: gain trajectories (target sensor drifted, others clean -> regional term)
        GRd = GR.copy(); GRd[s] = np.log(rpar_d.gain.clip(lower=1e-3))
        GKd = GK.copy(); GKd[s] = np.log(kst_d.gain.groupby(kst_d.index.floor("D")).last().clip(lower=1e-3))
        alr, chr_ = D.parameter_trajectory_monitor(GRd, thr=thr_roll[0], **MON)
        alk, chk = D.parameter_trajectory_monitor(GKd, thr=thr_kal[0], **MON)
        # raw-vs-consensus residual (consensus is leave-self-out, so it is not affected by this sensor's drift)
        xs_full = X0[s].copy(); dfull = ((IDX - t0) / pd.Timedelta(days=1)).to_numpy()
        xs_full = xs_full * np.where(dfull >= 0, np.clip(1 + r * dfull, 0.05, None), 1.0)
        Rs = D.residual(xs_full.to_frame(), C0[[s]])
        ald, chd = D.detect_drift(Rs, C=C0[[s]], **PARAMS["drift"])
        alb, _ = D.detect_bias(Rs, **PARAMS["bias"])

        def first(al_series, daily_index=True):
            z = al_series[al_series.index >= t0]
            z = z[z]
            return None if z.empty else round(float((z.index[0] - t0) / pd.Timedelta(days=1)), 1)
        row["ttd_days_rolling_gain_monitor"] = first(alr[s])
        row["ttd_days_kalman_gain_monitor"] = first(alk[s])
        row["ttd_days_residual_drift_detector"] = first(ald[s])
        row["ttd_days_residual_bias_detector"] = first(alb[s])
        # false alarms of the same monitors on this sensor BEFORE onset (clean period)
        row["pre_onset_alarm_days_rolling_gain"] = int(alr[s][alr.index < t0].sum())
        row["pre_onset_alarm_days_kalman_gain"] = int(alk[s][alk.index < t0].sum())
        conceal.append(row)
        key = f"{s}|{name}|{on}"
        evidence[key] = {"rolling_log_gain_change_net_regional": {str(k.date()): round(float(v), 3) for k, v in chr_[s].dropna().items()},
                         "kalman_log_gain_change_net_regional": {str(k.date()): round(float(v), 3) for k, v in chk[s].dropna().items()},
                         "residual_drift_score": {str(k.date()): round(float(v), 3) for k, v in chd[s].loc[CAL_START:].dropna().items()},
                         "alarms": {"rolling_gain": [str(k.date()) for k in alr[s][alr[s]].index],
                                    "kalman_gain": [str(k.date()) for k in alk[s][alk[s]].index],
                                    "residual_drift": sorted({str(k.date()) for k in ald[s][ald[s]].index})}}
        if name == "+2%/day" and on == "2026-10-21":
            for m in ("rolling7d", "kalman"):
                corrected_rows.append(pd.DataFrame({"sensor_id": s, "hour_utc": preds_d[m].index, "scenario": "drift_+2pct_day_from_2026-10-21",
                                                    "method": m, "pm25_corrected": preds_d[m].to_numpy()}))
    for m in ("rolling7d", "kalman", "fixed14d"):
        corrected_rows.append(pd.DataFrame({"sensor_id": s, "hour_utc": preds_c[m].index, "scenario": "clean", "method": m,
                                            "pm25_corrected": preds_c[m].to_numpy()}))
log("concealment done")
cdf = pd.DataFrame(conceal)
summ = {}
for (name, on), g in cdf.groupby(["drift", "onset"]):
    summ[f"{name} from {on}"] = {
        "sensors": len(g), "raw_injected_excess_pct": float(g.raw_injected_excess_median_pct.median()),
        **{f"{m}_visible_excess_pct": float(g[f"{m}_visible_excess_median_pct"].median()) for m in ("raw", "fixed14d", "rolling7d", "kalman")},
        **{f"{m}_bias_change_vs_cpcb": round(float((g[f"{m}_bias_vs_cpcb_drifted"] - g[f"{m}_bias_vs_cpcb_clean"]).median()), 2) for m in ("rolling7d", "kalman", "fixed14d")},
        **{f"detected_{k}": f"{int(g[f'ttd_days_{k}'].notna().sum())}/{len(g)}" for k in ("rolling_gain_monitor", "kalman_gain_monitor", "residual_drift_detector", "residual_bias_detector")},
        **{f"median_ttd_days_{k}": (float(g[f'ttd_days_{k}'].dropna().median()) if g[f'ttd_days_{k}'].notna().any() else None) for k in ("rolling_gain_monitor", "kalman_gain_monitor", "residual_drift_detector")},
    }
# gain-monitor sensitivity: detection vs clean alarm rate over a threshold sweep (same trajectories as above)
sweep = {}
for label, G0, keyname in (("rolling", GR, "rolling_log_gain_change_net_regional"), ("kalman", GK, "kalman_log_gain_change_net_regional")):
    _, ch0 = D.parameter_trajectory_monitor(G0, thr=9, **MON)
    v0 = ch0.abs().stack()
    for thr in (0.2, 0.3, 0.5, 0.76, 0.94):
        det = []
        for row in conceal:
            ser = pd.Series(evidence[f"{row['sensor']}|{row['drift']}|{row['onset']}"][keyname])
            ser = ser[ser.index >= row["onset"]]
            det.append(bool((ser.abs() > thr).any()))
        sweep[f"{label}|thr={thr}"] = {"clean_sensor_day_alarm_rate": round(float((v0 > thr).mean()), 3), "drift_scenarios_detected": f"{sum(det)}/{len(det)}"}
# clean-calibration accuracy (same evaluation population for all methods)
acc = {}
ev_start = pd.Timestamp("2026-10-28", tz="UTC")
for m in ("raw", "fixed14d", "rolling7d", "kalman"):
    errs = []
    for s in PAIRED:
        p_, y = cal_clean[s]
        common = pd.concat([cal_clean[s][0][k] for k in ("raw", "fixed14d", "rolling7d", "kalman")] + [y], axis=1).dropna().index
        common = common[common >= ev_start]
        errs.append((p_[m] - y).loc[common])
    e = pd.concat(errs)
    acc[m] = {"n": int(len(e)), "mae": round(float(e.abs().mean()), 2), "bias": round(float(e.mean()), 2)}

# ------------------------------------------------------------------------------------------- 7. outputs
ds = [{"id": "G2_sensor_hour.parquet", "sha256": cd.sha_from_sums("G2_sensor_hour.parquet"),
       "sha256_verified": cd.file_sha(cd.G2) == cd.sha_from_sums("G2_sensor_hour.parquet")}]
code_hash = hashlib.sha256(b"".join(open(os.path.join(HERE, f), "rb").read() for f in ("detectors.py", "c6_data.py", "run_c6.py"))).hexdigest()
results = {
    "experiment": "C6 sensor health and fault detection (independent of adaptive calibration)",
    "question": "Can small explainable detectors find injected sensor faults at useful false-alarm rates, and can adaptive calibration conceal a developing fault?",
    "hypothesis": "Raw-vs-consensus residuals and calibration-parameter trajectories expose faults that adaptive calibration absorbs.",
    "dataset": ds, "seed": SEED, "detector_version": D.VERSION, "code_sha256": code_hash,
    "score_semantics": "All scores are deviation statistics in detector units; NONE is a probability of fault (uncalibrated).",
    "clean_sensors": CLEAN, "clean_sensor_rule": "suspect+reject <8% of PM2.5 hours, no pm25:frozen / pm25:out_of_range QA flag, >=700 h",
    "evaluation_population": {"unit": "clean sensor x UTC day with >=12 observed hours", "rows": len(pop_ids), "hash": cd.pop_hash(pop_ids),
                              "tuning_days": "2026-08-01..2026-09-30", "holdout_days": "2026-10-01..2026-11-30"},
    "tuning_rule": f"smallest threshold whose clean sensor-day alarm rate in Aug-Sep <= {TARGET_RATE}", "tuned": TUNED,
    "params": PARAMS, "baseline_alarm_rates": baseline, "injection": inj_results, "special": special,
    "real_data": real,
    "calibration_concealment": {"paired_sensors_le_2_5km": PAIRED, "monitor_params": MON,
                                "monitor_threshold_rolling": thr_roll, "monitor_threshold_kalman": thr_kal,
                                "summary": summ, "gain_monitor_threshold_sweep": sweep, "per_sensor": conceal, "clean_calibration_accuracy_vs_cpcb_from_2026-10-28": acc},
}
json.dump(results, open(os.path.join(OUT, "c6_results.json"), "w"), indent=1, default=str)
json.dump(all_events, open(os.path.join(OUT, "c6_injected_events.json"), "w"), indent=0, default=str)
json.dump(evidence, open(os.path.join(OUT, "c6_degradation_evidence.json"), "w"), default=str)
pd.concat(corrected_rows).to_parquet(os.path.join(OUT, "c6_corrected_concentration.parquet"), index=False)

common_cfg = {"dataset_refs": [{"id": d["id"], "sha256": d["sha256"]} for d in ds], "code_version": f"{D.VERSION}+sha256:{code_hash[:16]}",
              "seed": SEED}
det_cfg = {"name": "c6_detectors", "task_type": "anomaly_detection", "objective": "sensor_fault_detection",
           "estimand": "per (sensor, UTC day): does the detector alarm; scored against synthetic injected faults (recall, precision, time-to-detection) and against unmodified clean sensor-days (alarm rate)",
           "truth_set": "synthetic fault injection on an in-memory copy of G2 (c6_injected_events.json); no physical truth",
           "split": {"threshold_tuning": "unmodified clean sensors 2026-08-01..09-30", "holdout_alarm_rate": "2026-10-01..11-30",
                     "injection": "onsets 2026-08-22..11-30, 2 replicates x 10 sensors per fault x magnitude"},
           "exclusion_policy": "sensors with QA pm25:frozen/out_of_range flags or >=8% suspect+reject excluded from injection/evaluation; Atmos and CPCB not scored; consensus = leave-self-out median of QA-ok same-network low-cost peers (CPCB never used)",
           "models": [f"{k}@{D.VERSION}" for k in SENSOR_DETECTORS] + [f"common_mode@{D.VERSION}", f"parameter_trajectory_monitor@{D.VERSION}"],
           "availability": "causal: alarm at hour t uses data <= t (daily detectors at 23:00 UTC); ERA5 env-channel check is retrospective (~5 d late)",
           "group_by": ["fault_type", "magnitude", "network"], "params": PARAMS,
           "score_semantics": results["score_semantics"], "evaluation_population": results["evaluation_population"], **common_cfg}
json.dump(det_cfg, open(os.path.join(OUT, "c6_detectors_config.json"), "w"), indent=1, default=str)

# regression Model Lab files for the clean calibration comparison (scorer-reproducible)
truth, predsl = [], []
for s in PAIRED:
    p_, y = cal_clean[s]
    common = pd.concat([p_[k] for k in ("raw", "fixed14d", "rolling7d", "kalman")] + [y], axis=1).dropna().index
    common = common[common >= ev_start]
    for t in common:
        rid = f"{s}|{t.isoformat()}"
        truth.append({"row_id": rid, "y_true": float(y[t]), "station": meta.loc[s, "ref"], "sensor": s})
        for m in ("raw", "fixed14d", "rolling7d", "kalman"):
            predsl.append({"row_id": rid, "model": m, "y_pred": round(float(p_[m][t]), 3)})
with open(os.path.join(OUT, "c6_calibration_truth.ndjson"), "w") as f:
    f.writelines(json.dumps(r) + "\n" for r in truth)
with open(os.path.join(OUT, "c6_calibration_predictions.ndjson"), "w") as f:
    f.writelines(json.dumps(r) + "\n" for r in predsl)
cal_cfg = {"name": "c6_calibration", "task_type": "regression", "objective": "sensor_calibration",
           "estimand": "hourly CPCB PM2.5 (ug/m3) at the nearest CAAQMS station, from a paired Aurassure sensor <=2.5 km",
           "truth_set": "CPCB CAAQMS hourly PM2.5, QA-ok (physical accuracy; never pooled with low-cost agreement)",
           "split": "rolling-origin: rolling7d refits daily on the previous 7 days; kalman predicts with the prior state then updates; fixed14d fitted on 2026-10-07..10-20; scored 2026-10-28..11-30",
           "exclusion_policy": "QA-ok hours only for sensor and CPCB; common population = hours where all four models predict",
           "models": ["raw", "fixed14d", "rolling7d", "kalman"], "availability": "CPCB hourly assumed available with < 1 h latency for the online updates",
           "group_by": ["station", "sensor"], **common_cfg}
json.dump(cal_cfg, open(os.path.join(OUT, "c6_calibration_config.json"), "w"), indent=1, default=str)
log("done; outputs written")
