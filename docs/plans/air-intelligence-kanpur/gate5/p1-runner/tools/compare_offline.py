"""Replay (prospective, as-stored) vs the Gate 5 offline references, Nov 2026, by model and station."""
import json, sys
rep = json.load(open(sys.argv[1]))
OFF = {  # gate5/eligibility/*_scored.json, common populations 1,434 (spatial) / 1,602 (robust)
    "M1": ("reference_only_idw|ref (same-hour CPCB)", 28.93, {"fti_kidwai_nagar": 29.17, "nehru_nagar": 31.61, "nsi_kalyanpur": 20.64}),
    "M6": ("all_anchors_pooled_median|regional_lc_cal", 37.09, {"fti_kidwai_nagar": 34.78, "nehru_nagar": 32.62, "nsi_kalyanpur": 56.00}),
    "M6+res": ("all_anchors_pooled_median|regional_plus_residual", 34.91, {"fti_kidwai_nagar": 30.07, "nehru_nagar": 32.55, "nsi_kalyanpur": 54.70}),
    "M7": ("eligibility_gain_only|regional_lc_cal (v1.0 gate)", 28.76, {"fti_kidwai_nagar": 28.08, "nehru_nagar": 33.34, "nsi_kalyanpur": 17.57}),
    "M8": ("reliability_weighted|regional_plus_residual (robust, 1,602 rows)", 25.56, {"fti_kidwai_nagar": 21.45, "nehru_nagar": 33.60, "nsi_kalyanpur": 17.93}),
    "M8 (v1.0 gate)": ("eligibility_gain_only|regional_plus_residual", 26.65, {"fti_kidwai_nagar": 24.13, "nehru_nagar": 32.70, "nsi_kalyanpur": 16.34}),
}
M = rep["metrics"]["models"]
print(f"population: {rep['population']}")
print(f"{'model':5} {'n':>5} {'MAE':>6} {'bias':>6} {'RMSE':>6} {'R2':>6} {'cov80':>6}  by station (fti/nehru/nsi)")
for m, v in M.items():
    c = v["common"]; bs = v.get("by_group", {}).get("station", {})
    print(f"{m:5} {c['n']:5} {c['mae']:6.1f} {c['bias']:6.1f} {c['rmse']:6.1f} {c['r2'] if c['r2'] is not None else float('nan'):6.2f} {c.get('interval_coverage', '-')!s:>6}  " +
          " / ".join(f"{bs[s]['mae']:.1f}" for s in ("fti_kidwai_nagar", "nehru_nagar", "nsi_kalyanpur") if s in bs))
print("\noffline references (Gate 5 eligibility, Nov, retrospective):")
for k, (nm, mae, st) in OFF.items():
    print(f"  {k:15} {mae:6.2f}  {' / '.join(f'{st[s]:.1f}' for s in ('fti_kidwai_nagar', 'nehru_nagar', 'nsi_kalyanpur'))}   {nm}")
print("\ndiagnostic:", rep["diagnostics_retrospective"])
print("acceptance:", {k: v["pass"] for k, v in rep["acceptance"].items()})
print(json.dumps(rep["acceptance"], indent=0)[:1500])
print("stability:", rep["stability"])
print("bootstrap:", rep["bootstrap_week_95ci_mae_diff"])
print("faults:", json.dumps(rep.get("fault_injection_contamination_robustness"), indent=0)[:2500])
