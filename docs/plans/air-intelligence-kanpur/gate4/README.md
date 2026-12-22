# Air Intelligence (Kanpur): Gate 4 pack

Status, 20 December 2026:
- All research is **offline**, on immutable snapshots.
- **Nothing officer-facing is active.**
- No kernel or network change has been deployed.
- Staging changes are logged as PQ-560.

| File | Covers |
|---|---|
| `infrastructure.md` | A1 storage assurance · A2 backup and DR · A3 PRs #91, #92, #93 and the routing test · A4 record types |
| `data.md` | B1 reconciliation · B2 timestamps · B3 datasets · B4 assurance |
| `research.md` | C2 regional · C3 calibration and the November step · C4 reference frequency and transfer · C5 spatial and maps · C7 diagnosis |
| `c6_sensor_health/c6_report.md` | C6 detectors, fault injection, concealment by adaptive calibration |
| `c8_reference_network/c8_report.md` | C8 decorrelation, placement, mobile reference, outages, inspection ranking |
| `a3_pr91_review.md` | PR #91 lifecycle and security review |
| `DATA_BRIEF.md` | Dataset, rules and availability used by every experiment |
| `*_config.json`, `*_truth/predictions.ndjson(.gz)`, `*_scored*.json` | Model Lab records, reproducible with the generic scorer |

## Important findings for review now

1. **A faulty calibration anchor can erase the value of the sensor network.**
   - With sensor `ehaej1m3` (reads 0.36× CPCB; its peers read 2–4×) used as an anchor, calibrated spatial estimates at a held-out CPCB station are **worse** than interpolating the other two stations: MAE 41.6 vs 29.5.
   - Without it, they are **18% better** (24.3).
   - **Anchor screening (C6/C8) must gate calibration.**
2. **There is an operational regional estimate.** The calibrated low-cost network median, available in real time, matches or beats the retrospective CAMS + ERA5 model at every station, including with the station held out: MAE 22.5–33.5 against 24.0–36.6.
3. **Adaptive calibration hides slow faults.**
   - A +2%/day drift raised raw readings about 41%. After Kalman calibration only 0.3% was visible.
   - A separate raw-vs-consensus detector caught 26 of 30 cases.
   - So corrected concentrations and degradation evidence must be separate outputs.
4. **Reference access matters more than the calibration model.**
   - Continuous co-location: MAE 12.6. Sparse cadences: 20–29. Initial calibration only: 46.
   - Error grows from about 15% within a day of a reference value to about 50–70% after 2–4 weeks.
   - Vendor-pooled calibration transfers to remote sensors at about 1.5× the error.
5. **The 3 November step is not explained.**
   - It is simultaneous across both vendors and all three sites.
   - It persists at matched concentrations after controlling for temperature, humidity, fire and composition proxies (about +65%).
   - CPCB/CAMS also fell, so part of it may sit on the reference side. Both vendors reach us through iDSS, so an iDSS processing change is not excluded.
6. **The routing test as planned at Gate 3 was unsafe.**
   - The router routes every actionable recommendation, and two real September ones have never been routed.
   - PR #93 fixes this. The test waits for it.
7. **Existing cross-tenant bug.** When a tenant has no install record, the scheduler falls back to **another tenant's installation token** (found in the PR #91 review). It should be fixed independently of #91.
8. **After the storage cutover, the automation service ran with 0 subscriptions for about 25 minutes,** until it was reloaded. The scripts now reload it.

## Gate 4 deliverables

| # | Deliverable | Where | Status |
|---|---|---|---|
| 1 | Outstanding Gate 3 requirements and closure evidence | below | ✅ |
| 2 | Storage migration, backup and restoration evidence | `infrastructure.md` A1–A2 | ✅ storage. First backup and isolated restore **succeeded** (23 min; counts match live). **Off-host target not provisioned.** |
| 3 | Final historical data reconciliation | `data.md` B1, `b1_reconciliation/` | ✅ (Airveda November still waits on iDSS) |
| 4 | Versioned analytical datasets | `data.md` B3 | ✅ v1 and v2 verified |
| 5 | Regional pollution model comparison | `research.md` C2 | ✅ |
| 6 | Dynamic sensor calibration comparison | `research.md` C3 | ✅ |
| 7 | Reference availability and calibration frequency | `research.md` C4 | ✅ (ordering of cadences not resolvable with 7 weeks) |
| 8 | Calibration transferability | `research.md` C4 | ✅ |
| 9 | Calibrated spatial estimates and maps | `research.md` C5, `c5_spatial/*.png` | ✅ |
| 10 | Sensor assurance experiments | `c6_sensor_health/` | ✅ |
| 11 | Preliminary pollution diagnosis framework | `research.md` C7 | ✅ preliminary (roads are the only local evidence) |
| 12 | Reference network and inspection optimisation | `c8_reference_network/` | ✅ simulation + ranking |
| 13 | Reproducible Model Lab configurations and results | every `*_config.json` | ✅ C2, C5, C6 and C8 re-scored by the generic scorer with exact match |
| 14 | Revised architecture and component reuse matrix | below | ✅ |
| 15 | Additional data requirements and unresolved questions | below | ✅ |
| 16 | Deployment and prospective validation plan | below | ✅ proposal |

## 1. Gate 3 closure

| Gate 3 requirement | Closed by |
|---|---|
| Recovery verified | Gate 3 (PQ-557). Gate 4: every pre-recovery row is present afterwards (0 lost). |
| Storage move | A1: clean shutdown, permissions, mounts, fail-closed, rollback with post-cutover writes, filestore references |
| PR #92 | **Merged** (`5ac0575b`). Publish and install are pending (owner). |
| PR #91 | Reviewed: merge after six fixes. Not deployed. |
| Isolated routing test | Blocked on #93, for safety. Revised plan in A3. |
| Record types | Manifests prepared for the domain owners (A4) |
| iDSS snapshot / governed import | Request drafted (Gate 3). **KMC to issue.** |

## 14. Revised architecture and component reuse matrix

```
INGEST (generic)            ASSURE (generic)              ESTIMATE                         ASSESS / DIAGNOSE              ACT (governed)
drivers ─► air.sensor_reading ─► platform.ingestion_run/gap ─► regional (calibrated network) ─► sensor health (C6 detectors) ─► decision-router 0.4.1
  kanpur-idss 0.2.4           completeness by entity          + calibration (Kalman, anchors   independent of calibration      (event-scoped) ─► case/task/inbox
  firms / era5 / cams          (ingestion ≠ source ≠ sensor)    screened by C6/C8)             diagnosis (C7 hypotheses)      only after prospective validation
  air.sensor (location hist.)                                 + spatial residual (C5)          inspection ranking (C8)
                                MODEL LAB (generic): intelligence.dataset/model, eval_run/result, experiment-scorer
```

| Capability | Component (existing → proposed) | Generic or air-specific | Reused by |
|---|---|---|---|
| Ingestion assurance | kanpur-idss 0.2.4 → SDK `ctx.ingestion_report` + `platform.ingestion_*` | **Generic** | every driver |
| Sensor identity and location history | `air.sensor` (typed location history) | Air domain type; join-by-time pattern is generic | any sensor network |
| Unplaced observations | `air.sensor_reading` 0.4.0 `quality.unplaced` | Pattern is generic | any point measure |
| Regional estimate (operational) | new engine `air-regional-estimate`: calibrated network median + conformal interval | Air | cities with low-cost networks |
| Dynamic calibration | new engine `sensor-calibration`: Kalman, with config for vendor pooling and anchor list | **Generic** (any sensor vs reference) | water quality, noise |
| Sensor health | `detectors.py` (C6) → engine `sensor-health`, writing `air.sensor_assessment` | **Generic** detectors; thresholds per network | STP monitor, flood gauges |
| Spatial estimate | `air-interpolation` rewrite: regional + residual with uncertainty and observability | Air | — |
| Diagnosis | `air-diagnosis` 0.2: hypotheses, evidence for and against, unknown | Framework generic; evidence air-specific | other urban signals |
| Inspection prioritisation | C8 scoring → `inspection-priority` engine (explainable ranking, budget route) | **Generic** | any asset network |
| Experiments | Model Lab + `experiment-scorer` 0.1.0 | **Generic** | all |
| Routing | `decision-router` 0.4.1 (event-scoped) | **Generic** | all solutions |
| To retire for Kanpur | `pm25-emission-apportion`, `governance-rules`, `pm25-apportion` (unvalidated shares) | — | — |

## 15. Additional data requirements and unresolved questions

**Data, in priority order:**
1. **iDSS 4001 snapshot**: raw readings, sensor metadata history, and the processing history around 26 October and 2–3 November (KMC issues it).
2. **CPCB station logs** for October and November: maintenance, calibration, BAM/TEOM filter changes (UPPCB). Needed to test the reference-side explanation of the step.
3. **Planned co-locations:** move 2–3 low-cost sensors (Airveda and Aurassure) to FTI Kidwai Nagar for 1–2 weeks and back, each month for a season. These are the measurements needed to set calibration intervals.
4. **A filter-based (gravimetric) co-location** at one station during smoke episodes, to test the composition and size explanation.
5. **Land use, industry (UPPCB consents), construction permits, traffic counts, waste-burning complaints** (R6.x). Without them, local source hypotheses stay "unknown".
6. **Population layer** (GHSL; the driver exists) to weight placement and exposure.
7. **Field verification** of the C8 inspection list, to obtain the labelled fault outcomes that C6 lacks.

**Unresolved scientific questions:**
- the cause of the 3 November step;
- whether the low-cost response is stable across seasons;
- whether calibration intervals can be derived for the current regime;
- how sub-kilometre variation behaves (only 3 sensor pairs are closer than 1 km apart, outside the co-location site);
- whether the operational regional estimate holds in summer and the monsoon;
- whether a traffic signature exists for Airveda (no November data).

## 16. Deployment and prospective validation plan (proposal; each stage needs approval)

| Stage | What | Gate to pass | Officer-facing? |
|---|---|---|---|
| P0 | Merge #93; fix and review #91 and the cross-tenant scheduler fallback; install kanpur-idss 0.2.4; file the record types; off-host backups | Reviews, owner approvals, restore test from off-host | No |
| P1 | **Shadow** (Kanpur dev/sandbox installation): `sensor-calibration` (Kalman, screened anchors), `sensor-health`, `air-regional-estimate` produce records hourly, **not routed**. Model Lab logs each output against CPCB as it arrives. | 8 weeks of prospective data, scored with the pre-registered configs in this pack: regional MAE ≤ 30 and 80% interval coverage 0.75–0.85; anchor screening blocks known-bad anchors; detector false-alarm rate ≤ 2% sensor-days | No |
| P2 | **Prospective validation report.** Compare against the pre-registered thresholds and against the Gate 4 retrospective numbers; leave-station-out on live data; check a second regime (January). | Owner and KMC technical review | No |
| P3 | **Internal use:** maintenance inspection list (C8) to the KMC sensor contractor; regional estimate on the internal dashboard with uncertainty and "effective resolution" labels | Separate approval; isolated routing test passed | Internal staff only, sensor maintenance (not enforcement) |
| P4 | Pollution recommendations (C7 hypotheses) to officers | Only after P2 validation and separate approval. Source hypotheses need the data in §15. | Yes, later |

**Pre-registered for P1:** the configs `c2_config.json`, `c3c4_config.json`, `c5_config_excl.json` and `c6_detectors_config.json`, with their thresholds, are frozen at this commit. Prospective scores are compared against them without re-tuning.
