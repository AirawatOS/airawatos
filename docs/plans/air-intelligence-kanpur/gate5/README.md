# Air Intelligence (Kanpur): Gate 5 pack (preparation for P1)

Status, 20 December 2026:
- **Nothing officer-facing is active.**
- No kernel or network deployment has been made.
- Staging changes are in PQ-561.

## The nine deliverables

| # | Deliverable | Where | Status |
|---|---|---|---|
| 1 | Frozen prospective validation protocol | `p1-protocol.md` | **Draft, ready to freeze on your approval** |
| 2 | Model and feature configuration inventory | `p1_models.json`, `p1-runner/p1runner/config/` | Done (frozen values: M5 gains, M2c CAMS correction, M6–M8 parameters, intervals, QA, fault schedule) |
| 3 | Calibration eligibility specification | `eligibility/` (rules 1.0.0 + v1.1 for P1) | Done |
| 4 | Shadow pipeline and isolation tests | `p1-runner/` (24 tests pass; November replay) | Built and tested locally. **Container not yet built on staging.** |
| 5 | Revised architecture | `architecture.md` | Done |
| 6 | Tenant isolation remediation plan | `security-tenant-isolation.md`, PR #94 | Investigated; fix ready, **not deployed** |
| 7 | Off-host backup evidence, or outstanding dependencies | `backup-offhost.md` | Nightly local backup + alert live. **Off-host: waiting on your bucket and key.** |
| 8 | Governed schema approval status | below | **None of the proposed types are filed yet** |
| 9 | Data request and field-validation plans | `data-requests-and-field-validation.md` | Done, for KMC to issue |

Supporting research: `health/` (observation model, drift and aggregator experiments), `eligibility/`.

## New findings since Gate 4

1. **Timing.**
   - Live-API Airveda and Aurassure values are one value per sensor-hour, stamped on the UTC hour.
   - Their hour *t* matches CPCB's hour *t+1*: 13 of 17 sensors, confirmed by the daily-cycle comparison. Kalman calibration improves in 9 of 10 pairs with that alignment.
   - **Atmos timestamps are about 5 h off.** Its daily cycle matches CPCB only when shifted. Atmos is excluded from P1 until resolved.
   - Registry Aurassure was 1 h late until 21 August.
   - On 14–15 October both vendors stopped matching the research export value-for-value. Questions for iDSS.
2. **26 October:** every Airveda channel stops at 05:00 UTC in the live API, while the research export continues. This is a delivery problem (iDSS or our ingestion), not the instruments.
3. **The 3 November step:**
   - both vendors step +0.55–0.62 log against CPCB in the same hour, in both delivery paths;
   - neither vendor steps against the other, and neither CPCB nor CAMS steps;
   - it builds over about 12 h as upwind fire power rises.
   That points more to smoke changing the sensors' response than to an iDSS change. **Still not established.**
4. **Adaptive calibration hides drift.**
   - Kalman hides 99% of a multiplicative drift; rolling 7-day calibration hides 85%.
   - The separate raw-vs-peer detector catches 26–90% of drifts at 0.25–4 %/day (17–23 days to detect). 8% of unchanged sensor-days alarm, so alarms need review rather than action.
5. **Eligibility.**
   - Hard gating beats using all anchors (spatial MAE 26.7 vs 34.9) but loses to reliability weighting (25.6). P1 uses v1.1: weighting, dropping only suspected-faulty and restricted anchors.
   - The rules class `ehaej1m3` as never eligible from August, without CPCB data.
   - **A field check is needed.** It correlates only 0.09 with its own vendor's peers.
6. **Tenant isolation:**
   - **Cross-tenant credential use happened** in August–September. bmc's road driver wrote 308,851 records into five other tenants, and a run attributed to the `airawat` install wrote kmc document embeddings.
   - **No current enabled trigger is exposed.** A tenant admin's Run now and the knowledge pipeline still are, until PR #94 is deployed.

## P1 runner: November replay (a test of the machinery, not a P1 result)

Hour-by-hour replay of 15 Oct – 30 Nov, with simulated arrival times. 1,906 common station-hours, leave-station-out.

| Model | MAE | Bias | 80% coverage |
|---|---|---|---|
| M8 calibrated spatial | **25.3** | −7.9 | 0.84 |
| M7 eligibility-aware (v1.1) | 26.9 | −4.7 | 0.84 |
| M1 CPCB interpolation (other 2 stations) | 30.7 | +5.1 | — |
| M2c CAMS corrected (in-sample) | 30.7 | | |
| M5 static calibration (in-sample) | 42.7 | | |
| M6 adaptive, all anchors | 43.6 | +18.4 | |
| M0 CPCB persistence (at station; not spatial) | 12.0 | | |

- **Replay checks:** A1–A5 pass. A6 is 663 of 720 hours; the gaps are the snapshot's ingestion gaps.
- **The M7 vs M1 difference is not yet significant:** 95% CI −7.8 to +1.7. Only about 5 weeks of data, which is why P1 runs 8 weeks.
- **No leakage:**
  - no input stored after the prediction;
  - the truth always arrives after the prediction;
  - held-out stations are never used.
- **Isolation:** no network imports, writes only to its output folder, and a hash chain that detects edits and deletions.

**Interpretations to confirm before freezing** (recorded in `p1-runner/p1runner/config/p1_runner_config.json`):
1. M7's weighted median is computed over pooled pairs. The offline experiment used a weighted mean.
2. Clip plateau = at least 3 h at or above 650, flat within 2%.
3. Each station's intervals use that station's own **past** reference values. Point predictions never do.
4. A low-cost outage removes all models for that hour.
5. CPCB inputs may be at most 24 h old; CAMS at most 6 h.

## Governed record types: status

All proposals are prepared as manifests (ops repo `tenant-bootstrap/manifests/`). **None are filed.** On staging today: `air.sensor_reading` 0.3.0, `air.quality` 0.1.0, `intelligence.eval_*` 0.2.0.

| Proposal | Manifest | Owner |
|---|---|---|
| `air.sensor_reading` 0.4.0 (unplaced, window, available_at, location_ref) | `air-sensor-reading-0.4.json` | air domain |
| `air.sensor` (typed location history), `air.quality` 0.2, `air.sensor_assessment`, `air.sensor_profile`, `air.diagnosis`, `air.field_report` | `air-intelligence-0.2.json` | air domain |
| `platform.ingestion_run`, `platform.ingestion_gap` | `platform-ingestion-0.1.json` | platform domain |
| `intelligence.eval_run/result` 0.3, `intelligence.dataset`, `intelligence.model` | `intelligence-model-lab-0.3.json` | intelligence domain |
| `governance.recommendation` 0.2 | `governance-recommendation-0.2.json` | governance domain |

P1 does not need them: it writes only to its own log. Moving outputs into the platform after P1 does.

## To start P1

1. **You** approve `p1-protocol.md` and the five interpretations above. I then freeze them at a commit.
2. **kanpur-admin** runs `bash tools/kanpur/stage0.sh kmc kanpur-admin p1-ingestion-kmc.json`. This creates 4 schedules: iDSS hourly, CAMS hourly, FIRMS every 3 h, ERA5 daily. I then backfill 1–20 December.
3. **I** build the runner image on staging and re-run the tests inside it. I install the hourly extract and run timer (read-only database extract, container with `--network none`), and run it **24 hours dry**, checking the isolation tests.
4. Week 1 starts. Weekly reports follow; the criteria are unchanged.
