"""Generate the Gate 2 record-type manifests (for the domain owners' approval) from the governed definitions on staging.
Additive versions: every existing field kept with its type; new fields optional unless stated."""
import copy, json, sys
GOV = json.load(open(sys.argv[1])); OUTDIR = sys.argv[2]
ID = {"type": "string", "pattern": "^ds:[a-z0-9-]+:\\S+$"}
TS = {"type": "string", "format": "date-time"}
REF = {"type": "string"}
REFS = {"type": "array", "items": {"type": "string"}}
UNC = {"type": "object", "description": "uncertainty of the value", "properties": {"sd": {"type": "number"}, "p10": {"type": "number"}, "p90": {"type": "number"},
       "method": {"type": "string"}, "calibrated_on": {"type": "string", "description": "how the interval was checked (e.g. 'empirical coverage 0.78 on Nov 2026')"}}, "additionalProperties": False}
EVIDENCE_CLASS = {"type": "string", "enum": ["observed_raw", "observed_screened", "calibrated_concentration", "modelled_ambient_spatial", "modelled_ambient_regional",
                  "expected_sensor_response", "inferred", "independently_verified"],
                  "description": "what kind of value this is — raw/screened observations, calibrated concentration, independent spatial/regional estimate, expected sensor response, inferred explanation, or independently verified measurement"}
OBJECTIVE = {"type": "string", "enum": ["regional_pollution", "sensor_calibration", "spatial_pollution", "expected_sensor_response", "sensor_fault_detection", "pollution_diagnosis", "generic"]}
ESTIMAND = {"type": "string", "description": "the quantity estimated, e.g. ambient_pm25 (physical), network_consensus_pm25, sensor_response:<vendor|sensor>"}
TRUTH = {"type": "string", "description": "the truth set scored against — e.g. cpcb_reference, colocated_reference, lowcost_holdout. Never pooled."}
VALID = {"type": "object", "description": "the conditions the model/calibration was validated for; outside them it must not be applied",
         "properties": {"period": {"type": "array", "items": {"type": "string"}}, "concentration": {"type": "array", "items": {"type": "number"}},
                        "humidity_pct": {"type": "array", "items": {"type": "number"}}, "temperature_c": {"type": "array", "items": {"type": "number"}},
                        "sensors": REFS, "networks": REFS, "locations": REFS}, "additionalProperties": True}
QUAL = {"type": "object", "description": "quality indicators (flags, screening version, coverage)", "additionalProperties": True}


def extend(sid, newver, add, required_add=(), required_drop=(), note=""):
    d = copy.deepcopy(GOV[sid]["definition"]); d["properties"].update(add)
    d["required"] = [r for r in d.get("required", []) if r not in required_drop] + [r for r in required_add if r not in d.get("required", [])]
    d.setdefault("description", ""); d["description"] = (d["description"] + f" {newver}: {note}").strip()
    return {"schema_id": sid, "version": newver, "definition": d}


def new(sid, ver, kind, desc, props, required, layer="L2", sensitivity="internal"):
    p = {"id": ID, "schema": {"const": sid}, "tenant": {"type": "string"}}; p.update(props)
    return {"schema_id": sid, "version": ver, "sensitivity": sensitivity, "definition": {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": sid, "type": "object", "x-kind": kind, "x-layer": layer,
        "description": desc, "required": ["id", "schema"] + required, "additionalProperties": False, "properties": p}}


# ---------- intelligence (generic Model Lab) ----------
EXP = {"task_type": {"type": "string", "enum": ["chat_eval", "regression", "classification", "forecasting", "spatial_interpolation", "anomaly_detection", "ranking", "simulation"]},
       "objective": OBJECTIVE, "estimand": ESTIMAND, "truth_set": TRUTH,
       "availability": {"type": "string", "enum": ["retrospective", "operational_nowcast", "forecast"]},
       "dataset_refs": {"type": "array", "items": {"type": "object", "properties": {"id": REF, "sha256": {"type": "string"}}, "required": ["id", "sha256"]}},
       "feature_spec": {"type": "object", "additionalProperties": True}, "exclusion_policy": {"type": "string"},
       "split": {"type": "object", "additionalProperties": True}, "config": {"type": "object", "additionalProperties": True},
       "code_version": {"type": "string"}, "seed": {"type": "integer"}, "group_by": REFS, "ablation_baseline": {"type": "string"},
       "evaluation_population": {"type": "object", "additionalProperties": True}, "truth_file": REF, "predictions_file": REF,
       "fault_injection": {"type": "object", "description": "synthetic faults applied to a COPY of the data (never to source records)", "additionalProperties": True}}
intel = [
    extend("intelligence.eval_run", "0.3.0", EXP, required_drop=("suite",), note="generic experiments (Model Lab S1): task type, objective, estimand, truth set, immutable dataset refs, split, exclusion policy, code version, seed, availability. 'suite' stays for chat/vision evaluation; not required for other task types."),
    extend("intelligence.eval_result", "0.3.0", {"task_type": EXP["task_type"], "truth_set": TRUTH, "scored_by": {"type": "string"}},
           required_drop=("case_ref",), note="results of non-case experiments (regression etc.) have no case; case_ref stays required in practice for chat_eval."),
    new("intelligence.dataset", "0.1.0", "entity", "An immutable analytical dataset (content-addressed file in the file store) with its lineage — the generic successor of air.feature_matrix.",
        {"title": {"type": "string"}, "file_id": REF, "sha256": {"type": "string"}, "format": {"type": "string", "enum": ["parquet", "ndjson", "csv"]},
         "grain": {"type": "string", "description": "e.g. sensor_hour, cell_hour@res8, point_hour"}, "rows": {"type": "integer"}, "bytes": {"type": "integer"},
         "columns": {"type": "array", "items": {"type": "object", "additionalProperties": True}}, "feature_groups": {"type": "object", "additionalProperties": True},
         "time_range": {"type": "array", "items": TS}, "inputs": {"type": "array", "items": {"type": "object", "additionalProperties": True}, "description": "source record types, id ranges, counts, export hashes"},
         "transform": {"type": "object", "properties": {"component": REF, "version": {"type": "string"}, "code_sha256": {"type": "string"}, "config": {"type": "object", "additionalProperties": True}}},
         "quality": QUAL, "retention": {"type": "string", "enum": ["experiment", "model_artefact", "historical_output", "temporary"]}, "created_at": TS, "supersedes": REF},
        ["file_id", "sha256", "format", "grain", "inputs", "transform", "created_at"]),
    new("intelligence.model", "0.1.0", "entity", "A registered model — generic successor of air.model. States its OBJECTIVE and ESTIMAND: a model of low-cost sensor readings is never an ambient-pollution model.",
        {"title": {"type": "string"}, "objective": OBJECTIVE, "estimand": ESTIMAND, "family": {"type": "string"}, "engine": REF, "artefact_file": REF, "artefact_sha256": {"type": "string"},
         "training_datasets": {"type": "array", "items": {"type": "object", "properties": {"id": REF, "sha256": {"type": "string"}}}},
         "features": REFS, "hyperparameters": {"type": "object", "additionalProperties": True}, "validity": VALID,
         "evaluations": {"type": "array", "items": {"type": "object", "properties": {"eval_run": REF, "truth_set": TRUTH, "metrics": {"type": "object", "additionalProperties": True}}},
                         "description": "one entry per truth set — reference accuracy and low-cost agreement are separate entries"},
         "status": {"type": "string", "enum": ["research", "candidate", "approved", "retired"]}, "approved_by": REF, "approval_ref": REF,
         "created_at": TS, "supersedes": REF},
        ["objective", "estimand", "family", "engine", "training_datasets", "validity", "status", "created_at"]),
]
# ---------- air ----------
airq = extend("air.quality", "0.2.0", {
    "evidence_class": EVIDENCE_CLASS, "subject": {"type": "object", "description": "what the value is for: a cell or a sensor point", "properties": {"kind": {"type": "string", "enum": ["cell", "sensor", "ward", "city"]}, "ref": REF}},
    "model_ref": REF, "calibration_ref": REF, "calibration_period": {"type": "array", "items": TS}, "inputs_ref": REF, "uncertainty": UNC, "quality": QUAL,
    "native_resolution_km": {"type": "number"}, "obs_window_start": TS, "obs_window_end": TS, "valid_for_operations": {"type": "boolean", "description": "false for research and shadow values"}},
    required_add=("evidence_class",), note="evidence class (calibrated concentration / independent spatial or regional estimate), model and calibration references, calibration period, uncertainty, quality, observation window. Never overwrites a raw observation; ids include the hour.")
air = [airq,
    new("air.sensor", "0.1.0", "entity", "A physical air sensor or station and what is known about it (identity, network, reference grade, siting, calibration history). Reported values stay in air.sensor_reading.",
        {"sensor_id": {"type": "string"}, "network": {"type": "string"}, "vendor": {"type": "string"}, "model": {"type": "string"}, "firmware": {"type": "string"},
         "reference_grade": {"type": "boolean"}, "measurement_principle": {"type": "string"}, "location_history": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
         "inlet_height_m": {"type": "number"}, "colocation_group": {"type": "string"}, "installed_at": TS, "calibration_history": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
         "maintenance_history": {"type": "array", "items": {"type": "object", "additionalProperties": True}}, "metadata_source": {"type": "string"}, "verified": {"type": "boolean"}, "updated_at": TS},
        ["sensor_id", "network", "reference_grade", "metadata_source"]),
    new("air.sensor_assessment", "0.1.0", "measure", "One assurance finding about one sensor over one window: which detector, what evidence, how confident — written only when a detector fires. Includes the EXPECTED response the reading was compared with.",
        {"sensor_ref": REF, "window_start": TS, "window_end": TS, "detector": {"type": "string"}, "detector_version": {"type": "string"},
         "indicator": {"type": "string", "description": "e.g. frozen, drift, spatial_inconsistency, humidity_response, clipping, replay, common_mode"},
         "verdict": {"type": "string", "enum": ["suspected_sensor_fault", "genuine_local_pollution", "insufficient_evidence", "calibration_concern"]},
         "severity": {"type": "string", "enum": ["info", "low", "medium", "high"]}, "confidence": {"type": "number", "minimum": 0, "maximum": 1},
         "expected": {"type": "object", "properties": {"value": {"type": "number"}, "uncertainty": UNC, "model_ref": REF}},
         "evidence": {"type": "array", "items": {"type": "object", "additionalProperties": True}}, "evidence_class": {"const": "inferred"}, "observed_at": TS},
        ["sensor_ref", "window_start", "window_end", "detector", "detector_version", "indicator", "verdict", "confidence", "evidence", "observed_at"]),
    new("air.sensor_profile", "0.1.0", "measure", "An explainable reliability profile for one sensor as of a date. Component scores are NOT a probability that a reading is correct.",
        {"sensor_ref": REF, "as_of": TS, "window": {"type": "array", "items": TS},
         "components": {"type": "object", "properties": {k: {"type": "object", "properties": {"score": {"type": "number"}, "basis": {"type": "string"}, "n": {"type": "integer"}}} for k in
                        ("availability", "spatial_consistency", "temporal_consistency", "environmental_consistency", "calibration_stability", "data_integrity", "reference_agreement", "evidence_completeness")}},
         "band": {"type": "string", "enum": ["good", "watch", "poor", "insufficient_evidence"]}, "fingerprint": {"type": "object", "additionalProperties": True}, "method_version": {"type": "string"},
         "inspection_priority": {"type": "object", "properties": {"rank": {"type": "integer"}, "reason": {"type": "string"}, "kind": {"type": "string", "enum": ["sensor_maintenance", "independent_verification"]}}}},
        ["sensor_ref", "as_of", "components", "band", "method_version"]),
    new("air.diagnosis", "0.1.0", "measure", "Ranked hypotheses that explain an observed or estimated pollution pattern, with supporting and contradicting evidence. No source percentages; 'unknown' is always a candidate.",
        {"subject": {"type": "object", "properties": {"kind": {"type": "string", "enum": ["cell", "sensor", "ward", "city"]}, "ref": REF}}, "window_start": TS, "window_end": TS,
         "hypotheses": {"type": "array", "items": {"type": "object", "required": ["category", "strength"], "properties": {
             "category": {"type": "string", "enum": ["regional_transport", "meteorological_accumulation", "fire", "traffic", "industry", "construction_or_road_dust", "waste_burning", "sensor_artefact", "unknown"]},
             "strength": {"type": "string", "enum": ["strong", "moderate", "weak", "not_supported"]}, "supporting": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
             "contradicting": {"type": "array", "items": {"type": "object", "additionalProperties": True}}, "evidence_gaps": REFS}}},
         "method_version": {"type": "string"}, "evidence_class": {"const": "inferred"}, "observed_at": TS},
        ["subject", "window_start", "window_end", "hypotheses", "method_version", "observed_at"]),
    new("air.field_report", "0.1.0", "measure", "What an inspector found on site, linked to its case/task: findings, photos, an INDEPENDENT measurement if taken, actions and follow-up.",
        {"case_ref": REF, "task_ref": REF, "recommendation_ref": REF, "location": {"type": "object", "properties": {"lat": {"type": "number"}, "lon": {"type": "number"}, "ward": {"type": "string"}, "h3": {"type": "string"}}},
         "visited_at": TS, "inspector_role": {"type": "string"}, "purpose": {"type": "string", "enum": ["pollution_source", "sensor_maintenance", "independent_verification"]},
         "findings": {"type": "array", "items": {"type": "string"}}, "notes": {"type": "string"}, "photos": REFS,
         "independent_measurement": {"type": "object", "properties": {"instrument": {"type": "string"}, "reference_grade": {"type": "boolean"}, "pm25": {"type": "number"}, "pm10": {"type": "number"},
                                     "duration_min": {"type": "number"}, "started_at": TS, "evidence_class": {"const": "independently_verified"}}},
         "sensor_condition": {"type": "string"}, "corrective_actions": {"type": "array", "items": {"type": "string"}}, "follow_up_observations": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
         "verdict": {"type": "string", "enum": ["source_confirmed", "source_not_found", "sensor_fault_confirmed", "sensor_ok", "inconclusive"]}, "observed_at": TS},
        ["visited_at", "purpose", "findings", "verdict", "observed_at"], sensitivity="sensitive"),
]
gov = [extend("governance.recommendation", "0.2.0", {
    "kind": {"type": "string", "description": "e.g. air.hotspot, air.regional_episode, air.local_source, air.sensor_fault, air.calibration, air.verification_needed"},
    "status": {"type": "string", "enum": ["active", "shadow", "withdrawn"], "description": "shadow = produced for evaluation, never routed to people"},
    "subjects": REFS, "valid_until": TS, "evidence_classes": {"type": "array", "items": EVIDENCE_CLASS}},
    note="optional kind and status (shadow recommendations are never routed), subjects, validity and the evidence classes relied on.")]
for name, items, domain, note in (("intelligence-model-lab-0.3", intel, "intelligence", "Model Lab S1 (owner Gate 1: generic Model Lab). Additive to eval_run/eval_result 0.2.0; two generic types replace air.feature_matrix/air.model for new work."),
                                  ("air-intelligence-0.2", air, "air", "Air Intelligence Gate 2 (owner 2026-12-20): evidence classes, sensors, assurance, profiles, diagnosis, field reports. air.quality 0.2.0 is 0.1.0 plus fields (evidence_class required for new records)."),
                                  ("governance-recommendation-0.2", gov, "governance", "Recommendation kind + status (shadow never routed). Additive to 0.1.0.")):
    m = {"organisation": "platform", "name": name, "_note": note + " Decided by the domain's owner (airawatstandards by default). NOT filed.",
         "tenants": [], "domains": [], "schemas": [dict(x, justification=x["definition"].get("description", "")[:300], sensitivity=x.get("sensitivity", "internal")) for x in items]}
    json.dump(m, open(f"{OUTDIR}/{name}.json", "w"), indent=1)
    print(name, [f"{x['schema_id']}@{x['version']}" for x in items])
