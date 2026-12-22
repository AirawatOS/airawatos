# P1 prospective shadow validation: protocol

**Status:** DRAFT for review. Once approved it is **frozen at a git commit**. The commit hash and the sha256 of every referenced config are written into each prediction line. After that, nothing in this file, the configs or the eligibility rules changes during P1. Any change is a protocol amendment: dated, justified, and reported separately. It never applies retroactively to results already scored.

## 1. Purpose and hypotheses

P1 tests, **prospectively** over 8 weeks with predictions recorded before their reference values exist, whether the Gate 4 findings hold out of sample.

| ID | Hypothesis (pre-registered) | Primary comparison |
|---|---|---|
| H1 | The **eligibility-aware adaptive calibration** of the low-cost network estimates reference PM2.5 at a held-out CPCB station better than reference-only interpolation | M7 vs M1, MAE, leave-station-out |
| H2 | Adaptive calibration beats static calibration | M6 vs M5 |
| H3 | Eligibility gating does not make results worse than all-anchor adaptive calibration, and limits damage from a faulty anchor | M7 vs M6 (MAE and worst-week MAE) |
| H4 | Calibrated spatial estimation (regional + neighbourhood residual) beats the regional estimate alone at held-out stations | M8 vs M7 |
| H5 | 80% intervals of the calibrated models cover 0.75–0.85 of reference values | M6–M8 interval coverage |
| H6 | Operational CAMS (as fetched at prediction time) is worse than the calibrated network | M2 vs M7 |

Persistence (M0) is reported as the at-station ceiling. It is **not** a spatial method.

## 2. Data and availability (only what exists at prediction time)

| Input | Source | Used for | Availability rule |
|---|---|---|---|
| Low-cost PM2.5 (Aurassure; Airveda when present). **Atmos excluded:** its registry timestamps are offset by about 5–6 h (its daily cycle matches CPCB only when shifted +5 h). This is a source-labelling defect under investigation, not a performance-based exclusion. | `air.sensor_reading` (kanpur-idss hourly, :25) | M3–M8 | Hour *t* is usable only once stored, normally by t+1:25. Read at prediction time; later arrivals are **not** back-filled into past predictions. |
| CPCB PM2.5 (3 stations) | `air.sensor_reading` origin caaqms | **Truth.** Also M0/M1 and calibration pairs (past only) | A prediction for target hour *h* may use CPCB only with label ≤ *h* (aligned: up to the hour before the target). |
| CAMS PM2.5 | `cell.cams` (cams-regional hourly, :10) | M2 | The value stored at prediction time |
| ERA5 | `cell.boundary_layer` | **Not used in P1 models** (≈5 days late). Retrospective comparison only, reported separately. | — |
| FIRMS fire | `signal.fire` (3-hourly) | Reporting strata only | as stored |
| Sensor eligibility | P1 eligibility rules (frozen; see §5) | M7, M8 | computed daily at 00:30 UTC from data up to the end of the previous day |

**Time alignment (frozen):**
- Low-cost hour *t* is paired with CPCB label *t+1*. Gate 5 found this offset for 13 of 17 sensors, and it improves Kalman MAE in 9 of 10 pairs.
- Alignment *t ↔ t* is computed as a **sensitivity analysis only**.
- If iDSS or CPCB documentation later establishes the conventions, the protocol is amended. The pre-registered alignment remains the primary result.

## 3. Models (frozen configurations; `p1-configs/*.json`)

| ID | Model | Calibration data | Update policy |
|---|---|---|---|
| M0 | CPCB persistence at the station (last available value) | — | none |
| M1 | CPCB interpolation: inverse-distance of the **other two** stations' last available values | — | none |
| M2 | Operational CAMS, raw | — | none |
| M2c | CAMS with a static linear correction (fitted on 7 Oct – 30 Nov 2026 only) | Gate 4 | **frozen** |
| M3 | Raw low-cost city median | — | none |
| M4 | QA-screened low-cost city median (qa-basic 0.1.0) | — | none |
| M5 | Static calibration: per-network gain fitted on 7 Oct – 30 Nov 2026 pairs, **never updated** | Gate 4 | **frozen** |
| M6 | Adaptive calibration, all anchors: per-network gain = median log ratio over pairs within 2 km of a CPCB station, prior 7 days | rolling | **daily** at 00:30 UTC, past data only |
| M7 | **Eligibility-aware adaptive calibration (eligibility v1.1)**: as M6, but the network gain is the **reliability-weighted** median log ratio over anchors (weights from health evidence). It **drops only anchors classed `suspected_faulty` or `restricted`** that day. Clipped PM2.5 hours (e.g. Aurassure plateaus at 650–700) are flagged per hour instead of restricting the sensor. | rolling | daily |
| M8 | Calibrated spatial: M7 regional + neighbourhood residual (decorrelation length 9 km, shared fraction 0.35, from Gate 4 C8) | as M7 | daily (calibration); hourly (residual) |

**Leave-station-out for every model except M0:**
- The prediction for station S uses no data from S.
- It uses **no calibration pair whose nearest reference is S**.
- Three independent instances run (one per held-out station).
- Each M6–M8 output carries an 80% interval: split-conformal on the previous 14 days' **out-of-sample** residuals of that instance, recomputed daily.

**Updates allowed during P1:**
- only the daily refits defined above;
- no hyper-parameter, threshold, feature or eligibility-rule change.

## 4. Evaluation

**Population:**
- every (station, hour) in the P1 window where the CPCB value is QA ok, **and**
- the prediction line was committed **before** that CPCB value was stored (prediction time < the reference's `tx_from`).

Rows whose reference was already stored before the prediction are excluded from the primary analysis and counted. The **common population** is the rows where all compared models produced a value. Coverage is reported per model.

**Metrics:**
- MAE, bias, RMSE, R²;
- median absolute percentage error;
- 80% interval coverage and mean width;
- temporal stability: SD of daily bias, worst-week MAE.

**Strata, all reported:**
- station;
- network contributing to the calibration;
- ISO week;
- pollution regime (CPCB < 60, 60–90, 90–120, 120–250, > 250 µg/m³);
- reference availability (days since an eligible anchor was last paired);
- fire level (upwind index tertiles).

**Acceptance criteria** (judged at the end of week 8 on the full common population):

| Criterion | Threshold |
|---|---|
| A1 (H1) | M7 MAE < M1 MAE overall, **and** at ≥ 2 of 3 stations |
| A2 (H5) | M7/M8 80% coverage within 0.75–0.85 overall |
| A3 | M7 MAE ≤ 30 µg/m³ overall; bias within ±10 |
| A4 (H3) | M7 worst-week MAE ≤ M6 worst-week MAE |
| A5 | No single week where M7 MAE > 2 × M1 MAE (robustness) |
| A6 | Pipeline availability: predictions for ≥ 90% of hours |

Results are reported whether they pass or fail. **No criterion is changed after P1 starts.**

**Three stations only:**
- With three reference stations, spatial generalisation is tested at **three points**. Station-level conclusions have wide uncertainty.
- A weekly block bootstrap gives the confidence interval for each difference.
- All three stations are in the city centre (4.7–11.9 km apart). Performance at the edges of the area of interest is **not** tested.

## 5. Sensor eligibility (frozen)

The rules are in `eligibility_spec.md` / `eligibility.py` (rules 1.0.0), with **v1.1** for P1 (§3, M7).

The retrospective test of v1.0 (`eligibility/eligibility_report.md`) found:
- **Hard gating beats using all anchors** (spatial MAE 26.7 vs 34.9) but **loses to reliability weighting** (25.6) and to the hand exclusion (25.7).
- The stricter checks also rejected good anchors. Clipping at 650–700 and timing lags left the network without anchors for days.

v1.1 adopts the report's recommendation **before** any December data exists. P1 is therefore its first untuned test.

**Disclosure:** the rules contain no sensor ids, but they were written knowing from Gate 4 that `ehaej1m3` was suspect. The rules class it as never `anchor_eligible` from August: `restricted` from 22 Aug (×0.35–0.46 of its peers, with no CPCB data used), then `suspected_faulty` from 17 Oct.

The v1.0 rules were defined on Aug–Oct 2026 data and not tuned on November. Each day the assessment is computed from data up to the end of the previous day. Classes:
- reference anchor;
- anchor eligible;
- transfer eligible;
- spatial eligible;
- restricted;
- observation only;
- suspected faulty;
- insufficient evidence.

Every assessment carries its reasons and evidence. **No sensor is excluded by hand.** `ehaej1m3` is treated like every other sensor and listed as a verification case.

## 6. Missing data

- Hours with no CPCB truth are not evaluated.
- A model that cannot produce a value (too few eligible sensors, under 5 QA-ok sensors) records `null` with a reason.
- Nulls are **never imputed** for scoring; coverage shows them.
- Ingestion gaps are recorded from kanpur-idss's `RESULT.assurance`.
- Back-filled data is never used to revise a committed prediction.

## 7. Synthetic fault injection (during P1)

- Once a week, a **parallel shadow copy** of M6 and M7 runs with a synthetic fault injected into one randomly chosen eligible anchor. The seed is fixed per week, and the schedule and seeds are pre-generated now.
- Faults: gain ×0.4, gain ×2, drift 2%/day, timing shift +1 h, frozen.
- It is reported as "contamination robustness". **The injected copy never affects the primary predictions.**

## 8. Isolation (no actionable outputs)

The P1 runner:
- reads the registry **read-only**;
- writes **only** to an append-only prediction log on `/data/p1/` (with a sha256 chain), never to the registry. So it emits no events, and no subscription can match.

The runner has no kernel or network credentials. **Before and every week**, tests verify:
- **0** registry writes by the runner;
- the kmc subscription count is unchanged;
- **0** new `platform.case`, `platform.task` or `platform.inbox_item` records attributable to air outputs;
- prediction time is earlier than reference availability for scored rows.

Details: `shadow-pipeline.md`.

## 9. Stop conditions and failure handling

| Condition | Action |
|---|---|
| Any registry write, case, task or Inbox item attributable to P1 | **Stop immediately.** Report within 24 h. |
| Ingestion completeness < 70% for 48 h (iDSS outage) | Pause scoring for those hours. Report. Continue when data returns. The window is extended only by a dated amendment. |
| CPCB outage at a station > 7 days | Continue. Report that station separately. |
| Runner failure > 6 h | Restart. Hours with no committed prediction count as unavailable (A6). |
| A security fix or platform change that alters the data path | Record a dated note. No model change. |

## 10. Reporting

- **Weekly:** the scientific report (metrics by strata, fault-injection results, eligibility changes and their reasons) and the operational report (availability, ingestion completeness, isolation test results). Neither changes the criteria.
- **End of P1:** a comparative evaluation against A1–A6, unresolved uncertainties, recommended models, calibration validity limits, a proposed inspection strategy, and the evidence for and against operational deployment.

## 11. Preconditions to start (checklist)

1. Kanpur hourly ingestion enabled (kanpur-admin runs `tools/kanpur/p1-ingestion-kmc.json`), and 1–20 December backfilled.
2. Eligibility rules and configs frozen at a commit (this protocol, `p1-configs/`, `eligibility.py`).
3. The P1 runner installed, with its isolation tests passing on a 24-hour dry run.
4. The protocol approved by you.
