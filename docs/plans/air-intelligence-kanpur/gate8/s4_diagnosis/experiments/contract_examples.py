"""Builds example air.diagnosis records (city-day, sensor-day) from the E2 labels using the proposed air-diagnosis 0.2
mapping, and validates them against the air.diagnosis 0.1.0 JSON schema in the air-intelligence-0.2 tenant manifest
(read-only). Nothing is filed or sent anywhere. Writes contract_example_records.json."""
import json, os, hashlib
import numpy as np, pandas as pd, jsonschema
import s4lib as L
H = L.HERE; IST = "Asia/Kolkata"
MAN = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/platform-spec/operator/legacy-staging/tenant-bootstrap/manifests/air-intelligence-0.2.json"
schema = [s for s in json.load(open(MAN))["schemas"] if s["schema_id"] == "air.diagnosis"][0]["definition"]
city = pd.read_csv(os.path.join(H, "e2_city_hour_labels.csv"), index_col=0); city.index = pd.to_datetime(city.index, utc=True)
SH = pd.read_csv(os.path.join(H, "e2_sensor_hour_labels.csv.gz"), parse_dates=["hour_utc"])
code = hashlib.sha256(open(os.path.join(H, "s4lib.py"), "rb").read()).hexdigest()[:12]
sha = L.sha256s(); RANK = {"strong": 3, "moderate": 2, "weak": 1, "not_supported": 0}; INV = {v: k for k, v in RANK.items()}
GAPS = ["traffic counts", "industrial consents / stack emissions", "construction permits", "waste-burning reports", "emission inventory", "measured wind / mixing height"]
SRC_TYPES = "traffic, industry, construction_or_road_dust and waste_burning are not emitted: no activity data exist for Kanpur"


def agg_strength(s):
    """category strength over a day = strength reached in at least 25% of the elevated hours (else weak if any support)."""
    r = s.map(RANK); 
    for lvl in (3, 2):
        if (r >= lvl).mean() >= 0.25: return INV[lvl]
    return "weak" if (r >= 1).any() else "not_supported"


def prov(inputs):
    return {"component": "air-diagnosis@0.2.0-rc (research)", "method_version": "evidence-rules 0.2-b", "code_sha256_12": code,
            "inputs": [{"file": f, "sha256": sha[f]} for f in inputs], "config": "s4_config.json", "frozen_coefficients": "e2_results.json#frozen_coefficients"}


def city_day(day, start=None, end=None, suffix=""):
    d0 = pd.Timestamp(start or day, tz=IST); d1 = pd.Timestamp(end, tz=IST) if end else d0 + pd.Timedelta(days=1)
    c = city[(city.index >= d0) & (city.index < d1)]; ce = c[c.elevated == True]
    hyp = []
    def ev(name, val, unit="log anomaly vs trailing 14-day same-hour median"): return {"evidence": name, "value": None if pd.isna(val) else round(float(val), 3), "unit": unit}
    hyp.append({"category": "regional_transport", "strength": agg_strength(ce.s_regional), "scale": "regional",
                "supporting": [ev("cams_anomaly_ventilation_adjusted_max", ce.dR_adj.max()), ev("background_p10_anomaly_median", ce.dB.median())],
                "contradicting": ([ev("hours_cams_not_raised_or_background_flat", int(((ce.dR_adj <= 0) | (ce.dB < 0.1)).sum()), "hours")] if len(ce) else []),
                "evidence_gaps": ["upwind reference stations (Lucknow, Unnao) not available; CAMS ~40 km includes Kanpur's own emissions"]})
    hyp.append({"category": "meteorological_accumulation", "strength": agg_strength(ce.s_accumulation), "scale": "city",
                "supporting": [ev("ventilation_anomaly_min", ce.dV.min(), "log anomaly of ERA5 PBLH x interpolated wind")],
                "contradicting": [ev("hours_ventilation_normal_or_better", int((ce.dV >= 0).sum()), "hours")],
                "evidence_gaps": ["ERA5 PBLH is 31 km and ~5 days late; wind is an iDSS interpolation"]})
    hyp.append({"category": "fire", "strength": agg_strength(ce.s_fire), "scale": "regional", "qualifier_of": "regional_transport",
                "supporting": [ev("upwind_fire_index_max", ce.fire_up.max(), "FIRMS upwind FRP index")], "contradicting": [],
                "evidence_gaps": ["no smoke tracer (speciation, levoglucosan / K+)"]})
    hyp.append({"category": "sensor_artefact", "strength": agg_strength(ce.s_measurement.where(ce.elevation_doubtful == True, "not_supported")), "scale": "network",
                "supporting": [ev("lowcost_minus_cpcb_anomaly_max", (ce.dC - ce.dCp).abs().max()), ev("amplitude_mismatch_hours", int(ce.amplitude_mismatch.sum()), "hours")],
                "contradicting": [ev("hours_cpcb_confirms_elevation", int((ce.dCp >= 0.125).sum()), "hours")], "evidence_gaps": ["iDSS processing change log (request 1.3)"]})
    hyp.append({"category": "unknown", "strength": agg_strength(ce.s_unexplained), "scale": "city", "subcategory": "city_scale_unexplained",
                "supporting": [ev("unexplained_after_upper_responses_max", ce.unexpl.max()), ev("breadth_median", ce.breadth.median(), "share of sensors above own baseline")],
                "contradicting": [], "evidence_gaps": GAPS + [SRC_TYPES]})
    hyp.sort(key=lambda h: -RANK[h["strength"]])
    return {"id": f"ds:kmc:air/diagnosis/city-{day}{suffix}", "schema": "air.diagnosis", "tenant": "kmc", "subject": {"kind": "city", "ref": "ds:kmc:space/aoi/kanpur-core"},
            "window_start": d0.tz_convert("UTC").isoformat(), "window_end": d1.tz_convert("UTC").isoformat(), "hypotheses": hyp,
            "method_version": "evidence-rules 0.2-b", "evidence_class": "inferred", "observed_at": "2026-12-21T00:00:00+00:00",
            "prov": dict(prov(["G2_sensor_hour.parquet", "G1_context.parquet", "sensors.parquet"]), elevated_hours=int(len(ce)), hours=int(len(c)))}


def sensor_day(sensor, day):
    d0 = pd.Timestamp(day, tz=IST); d1 = d0 + pd.Timedelta(days=1)
    s = SH[(SH.sensor_id == sensor) & (SH.hour_utc >= d0) & (SH.hour_utc < d1)]
    n = len(s); share = s.primary.value_counts(normalize=True)
    st = lambda k: "strong" if share.get(k, 0) >= 0.6 else "moderate" if share.get(k, 0) >= 0.3 else "weak" if share.get(k, 0) > 0 else "not_supported"
    arts = s.artefact_evidence.dropna().str.split("|").explode().value_counts().to_dict()
    hyp = [{"category": "unknown", "subcategory": "neighbourhood_emission", "scale": "neighbourhood", "strength": st("neighbourhood_emission"),
            "supporting": [{"evidence": "hours_shared_by_>=2_neighbours_within_3km", "value": int((s.primary == "neighbourhood_emission").sum()), "unit": "hours"},
                           {"evidence": "cross_vendor_confirmed_hours", "value": int((s.neighbourhood == 3).sum()), "unit": "hours"}],
            "contradicting": [], "evidence_gaps": [SRC_TYPES]},
           {"category": "unknown", "subcategory": "local_source", "scale": "local", "strength": st("local_source"),
            "supporting": [{"evidence": "hours_not_seen_by_neighbours", "value": int((s.primary == "local_source").sum()), "unit": "hours"},
                           {"evidence": "wind_sector_cpf_ratio_max", "value": None if s.cpf_now.isna().all() else round(float(s.cpf_now.max()), 2), "unit": "ratio (interpolated wind)"}],
            "contradicting": [], "evidence_gaps": ["persistent offset vs local source needs co-location (F1/F2)", SRC_TYPES]},
           {"category": "sensor_artefact", "scale": "instrument", "strength": st("sensor_artefact"),
            "supporting": [{"evidence": k, "value": int(v), "unit": "hours"} for k, v in arts.items()], "contradicting": [], "evidence_gaps": []},
           {"category": "unknown", "scale": "unresolved", "strength": st("unknown"),
            "supporting": [{"evidence": "hours_with_fewer_than_2_neighbours", "value": int((s.n_nb < 2).sum()), "unit": "hours"}], "contradicting": [], "evidence_gaps": GAPS}]
    hyp.sort(key=lambda h: -RANK[h["strength"]])
    return {"id": f"ds:kmc:air/diagnosis/sensor-{sensor.replace('idss-', '')}-{day}", "schema": "air.diagnosis", "tenant": "kmc",
            "subject": {"kind": "sensor", "ref": f"ds:kmc:air/sensor/{sensor}"}, "window_start": d0.tz_convert("UTC").isoformat(), "window_end": d1.tz_convert("UTC").isoformat(),
            "hypotheses": hyp, "method_version": "evidence-rules 0.2-b", "evidence_class": "inferred", "observed_at": "2026-12-21T00:00:00+00:00",
            "prov": dict(prov(["G2_sensor_hour.parquet", "sensors.parquet"]), diagnosed_hours=n)}


SH["day"] = SH.hour_utc.dt.tz_convert(IST).dt.date.astype(str)
top = SH[SH.primary == "neighbourhood_emission"].groupby(["sensor_id", "day"]).size().sort_values().index[-1]
loc = SH[SH.primary == "local_source"].groupby(["sensor_id", "day"]).size().sort_values().index[-1]
recs = [city_day("2026-11-08"), city_day("2026-11-08", "2026-11-08 19:00", "2026-11-09 03:00", "-episode-1900"), city_day("2026-10-24"), sensor_day(*top), sensor_day(*loc)]
val = []
for r in recs:
    errs = [e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(r)]
    val.append({"id": r["id"], "valid_against_air.diagnosis_0.1.0": not errs, "errors": errs[:5]})
json.dump({"validation": val, "records": recs}, open(os.path.join(H, "contract_example_records.json"), "w"), indent=1, default=str)
print(json.dumps(val, indent=1))
