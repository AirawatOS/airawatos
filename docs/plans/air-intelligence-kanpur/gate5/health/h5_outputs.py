"""Gate 5 -- write Model Lab configs (task_type anomaly_detection) and the combined results JSON."""
import json, os
import pandas as pd
import h_common as H
import h_detectors as HD

HERE = H.HERE
S2 = json.load(open(os.path.join(HERE, "h2_drift_summary.json")))
R3 = json.load(open(os.path.join(HERE, "h3_aggregator_results.json")))
d = pd.read_csv(os.path.join(HERE, "h2_drift_per_target.csv"))
refs = H.dataset_refs(("G2_sensor_hour.parquet", "research_readings_ist.parquet", "qa_readings.parquet", "sensors.parquet"))
code = H.code_hash(["h_common.py", "h_detectors.py", "h2_drift.py", "h3_aggregator.py", "h4_summarise.py", "h5_outputs.py", "detectors.py", "c6_data.py"])
copies = {f: H.sha(os.path.join(HERE, f)) for f in ("detectors.py", "c6_data.py")}
orig = {f: H.sha(f"/Users/manishsv/.claude/jobs/8ad4875a/tmp/gate4/c6_sensor_health/{f}") for f in ("detectors.py", "c6_data.py")}
common = {"dataset_refs": [{"id": r["id"], "sha256": r["sha256"]} for r in refs], "code_version": f"{HD.VERSION}+c6-detectors-1.0.0+sha256:{code[:16]}",
          "seed": H.SEED, "score_semantics": "deviation statistics (log ratios, robust z, correlations, evidence = drop in squared z); NOT probabilities of fault, not calibrated"}
targets_pop = sorted(f"{r.prevalence}|{r.rep}|{r.onset}|{r.kind}|{r['shape']}|{r.rate_pct_day}|{r.sensor}" for _, r in d.iterrows())
cfg_drift = {
    "name": "g5_drift_detection", "task_type": "anomaly_detection", "objective": "sensor_drift_detection_and_calibration_concealment",
    "estimand": "per injected drifting sensor: detected or not between onset and 2026-11-30 and days to first alarm; attributable detection counts only alarms the unmodified data did not raise; per unchanged sensor-day: alarm rate; per paired sensor: drift visible after Kalman / rolling-7d calibration vs the no-fault counterfactual",
    "truth_set": "synthetic drift injected into an in-memory copy of G2 Aurassure PM2.5 (no physical truth); unchanged sensors = eligible Aurassure sensors not drifted in the run",
    "split": {"threshold_tuning": "(a) C6 thresholds (tuned Aug-Sep 2026); (b),(c) <=2 % sensor-day alarms on the 6 unmodified paired sensors 2026-10-07..11-30 (the only CPCB period: tuning and evaluation overlap)",
              "onsets": ["2026-10-15", "2026-11-08"], "window": "onset .. 2026-11-30"},
    "exclusion_policy": "Aurassure only (Airveda has no registry data after 2026-10-26); eligible = >=50 % QA-ok hours from 2026-10-01 and <15 % suspect/reject; paired = <=2.5 km from a CPCB station, <10 % suspect/reject, >=600 paired hours",
    "models": ["a:residual_drift@c6-detectors-1.0.0", f"b:kalman_gain_trajectory_monitor@{HD.VERSION}", f"c:reference_discrepancy_monitor@{HD.VERSION}", "d:any_of_a_b_c"],
    "grid": {"rate_pct_per_day": [0.25, 0.5, 1, 2, 4], "kind": ["multiplicative", "additive (% of the sensor's 14-day pre-onset median)"],
             "shape": ["linear", "accelerating (excess = r*d^2/14, equal to linear at day 14)"], "prevalence": {"1_sensor": "each of 6 paired sensors", "10pct": "5 sensors incl. 1 paired, 3 draws", "30pct": "16 sensors incl. 2 paired, 3 draws"}},
    "availability": "causal; (a) alarm at 23:00 UTC of the day; (b),(c) need the CPCB hour labelled t+1, so the day's alarm is available at 00:00 next day",
    "reference_alignment": "low-cost hour t <-> CPCB hour t+1 (lag 0 run as sensitivity for 1-sensor multiplicative linear)",
    "group_by": ["rate_pct_day", "kind", "shape", "onset", "prevalence", "paired"],
    "evaluation_population": {"injected_target_rows": len(targets_pop), "hash": H.day_hash(targets_pop)}, **common}
days_reg = [k for k in R3["real_events_registry"]["day_label_counts"]]
cfg_attr = {
    "name": "g5_aggregator_vendor_attribution", "task_type": "anomaly_detection", "objective": "attribute a level change to vendor / aggregator (iDSS) / reference / context / physical",
    "estimand": "per day: label of the best-explaining hypothesis (which streams shifted) from 3-day pair-step statistics; per injected scenario: any alarm within days 0-5 and correct first label",
    "truth_set": "synthetic multiplicative steps injected into in-memory stream copies (aggregator low-cost x1.3/x1.6, aggregator incl. CPCB, vendor Aurassure, physical all streams x1.6, none); 12 weekly onsets 2026-09-01..11-17 on the registry, 4 on the workbook (from 2026-10-27)",
    "split": "no tuning: thresholds fixed a priori (robust z>3, |step|>0.15 log); robust scale = trailing 42-day median |S| ending k days before",
    "exclusion_policy": "windows where the unmodified streams already alarm in days 0-5 are reported separately ('confounded'); Atmos registry corrected by -6 h (timing finding); workbook never pooled with registry",
    "models": [f"pair_step(k=3,fit=14d)+attribute_day@{HD.VERSION}", f"rolling_best_lag+timing_monitor_auto@{HD.VERSION}"],
    "availability": "causal; day d available 00:00 d+1 (CPCB t+1)", "group_by": ["variant", "scenario", "cpcb_present"], **common}
cfg_timing = {
    "name": "g5_timing_monitor", "task_type": "anomaly_detection", "objective": "timestamp-shift detection and vendor vs aggregator attribution",
    "estimand": "per pair and day: rolling 7-day best lag of hourly log-differences; alarm when it departs from the mode of days d-14..d-3 by >=1 h with corr gain >=0.05 for 2 days",
    "truth_set": "synthetic +1 h shifts (all low-cost, all incl. CPCB, Aurassure only) at 4 onsets; real data for false-alarm days",
    "split": "no tuning", "exclusion_policy": "pairs with <200 hours around onset not assessable",
    "models": [f"timing_monitor_auto@{HD.VERSION}"], "availability": "causal (needs CPCB t+3 for the lag scan)", "group_by": ["variant", "scenario", "pair"], **common}
for c in (cfg_drift, cfg_attr, cfg_timing):
    json.dump(c, open(os.path.join(HERE, f"{c['name']}_config.json"), "w"), indent=1)

res = {"experiment": "Gate 5 health: observation model, extended drift, aggregator/vendor anomalies",
       "questions": ["How do drift detectors behave across rate/shape/kind/onset/prevalence, and how much do adaptive calibrations hide?",
                     "Can we tell aggregator-wide (iDSS) from vendor-wide from physical changes, and what happened on 2026-10-26 and 2026-11-03?"],
       "dataset": refs, "seed": H.SEED, "code_sha256": code,
       "copied_from_gate4": {"files": copies, "originals": orig, "identical": copies == orig},
       "reference_alignment": "low-cost t <-> CPCB t+1 (lag 0 = sensitivity)",
       "score_semantics": common["score_semantics"],
       "drift": S2, "aggregator": {k: v for k, v in R3.items() if k != "injection_aggregator"},
       "aggregator_injection_summary": R3["injection_aggregator"]["summary"],
       "timestamp_shift_injection": R3["injection_aggregator"]["timestamp_shift"],
       "configs": [cfg_drift["name"], cfg_attr["name"], cfg_timing["name"]]}
json.dump(res, open(os.path.join(HERE, "health_results.json"), "w"), indent=1, default=str)
print("ok", refs, copies == orig)
