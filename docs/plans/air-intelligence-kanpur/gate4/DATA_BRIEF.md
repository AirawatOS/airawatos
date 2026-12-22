# Gate 4 data brief (Air Intelligence, Kanpur) — read before any experiment

All work is OFFLINE on immutable files. Never contact staging or any server, never modify the snapshot files.
Python: /Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-venv/bin/python (pandas, numpy, pyarrow, shapely, h3, jsonschema; add
scikit-learn/scipy/matplotlib with `aq-venv/bin/pip install -q <pkg>` if needed). Run Python with -W ignore.

## Snapshot (post-recovery, immutable): /Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v2-post-recovery-20261220/
(SHA256SUMS in that folder; manifest.json = lineage: input hashes, QA spec, fire config, code hash, row counts.)
- `G2_sensor_hour.parquet` (182,824 rows) — one row per sensor × UTC hour, 1 Aug–30 Nov 2026.
  - target `y_pm25` (µg/m³, as reported), `y_pm10`; `qa_pm25` ∈ ok/suspect/reject/missing, `qa_flags`, `qa_weight`.
  - `sen_network` ∈ airveda, aurassure, atmos (low-cost), caaqms (= CPCB reference, 3 stations: ids contain
    fti_kidwai_nagar, nehru_nagar, nsi_kalyanpur); `sen_reference_grade` (True for caaqms); `sen_colocation_group`
    (one 6-sensor site: 3 Airveda + 3 Aurassure); `sen_location_key`; `sen_nearest_ref` + `sen_nearest_ref_km`;
    `sen_temperature_c`, `sen_humidity_pct` (sensor-measured; Airveda RH capped at 98).
  - context `reg_cams_*` (CAMS, ONE regional value for the city each hour, ~40 km), `atm_pblh_m`, `atm_t2m_c`,
    `atm_rh2m_pct` (ERA5, ~31 km, available ~5 days late = RETROSPECTIVE), `atm_wind_from_deg`, `atm_wind_speed_ms`
    (area wind assigned by iDSS from 7 AWS stations — NOT measured per sensor), `emi_fire_*` (upwind fire exposure;
    null = unknown, not zero).
  - neighbourhood features `nbr_*__lo_{self,location,group,network}` (exact leave-out medians/IDW of QA-ok LOW-COST
    peers; CPCB never used as a feature).
  - window provenance `obs_window_start/end` (UTC clock hour), `obs_aggregation`, `obs_sample_count`.
- `sensors.parquet` (115 sensors: network, lat, lon, reference_grade, colocation_group, nearest_ref, ward by polygon).
- `G1_context.parquet` (9 ERA5/CAMS sample points × hour), `G3_cell_hour_res8.parquet` (H3 res-8 × hour).
- `research_readings_ist.parquet` — iDSS research workbook (SEPARATE source, IST end-labelled hours, approx alignment
  key `approx_registry_hour_utc`; contains Airveda for November which the registry lacks). Never pool with G2 silently.
- Pre-recovery snapshot for comparison: /Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-out2/ (same schema, 154,236 rows).

## Known facts (Gates 1–3)
- Low-cost PM2.5 reads ~1.5× (Airveda) to ~3× (Aurassure) CPCB; ratio rises with concentration; common step on
  2026-11-03 (regime change: CPCB/CAMS stable). Kalman calibration (time-varying gain+offset) best for paired sensors.
- Airveda has no data after ~26 Oct in G2 (upstream gap). CPCB exists only from 7 Oct.
- QA: frozen ≥6 h, out-of-range, clipping (Aurassure PM10 at 1000; Airveda RH at 98), Atmos gases unusable.

## Rules (non-negotiable)
1. Two truths never pooled: accuracy vs CPCB (physical) ≠ agreement with low-cost sensors.
2. No temporal or target leakage: anything used to predict/score hour t uses only data before t (or explicitly
   leave-out); evaluation observations never update a model before they are scored.
3. Compare models on a COMMON evaluation population; report coverage separately.
4. Anomaly / reliability scores are NOT probabilities of fault unless calibrated; say so.
5. Record for each experiment: question, hypothesis, dataset path + sha256 (from SHA256SUMS), features, config,
   periods, exclusions, seed, evaluation population (row count + hash), metrics, uncertainty, findings, limitations.
6. Keep simple baselines. Report negative results honestly.
7. Write outputs ONLY under your assigned folder in /Users/manishsv/.claude/jobs/8ad4875a/tmp/gate4/.
8. Model Lab contract: for each experiment also write `<name>_config.json` (fields: task_type, objective, estimand,
   truth_set, dataset_refs[{id, sha256}], split, exclusion_policy, models, code_version, seed, availability,
   group_by) and, for regression tasks, `<name>_truth.ndjson` (row_id, y_true, groups) + `<name>_predictions.ndjson`
   (row_id, model, y_pred[, pred_lo, pred_hi]) so the generic scorer can reproduce the metrics:
   python3 /Users/manishsv/.claude/jobs/8ad4875a/tmp/mono-imp/components/system/engines/experiment-scorer/scorer.py config truth preds
