# Air Intelligence for Kanpur: Gate 2 review pack

Status: **for review**. Date: 2026-12-20.

**Not yet done** (they need the named people):
- Stage 0 execution (the organisation administrators);
- the driver fix's install and recovery runs (publish, approve and install of PR #89);
- filing the record types (the domain owners).

Everything else here was built and tested offline. Nothing analytical is deployed, and nothing reaches officers.

| # | Deliverable | Status | Where |
|---|---|---|---|
| 1 | Stage 0 execution evidence | **Tools + plans + before-snapshot ready; awaiting administrators** | §1; ops repo `tools/kanpur/stage0*` |
| 2 | Root cause of missing observations | Done | §2 |
| 3 | Ingestion driver corrections + completeness tests | Done (PR #89, 20 tests); recovery experiment awaits install | §3 |
| 4 | Reconciled datasets with window and aggregation provenance | Done (builder 0.2.0) | §4; `results/` |
| 5 | Revised canonical solution manifest | Done (0.3.1) | `air-intelligence.solution.proposed.yaml` |
| 6 | Record types through governance | Manifests ready and validated; **filing awaits the domain owners** | §6 |
| 7 | Model Lab S0–S2 + tests | Done (PR #90, 9 tests, cross-checked) | §7 |
| 8 | Initial sensor calibration experiments | Done | §8 |
| 9 | Updated regional model comparison | Done | §9 |
| 10 | Revised storage and infrastructure plan | Done | §10 |
| 11 | Data request specifications + proposed owners | Done (drafts, not sent) | `data-requests.md` |

## Corrections to earlier packs
1. **Exports included tombstones.** Gate 1 exports filtered `tx_to is null` but not `retracted = false`. The 7 demo readings had already been retracted (19 Aug), and the 4,294 test fires were retracted on 20 Dec 00:48 UTC by the owner's earlier run. The Gate 1 analyses were unaffected (both sets were excluded by source), but **all exports now filter `retracted = false`**.
2. **Kanpur has 114 real wards** plus the test record, not 115.
3. **The missing data is not confined to 19 Oct – 30 Nov.** The registry lacks research sensor-hours in **every month** (§2).
4. **`governance.recommendation` needs a new version.** Gate 1 said it needed no change, but 0.1.0 is closed and has no `kind` or `status`. 0.2.0 is proposed (§6). The Stage 0 routing test was corrected to write only 0.1.0 fields.
5. **Calibrated CAMS is not the best regional baseline against CPCB** (§9).

---

## 1. Stage 0: ready, awaiting the organisation administrators

**Tools:** `tools/kanpur/stage0.sh <org> <admin> <plan.json>`. It signs in as the administrator (password typed, passed on stdin) and runs the plan, printing **EVIDENCE** lines that are saved to `tools/kanpur/evidence/`. `stage0_snapshot.sh before|after` gives a read-only before/after view.

**Kanpur plan** (`stage0-kmc.json`, kanpur-admin):
1. Routing test with both routers on. A marked test recommendation is written; the cases, tasks and inbox items it produces are counted, then everything is retracted.
2. Disable `ds:kmc:platform/subscription/recommendation-to-router` (one field, latest version).
3. Routing test: **expects exactly one** case, task and inbox item.
4. Rollback proof on the test ward: retract, read history, restore, check it is identical, then retract again.
5. Retractions. The readings and fires were already retracted (they will report as already gone); the ward is retracted here.
6. Retract the 4 stale schedules (all off) that point at platform-named components.
7. Reload the scheduler.
8. Revoke the grants of the 8 duplicate components.
9. Routing test again: expects exactly one of each.

**New Delhi plan** (`stage0-new-delhi.json`, New Delhi administrator): `pm25-nowcast`, `pm25-train`, `pm25-emission-apportion` and `pm25-features` set to `enabled=false`, then reload.

**Dependencies verified:**
- **Kanpur subscriptions:** `recommendation-to-router` (old router) and `decision-router--governance-recommendation` (current router) are **both enabled**, so recommendations are routed twice. `recommendation-to-framer` runs the welfare advisory on every recommendation; it needs a kind filter, which `governance.recommendation` 0.2.0 makes possible.
- **The 4 stale schedules** point at `ds:airawat:*` ids. One of them, `hotspot-detection`, points at a component that isn't installed.
- **New Delhi** has no subscriptions.
- **Uninstall** means revoking grants through `network /v1/grants/revoke-for` as the administrator (the same call the Marketplace's Uninstall makes).

**Rollback:**
- re-enable the subscription or schedule (a toggle);
- reinstall the same version from the Marketplace;
- restore a retracted record from history (proved by step 4).

**Before snapshot:** `evidence/snapshot-before.json`. The after snapshot and the EVIDENCE logs are added when the administrators run the plans.

## 2. Root cause of the missing observations

- **Completeness matrix:** sensor × hour, registry vs research. In `results/`: `completeness_sensor_day.csv` and `missing_periods.csv`.
  - Sensor-hours in both: 143,800.
  - **Research only: 78,679.**
  - Registry only: 6,227.
  - 1,877 missing periods of ≥ 6 h (72,902 h).

  | Network | Missing hours (in periods) | First | Last |
  |---|---|---|---|
  | Airveda | 43,986 | 4 Aug | 30 Nov |
  | Aurassure | 26,576 | 3 Aug | 26 Nov (incl. 15,685 in September) |
  | 5 sensors absent from the registry | 2,079 | — | — |
  | Atmos | 187 | — | — |
  | CPCB | 74 | — | — |

  Gaps are mostly **whole sensor-days** (1,292 for Aurassure) and are **spread evenly across hours of the day**. That rules out a window-edge bug.
- **Cause, from the broker's audit (`prov.egress`) of the 2026-12-19 backfill:**
  - **186 iDSS calls were refused with HTTP 429** by the broker's per-host egress limit (20/min), and **203 returned HTTP 500**.
  - kanpur-idss 0.2.2 retried a failed source once after 5 s (still inside the same minute), then **discarded the whole source-day without trace**. The pages it had already read were lost too.
  - The other candidate causes were checked:
    - **pagination:** not the cause; there are no truncation errors, and each page is followed;
    - **time windows:** not the cause; the hour-of-day pattern is flat;
    - **failed writes:** none (0 refused writes in the logs that survive);
    - **checkpointing:** not the cause; resume worked, and the earlier stall was a dropped SSH session, not the driver.
- **A probable second cause, to be confirmed:** the November Airveda gap shows no logged skips. The research workbook came from the iDSS **"port 4001 historical snapshot"**, a different service from the live API on port 3001. The API filters by `source` but also offers `sensorType`, and Airveda readings may carry a different `source` there. The new `IDSS_DIAG` mode answers this in one read-only run.
- **iDSS reachability:** two probes on 2026-12-20 timed out ("iDSS unreachable").

## 3. Driver corrections (kanpur-idss 0.2.3, PR #89)

- Paced at 15 requests a minute.
- Each page retried on its own: a 429 waits out the minute; a 5xx or timeout backs off 10 → 30 → 60 → 120 s. Pages already read are kept.
- A failing source-day becomes a **GAP** in `RESULT.gaps`, retryable with `IDSS_GAPS`. It is never dropped silently.
- `/sensors` is read for active **and inactive** sensors; any unplaceable rows are counted.
- `prov.window_start/window_end/window_basis/aggregation/driver_version`.
- `ONLY_MISSING=1`. The kernel already ignores an identical rewrite (`put_many` deduplicates on content hash), so this only avoids new versions of records whose provenance gained fields.
- `IDSS_DIAG=1` (writes nothing).
- `imd` skipped by default.

**Tests:** 20 pass (7 new): rate-limited page retried and kept; pacing; gap retry alone; only-missing; window provenance; inactive sensors; diagnostic writes nothing.

**Controlled recovery, after you publish, approve and install 0.2.3:**
1. `IDSS_DIAG` for 3 sample days: 2026-09-10 (Aurassure gap), 2026-11-10 (Airveda gap), 2026-10-05 (complete).
2. Recover **one day** with `ONLY_MISSING=1`.
3. Verify against the completeness matrix:
   - counts per network;
   - no duplicate ids; a second run writes 0 (idempotency);
   - timestamps (window fields, UTC);
   - values against the research workbook (agreement within its 30-minute window offset);
   - provenance fields present.
4. Then a week, then the full period, with gaps retried.

## 4. Reconciled datasets (builder 0.2.0)

- **Source G (registry):** every row has:
  - `obs_window_start/end` (UTC clock hour);
  - `obs_window_basis = utc_clock_hour`;
  - `obs_window_stated` (false for records written by driver ≤ 0.2.2: the window is derived from its documented behaviour);
  - `obs_aggregation` ("single sample in window" for Airveda and Aurassure, which send one value an hour; else the mean);
  - `obs_sample_count`;
  - `obs_source_system`;
  - `record_id` and `record_version`.
- **Source R (research workbook):** `research_readings_ist.parquet`, a **separate source, never merged**. It has IST-clock-hour windows; the aggregation and sample count are not provided (asked in R1.3).
  - It is labelled `label_event_confirmed`, with the basis stated as "iDSS legacy local-event rule… **unverified, model-generated**", found in the iDSS web application's code.
  - Its alignment key `approx_registry_hour_utc` is marked **approximate: windows offset by 30 min**.
- **Reconstructing both windows** needs raw sub-hourly samples (R1.1), which neither source holds. Until then the two conventions are kept apart, and any comparison is labelled approximate.
- **iDSS labels**, from the vendor's web application (port 4001, public JavaScript bundle):
  - **QA/QC:** a sensor fails for "flatline, weak daily cycle, or health score below 60", and "outlier-flagged and saturated readings removed".
  - **Event Confirmed:** "*N* consecutive high-anomaly hours; *k* of *n* nearby sensors independently rising".

  Thresholds, version and any human step are not given, so they are requested (R1.4). **Until then both labels are treated as unverified model output.**

## 6. Record types (manifests ready; filing is the domain owners')

The ops repo, `tenant-bootstrap/manifests/`, generated by `scripts/make_manifests.py` from the definitions governed on staging. All 11 are valid JSON Schema 2020-12, and the experiment and result records validate against them.

| Manifest | Types |
|---|---|
| `intelligence-model-lab-0.3.json` | `intelligence.eval_run` 0.3.0, `intelligence.eval_result` 0.3.0 (additive), `intelligence.dataset` 0.1.0, `intelligence.model` 0.1.0 (objective + estimand + validity + per-truth-set evaluations) |
| `air-intelligence-0.2.json` | `air.quality` 0.2.0 (evidence class, model and calibration refs, calibration period, uncertainty, quality, window), `air.sensor`, `air.sensor_assessment` (includes the expected response), `air.sensor_profile` (not a probability), `air.diagnosis` (hypotheses, no percentages, "unknown"), `air.field_report` (independent measurement) |
| `governance-recommendation-0.2.json` | `governance.recommendation` 0.2.0: `kind`, `status` (active / **shadow** / withdrawn), subjects, valid_until, evidence classes |

**Calibration needs no type of its own:**
- calibration models are `intelligence.model` with objective `sensor_calibration`, `estimand: ambient_pm25` and a `validity` block;
- corrected values are `air.quality` with `evidence_class = calibrated_concentration`, plus `calibration_ref` and `calibration_period`;
- raw readings are never overwritten.

**To file** (each domain owner, in their own terminal): `bash tenant-bootstrap/bootstrap.sh manifests/<file>.json`.

## 7. Model Lab S0–S2 (PR #90)

- **S0:** the `model-eval` source, **which existed only in staging's component cache**, recovered unchanged (0.2.9, hashes recorded). Language and vision evaluation are untouched.
- **S1:** the record types above.
- **S2:** `engine/experiment-scorer` 0.1.0. It is generic, pure Python and has no domain code. A domain engine executes the experiment and stores truth and predictions files; the scorer computes:
  - metrics on each model's own rows and on the **common population**;
  - coverage, separately;
  - population hashes, groups, interval coverage and width, ablation deltas.

  It also checks that the experiment record is complete: dataset hashes, split, exclusion policy, code version, seed, availability, truth set, estimand.

**Evidence:** 9 tests pass. **Cross-check:** the Kanpur regional experiment, exported in the contract format and scored by the engine's scorer, reproduces the research script exactly (eval population 1,996 rows `sha256:c537a1…`, common 1,366, identical MAE per model; `results/exp_regional_scored.json`).

## 8. Sensor calibration: first experiments

**Inverse response:** estimate CPCB (ambient) from the reported value plus environment. The families tried:
- gain only;
- linear (offset + gain);
- with a humidity growth term x·RH/(100−RH);
- with a temperature term;
- with both;
- log–log;
- log–log with humidity.

Intervals come from training residual quantiles. Sources G and R are analysed separately. `results/calib_regional.json`.

**A. Airveda `1203260031`, 16 m from CPCB FTI.** Each source is split chronologically, 60/40.

| Source | Train / test | Raw MAE | Best MAE (model) | Bias | 80% interval coverage | Test outside validated range |
|---|---|---|---|---|---|---|
| G (registry, UTC) | 7–17 Oct / 17–26 Oct (153/102 h) | 90.9 | 16.4 (RH+T), 18.4 (gain) | ≈0 / +2.5 | 0.53 / 0.56 | 50% |
| R (research, IST) | 11 Oct–8 Nov / 8–30 Nov (437/292 h) | 260.5 | 29.6 (gain), 30.0 (linear) | **+20** | **0.32–0.39** | 5% |

- Calibration removes most of the error (MAE 91 → 16–18; 260 → 30).
- **But the response drifts.** Models fitted on October–early November under-predict CPCB in late November by about +20, and their intervals cover only a third of outcomes, against 80% nominal.
- With 153 training hours, the humidity and temperature terms are unstable (wrong-signed coefficients). They are **not yet supported by evidence**. The humidity effect seen at the co-location site needs sensor RH (the registry source has it 99.6% of the time; the research source has none) and more data.

**B. Transfer between sensors and places** (vendor models, sensors within 2 km of a CPCB station):

| Network | Held-out station | Raw MAE | Vendor model MAE (linear+RH) | Note |
|---|---|---|---|---|
| Airveda (G) | NSI Kalyanpur | 35.1 | **10.9** | Transfers well |
| Airveda (G) | FTI | 60.0 | 26.9 | |
| Airveda (G) | Nehru Nagar | 25.6 | 23.0 | Raw already close |
| Aurassure (G) | NSI / FTI | 142 / 137 | **24 / 25** | |
| Aurassure (G) | Nehru Nagar | 44.8 | **45.6 (gain-only: 66.7, worse than raw)** | Does not transfer |

**Individual vs vendor vs hierarchical** (chronological, linear+RH):
- Airveda G: 18.2 / 17.3 / 17.2.
- Aurassure R: 33.6 / 37.2 / 33.8.

So per-sensor and hierarchical models help a little. The bigger effect is **where** the model is applied.

**Conclusions for the calibration capability:**
1. **Vendor-level linear calibration** is the defensible starting point.
2. **It must carry a validity block** (period, concentration and RH ranges, locations) and be **refused outside it**.
3. **Drift is real:** calibrations need a re-fit cadence and drift monitoring (an assurance detector).
4. **Not all of the low-cost vs CPCB gap is sensor error.** At Nehru Nagar, raw Aurassure is already near CPCB, and a pair 1.7 km apart mixes real spatial differences with response.
5. Next: data from the 16 m pair and the 6-sensor site for November (needs recovery), and physical verification (R3.5, R5.3).

## 9. Regional PM2.5: updated comparison against CPCB

Truth: the 3 CPCB stations, source G. Train 7–31 Oct, evaluate November; common population 1,366 of 1,996 rows. Scored by the generic scorer.

| Model | Availability | Coverage | MAE | RMSE | Bias |
|---|---|---|---|---|---|
| Persistence 1 h (same station) | Operational nowcast; needs live CPCB **at that place** | 0.99 | **11.5** | 22.4 | +0.2 |
| Persistence 24 h | Operational | 0.92 | 26.6 | 43.2 | +2.7 |
| Climatology (station × IST hour) | Operational | 1.00 | 29.3 | 48.9 | −19.4 |
| CAMS raw | Retrospective (archive; live = forecast) | 1.00 | 48.2 | 65.6 | +33.6 |
| CAMS calibrated (linear) | Retrospective | 1.00 | 38.7 | 54.6 | +20.3 |
| **CAMS + ERA5** (log CAMS, log BLH, RH, T, time of day) | Retrospective (ERA5 ≈ 5 days late) | 1.00 | **26.7** | 46.1 | −16.4 |
| + fire exposure | Retrospective | 1.00 | 26.7 | 45.9 | −16.0 |
| Low-cost cohort, raw | Operational | 0.97 | 198.1 | 220.7 | +197.8 |
| Low-cost cohort, vendor-calibrated (fitted Oct) | Operational | 0.75 | 37.2 | 47.5 | +24.4 |

**Leave-reference-station-out** (train on the other two stations): CAMS+ERA5 27.7, climatology 31.8, calibrated CAMS 40.4, calibrated low-cost 37.2.

**Reading the results:**
- Calibrated CAMS is **not** the best regional baseline.
- Atmospheric variables improve on CAMS (−12 MAE), but only retrospectively. An operational version needs forecast inputs and a fresh evaluation.
- Fire adds nothing measurable here. **This is not a statement that fires contribute nothing:** one season, collinear with season and mixing height.
- Persistence is the bar any nowcast at a station must beat, and it says nothing about places without a station.
- Calibrated low-cost data is competitive with CAMS but drifts (bias +24 in November).

## 10. Storage and infrastructure plan

**Measured:**
- **Disk:** 120 GB, **13 GB free (90%)** after clean-up.
- **`registry_version`:** 59 GB of table plus 10 GB of indexes, holding about 13 GB of live tuples. The **~45 GB of reusable table space is not filesystem capacity**: Postgres reuses it for new rows, but the disk only gets it back through a compaction with downtime.
- **Registry write volume** (1% sample of row versions by month of write):

  | Month | Data written | Note |
  |---|---|---|
  | Aug | 0.2 GB | |
  | Sep | 1.0 GB | |
  | Oct | 1.5 GB | |
  | Nov | **6.8 GB** | Janaagraha hourly grid 3.9 GB, New Delhi per-cell weather/BLH 0.8 GB |
  | 1–20 Dec | **3.0 GB** (≈ 4.5 GB/month) | Amritsar parcels and tax 1.1 GB, Janaagraha cell profiles 0.3 GB, events 0.4 GB, Janaagraha grid 0.18 GB |

- **Filestore:** 14 GB, +0.57 GB in the last 30 days.
- **Air Intelligence Kanpur offline:** 52 MB of Parquet for four months. The registry impact of the proposed design is index records only (≈ 10k/month).

**Storage classes and retention (proposed; nothing deleted without an approved policy):**

| Class | Examples | Where | Retention | Recovery |
|---|---|---|---|---|
| Authoritative source history | `air.sensor_reading`, CPCB, `cell.*` series, fires, field reports, decisions | Registry (bitemporal) | Permanent | Database backup + point-in-time |
| Current operational projections | `air.quality` (latest 48 h), current profiles | Registry, **bounded** | Rolling 48 h live; older versions compacted under policy | Rebuildable from history files |
| Historical analytical outputs | Hourly grids, daily assessments | Filestore Parquet + `intelligence.dataset` | 24 months, then archive | Filestore backup; rebuildable |
| Experiment artefacts | Predictions, truth, configs | Filestore + `intelligence.eval_run/result` | Champions permanent; others 12 months | Reproducible from hashes |
| Model artefacts | Calibration and estimation models | Filestore + `intelligence.model` | While referenced + 12 months | Filestore backup |
| Temporary / reproducible intermediates | Exports, scratch | Run-local / tmp | Deleted at run end | Re-run |

**Janaagraha's hourly grid** is a platform storage issue: about 4M live `air.quality` rows (~3 GB), still growing. Proposed migration:
1. New grids go to `air.quality` 0.2 as a **48-hour bounded projection**, with each day compacted to Parquet.
2. Existing history stays as it is until a retention policy is approved.
3. Then it is exported to Parquet (verified by hash), followed by retraction or compaction of the old live rows — only with a backup in place and Janaagraha's approval.

This is also task #81's live loop, so it needs Janaagraha's administrator.

**Recovery:** today the only database dump was the August pre-deploy file (now archived off-server). Before Stage 3 we need:
- a nightly `pg_dump` (or WAL archiving) to object storage;
- a filestore backup;
- a tested restore of one organisation's records.

**Capacity before Stage 3** (provisioning is the owner's; offline work continues meanwhile):
- **Volume:** a separate data volume of **≥ 250 GB** for the Postgres and filestore volumes (or grow the root volume to 250 GB). That gives room for compaction (≈ 20–25 GB free during the rewrite), 12 months of growth at the measured ~4.5 GB/month, and a 25% floor.
- **Backups:** object storage of about 2× the database size.
- **Downtime window:** one, for the compaction after the move.

---

## What I need from you

1. **Stage 0:**
   - kanpur-admin runs `bash tools/kanpur/stage0.sh kmc kanpur-admin stage0-kmc.json`;
   - the New Delhi administrator runs `… new-delhi <login> stage0-new-delhi.json`;
   - then I take the after snapshot.
2. **PR #89:** approve the merge. Then publish, approve and install kanpur-idss 0.2.3 in Kanpur, so I can run the diagnostic and the one-day recovery.
3. **PR #90:** approve the merge (Model Lab S0–S2; nothing deployed).
4. **Record types:** each domain owner files the three manifests with `bootstrap.sh`.
5. **Storage:** capacity and backup decisions before Stage 3.
6. **Data requests:** confirm KMC's issuing authority and the approver for sending.
