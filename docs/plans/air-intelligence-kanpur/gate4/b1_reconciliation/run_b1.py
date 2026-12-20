"""B1 — Final historical reconciliation (Gate 4): original registry (pre-recovery), recovered registry (post),
research workbook (iDSS port-4001 snapshot export), expected sensor inventory.
Three measures, kept separate:
  ingestion completeness  = registry rows / rows the live source returns           (did WE ingest what the source has?)
  source completeness     = rows any upstream source holds / expected sensor-hours (does the SOURCE have it?)
  analytical completeness = QA-usable rows / expected, and task-specific sufficiency (is there ENOUGH for a task?)
Expected = every hour between a sensor's first and last observation in any source (inventory window; conservative:
a sensor that stops reporting for good is not "expected" after its last reading — those are listed separately).
Research hours are aligned to registry hours APPROXIMATELY (IST clock hour [h:30,h+1:30) UTC ↔ UTC hour [h,h+1))."""
import json
import numpy as np, pandas as pd

SNAP = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v2-post-recovery-20261220"; PRE = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-out2"
OUT = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/gate4/b1_reconciliation"
C = pd.read_parquet(f"{SNAP}/completeness_sensor_hour.parquet")            # post-recovery registry vs research, sensor × hour
pre = pd.read_parquet(f"{PRE}/G2_sensor_hour.parquet", columns=["sensor_id", "hour_utc", "y_pm25"]); pre = pre[pre.y_pm25.notna()]   # same basis as the matrix: PM2.5 present
post = pd.read_parquet(f"{SNAP}/G2_sensor_hour.parquet", columns=["sensor_id", "hour_utc", "qa_pm25", "y_pm25"]); post = post[post.y_pm25.notna()]
for d in (pre, post): d["sid"] = d.sensor_id.str.replace("idss-", "", regex=False).str.lower()
C = C.merge(pre.assign(in_pre=True)[["sid", "hour_utc", "in_pre"]].rename(columns={"hour_utc": "hour"}), on=["sid", "hour"], how="left")
C = C.merge(post[["sid", "hour_utc", "qa_pm25"]].rename(columns={"hour_utc": "hour"}), on=["sid", "hour"], how="left")
C["in_pre"] = C.in_pre.fillna(False).astype(bool); C["in_registry"] = C.qa_pm25.notna(); C["any"] = C.in_registry | C.in_research
C["month"] = C.hour.dt.strftime("%Y-%m")
span = C[C["any"]].groupby("sid").hour.agg(["min", "max"])
C = C.join(span, on="sid"); C["expected"] = (C.hour >= C["min"]) & (C.hour <= C["max"])
C["qa_ok"] = C.qa_pm25.eq("ok")
# reason for each research-only hour
C = C.sort_values(["sid", "hour"]); reg = C.in_registry.values
adj = C.groupby("sid").in_registry.transform(lambda s: s.shift(1, fill_value=False) | s.shift(-1, fill_value=False)).values
cond = [C.network.eq("not_in_registry"),
        C.network.eq("airveda") & (C.hour >= pd.Timestamp("2026-10-26", tz="UTC")),
        adj]
C["reason_research_only"] = np.where(C.status.eq("research_only"), np.select(cond, ["unplaced sensor: not listed by /sensors, driver cannot place it (needs air.sensor_reading 0.4.0 / location history)",
                                                                                       "upstream: live API has no Airveda PM after ~26 Oct; only the 4001 snapshot holds it",
                                                                                       "window offset: registry has the neighbouring UTC hour (IST half-hour alignment / sparse sub-hourly samples)"],
                                                                                "absent from live API (retried during recovery; no gap left) — snapshot-only"), "")
C["reason_registry_only"] = np.where(C.status.eq("registry_only"), np.where(adj & False, "", np.where(C.groupby("sid").in_research.transform(lambda s: s.shift(1, fill_value=False) | s.shift(-1, fill_value=False)).values,
                                                                                                         "window offset (research has the neighbouring hour)", "absent from research export")), "")


def table(g):
    E = int(g.expected.sum()); pre_n = int((g.in_pre & g.expected).sum()); post_n = int((g.in_registry & g.expected).sum()); res = int((g.in_research & g.expected).sum())
    uni = int((g["any"] & g.expected).sum()); ok = int((g.qa_ok & g.expected).sum())
    f = lambda a, b: round(a / b, 3) if b else None
    return pd.Series({"expected": E, "registry_pre": pre_n, "registry_post": post_n, "research": res, "union": uni, "qa_ok": ok,
                      "ingestion_pre(pre/post)": f(pre_n, post_n), "ingestion_post": 1.0 if post_n else None,
                      "source_live_api(post/expected)": f(post_n, E), "source_any_upstream(union/expected)": f(uni, E),
                      "analytical_qa_ok(/expected)": f(ok, E), "research_only": int((g.status.eq("research_only") & g.expected).sum()),
                      "registry_only": int((g.status.eq("registry_only") & g.expected).sum())})


NM = C.groupby(["network", "month"]).apply(table)
N = C.groupby("network").apply(table)
reasons = C[C.status.eq("research_only")].groupby(["network", "reason_research_only"]).size().rename("hours").reset_index()
reasons_reg = C[C.status.eq("registry_only")].groupby(["network", "reason_registry_only"]).size().rename("hours").reset_index()
bys = C[C.status.eq("research_only")].groupby(["network", "sid", "reason_research_only"]).agg(hours=("hour", "size"), first=("hour", "min"), last=("hour", "max")).reset_index().sort_values("hours", ascending=False)
bys.to_csv(f"{OUT}/b1_research_only_by_sensor.csv", index=False)
# sensors that stopped: last observation (any source) > 7 days before the end
stopped = span[span["max"] < pd.Timestamp("2026-11-23", tz="UTC")].join(C.groupby("sid").network.first()).reset_index().sort_values("max")
# analytical sufficiency examples
okh = post[post.qa_pm25.eq("ok")].copy(); okh["net"] = okh.sensor_id.map(lambda s: None)
G2n = pd.read_parquet(f"{SNAP}/G2_sensor_hour.parquet", columns=["sensor_id", "hour_utc", "qa_pm25", "sen_network", "sen_nearest_ref_km"])
lc = G2n[G2n.qa_pm25.eq("ok") & G2n.sen_network.isin(["airveda", "aurassure"])]
per_hour = lc.groupby("hour_utc").sensor_id.nunique().reindex(pd.date_range("2026-08-01", "2026-11-30 23:00", freq="h", tz="UTC"), fill_value=0)
cp = G2n[G2n.qa_pm25.eq("ok") & G2n.sen_network.eq("caaqms")].groupby("hour_utc").sensor_id.nunique()
pairs = lc[lc.sen_nearest_ref_km < 2.0].groupby(["hour_utc"]).sensor_id.nunique()
suff = {"city_map_hours_with_>=30_qa_ok_lowcost_sensors": {m: round(float((g >= 30).mean()), 3) for m, g in per_hour.groupby(per_hour.index.strftime("%Y-%m"))},
        "regional_eval_hours_with_>=2_cpcb_stations": {m: round(float((cp.reindex(per_hour.index, fill_value=0)[per_hour.index.strftime("%Y-%m") == m] >= 2).mean()), 3) for m in ["2026-10", "2026-11"]},
        "calibration_hours_with_>=1_paired_sensor_and_cpcb": {m: round(float(((pairs.reindex(per_hour.index, fill_value=0) >= 1) & (cp.reindex(per_hour.index, fill_value=0) >= 1))[per_hour.index.strftime("%Y-%m") == m].mean()), 3) for m in ["2026-10", "2026-11"]},
        "note": "Airveda calibration in November is possible only with the research export (separate source)."}
R = {"by_network": N.reset_index().to_dict("records"), "by_network_month": NM.reset_index().to_dict("records"),
     "research_only_reasons": reasons.to_dict("records"), "registry_only_reasons": reasons_reg.to_dict("records"),
     "stopped_sensors(last obs before 23 Nov)": [{"sid": r.sid, "network": r.network, "last": str(r["max"])} for _, r in stopped.iterrows()],
     "analytical_sufficiency": suff,
     "definitions": __doc__}
json.dump(R, open(f"{OUT}/b1_results.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250)
print(N.to_string()); print(NM.to_string()); print(reasons.to_string()); print(reasons_reg.to_string())
print("stopped:", len(stopped), stopped.groupby("network").size().to_dict()); print(json.dumps(suff, indent=0))
print(bys.head(12).to_string())
