"""Gate 5 -- summarise h2 drift runs into tables (h2_drift_summary.json)."""
import json, os
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
d = pd.read_csv(os.path.join(HERE, "h2_drift_per_target.csv")); u = pd.read_csv(os.path.join(HERE, "h2_drift_unchanged.csv"))
setup = json.load(open(os.path.join(HERE, "h2_drift_setup.json")))
p = d[d.paired]


def det(s):
    return round(float(s.notna().mean()), 3)


def med(s):
    s = s.dropna(); return round(float(s.median()), 1) if len(s) else None


def table(df, by, cols):
    out = {}
    for k, g in df.groupby(by):
        key = "|".join(str(x) for x in (k if isinstance(k, tuple) else (k,)))
        out[key] = {"n_targets": int(len(g))}
        for c in cols:
            if c in g:
                out[key][f"det_{c}"] = det(g[c]); out[key][f"median_latency_d_{c}"] = med(g[c])
    return out


A = ["ttd_a", "ttd_a_attr"]; ALL = ["ttd_a", "ttd_a_attr", "ttd_b", "ttd_b_attr", "ttd_c", "ttd_c_attr", "ttd_d", "ttd_d_attr"]
S = {
    "setup": setup,
    "a_all_targets_by_rate": table(d, ["rate_pct_day"], A),
    "a_by_prevalence_rate": table(d, ["prevalence", "rate_pct_day"], A),
    "a_by_onset_kind_shape": table(d, ["onset", "kind", "shape"], A),
    "a_by_onset_rate": table(d, ["onset", "rate_pct_day"], A),
    "paired_targets_by_rate": table(p, ["rate_pct_day"], ALL),
    "paired_by_prevalence_rate": table(p, ["prevalence", "rate_pct_day"], ALL),
    "paired_by_onset_rate": table(p, ["onset", "rate_pct_day"], ALL),
    "paired_by_kind_shape": table(p, ["kind", "shape"], ALL),
    "lag0_sensitivity_1sensor_mult_linear": table(p[(p.prevalence == "1_sensor") & (p.kind == "multiplicative") & (p["shape"] == "linear")], ["rate_pct_day"],
                                                   ["ttd_b", "ttd_b_attr", "ttd_b_lag0", "ttd_b_lag0_attr", "ttd_c", "ttd_c_attr", "ttd_c_lag0", "ttd_c_lag0_attr"]),
    "unchanged_sensor_alarm_rates": {
        "by_prevalence": {k: {c: round(float(g[c].mean()), 4) for c in ("a_rate", "a_rate_unmodified", "b_rate", "b_rate_unmodified", "c_rate", "c_rate_unmodified", "d_rate_paired", "d_rate_paired_unmodified")}
                          for k, g in u.groupby("prevalence")},
        "a_by_prevalence_rate": {f"{k[0]}|{k[1]}": round(float(g.a_rate.mean()), 4) for k, g in u.groupby(["prevalence", "rate_pct_day"])},
        "a_unmodified_by_onset": {k: round(float(g.a_rate_unmodified.mean()), 4) for k, g in u.groupby("onset")}},
    "concealment_paired_targets": {}}
for k, g in p.groupby(["onset", "kind", "rate_pct_day"]):
    S["concealment_paired_targets"]["|".join(map(str, k))] = {
        "n": int(len(g)),
        **{c: med(g[c]) for c in ("injected_excess_pct", "visible_kalman_pct", "visible_rolling7d_pct", "injected_excess_last7d_pct",
                                  "visible_kalman_last7d_pct", "visible_rolling7d_last7d_pct", "bias_change_vs_cpcb_kalman_ugm3", "bias_change_vs_cpcb_rolling7d_ugm3")}}
# absorbed share (multiplicative, all onsets/rates): 1 - visible/injected
m = p[(p.kind == "multiplicative") & (p.injected_excess_pct > 1)]
S["absorbed_share_multiplicative"] = {"kalman": round(float((1 - m.visible_kalman_pct / m.injected_excess_pct).median()), 3),
                                      "rolling7d": round(float((1 - m.visible_rolling7d_pct / m.injected_excess_pct).median()), 3),
                                      "kalman_last7d": round(float((1 - m.visible_kalman_last7d_pct / m.injected_excess_last7d_pct).median()), 3),
                                      "rolling7d_last7d": round(float((1 - m.visible_rolling7d_last7d_pct / m.injected_excess_last7d_pct).median()), 3)}
# chance-level detection from unmodified alarm rates (per sensor-day rate p over the window)
for on, nd in (("2026-10-15", 47), ("2026-11-08", 23)):
    pa = float(u[u.onset == on].a_rate_unmodified.mean())
    S.setdefault("chance_detection_a", {})[on] = {"unmodified_sensor_day_rate": round(pa, 4), "window_days": nd, "chance_any_alarm": round(1 - (1 - pa) ** nd, 3)}
json.dump(S, open(os.path.join(HERE, "h2_drift_summary.json"), "w"), indent=1)
print(json.dumps({k: S[k] for k in ("a_all_targets_by_rate", "paired_targets_by_rate", "absorbed_share_multiplicative", "chance_detection_a", "lag0_sensitivity_1sensor_mult_linear")}, indent=0))
print(json.dumps(S["unchanged_sensor_alarm_rates"], indent=0))
print(json.dumps(S["a_by_prevalence_rate"]))
print(json.dumps(S["a_by_onset_kind_shape"]))
print(json.dumps(S["paired_by_prevalence_rate"]))
