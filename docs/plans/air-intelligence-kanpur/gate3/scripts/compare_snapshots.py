"""Compare two versioned snapshots (before vs after recovery): coverage, network composition, and every headline result.
Usage: python compare_snapshots.py <before dir> <after dir> <out json>"""
import json, sys
import pandas as pd

A, B, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
res = {}
for lab, d in (("before", A), ("after", B)):
    g = pd.read_parquet(f"{d}/G2_sensor_hour.parquet")
    g["month"] = g.hour_utc.dt.strftime("%Y-%m")
    res[lab] = {"rows": len(g), "qa_ok": int((g.qa_pm25 == "ok").sum()),
                "by_network_month": g.pivot_table(index="sen_network", columns="month", values="y_pm25", aggfunc="count", fill_value=0).to_dict(),
                "active_sensors_month": g.pivot_table(index="sen_network", columns="month", values="sensor_id", aggfunc="nunique", fill_value=0).to_dict(),
                "manifest_sha": json.load(open(f"{d}/manifest.json")).get("files", {}).get("G2_sensor_hour.parquet", {}).get("sha256")}
    a = json.load(open(f"{d}/analyses.json")); c = json.load(open(f"{d}/calib_regional.json"))
    res[lab]["regional_monthly"] = a["A_regional"]["monthly_means"]
    res[lab]["cpcb_vs"] = a["A_regional"]["cpcb_vs"]
    res[lab]["fire_incremental"] = a["A_regional"]["fire_incremental_daily"]
    res[lab]["baselines_T1_nov"] = {m: v["mae"] for m, v in a["C_baselines"]["T1_lowcost_agreement_nov"]["common"].items()}
    res[lab]["baselines_T1_nov_common_rows"] = a["C_baselines"]["T1_lowcost_agreement_nov"]["common_population_rows"]
    res[lab]["baselines_T2_cpcb"] = {m: v["mae"] for m, v in a["C_baselines"]["T2_cpcb_reference_nov"]["common"].items()}
    res[lab]["regional_cpcb_chrono"] = {m: v["mae"] for m, v in c["regional"]["chronological_oct_to_nov"]["common"].items()}
    res[lab]["regional_cpcb_lso"] = {m: v["mae"] for m, v in c["regional"]["leave_station_out_oct_to_nov"]["common"].items()}
    try:
        dc = json.load(open(f"{d}/dyn_calib.json")); res[lab]["dyn_calib"] = {k: {m: x["mae"] for m, x in v.get("common", {}).items()} for k, v in dc.items()}
    except Exception:
        pass
json.dump(res, open(OUT, "w"), indent=1, default=str)
for k in ("rows", "qa_ok", "baselines_T1_nov_common_rows"):
    print(k, res["before"][k], "→", res["after"][k])
for k in ("baselines_T1_nov", "baselines_T2_cpcb", "regional_cpcb_chrono", "regional_cpcb_lso"):
    print(k); [print(f"   {m:26s} {res['before'][k].get(m)} → {res['after'][k].get(m)}") for m in res["after"][k]]
print("monthly means before:", res["before"]["regional_monthly"]); print("monthly means after: ", res["after"]["regional_monthly"])
