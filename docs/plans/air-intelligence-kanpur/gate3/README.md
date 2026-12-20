# Air Intelligence for Kanpur: Gate 3 review pack

Date: 2026-12-20. Ops log: PQ-550 to PQ-558. Nothing officer-facing has been activated.

| # | Deliverable | Status / where |
|---|---|---|
| 1 | Full-period recovery and completeness report | Done: §1; `results/completeness_sensor_day.csv`, `results/missing_periods.csv` |
| 2 | Unresolved gaps and their causes | §2 |
| 3 | Timestamp and aggregation semantics | §3 (strong hypothesis; upstream confirmation via driver 0.2.4 DIAG, PR #92) |
| 4 | Sensor metadata reconciliation | §4; `proposals.md` §3 |
| 5 | Versioned integrated datasets | §5; snapshot `v2-post-recovery-20261220` (`results/datasets-manifest-v2.json`, `SHA256SUMS`) |
| 6 | Revised regional analysis | §6 |
| 7 | Dynamic calibration experiments | §7 |
| 8 | Updated model comparison | §6–§7; `results/compare_v1_v2.json` |
| 9 | Platform lifecycle fixes | PR #91 (uninstall) + routing root cause (`proposals.md` §5) |
| 10 | Storage, backup and recovery | Done: data volume in use (§8); plan in `storage-backup-recovery.md` |

## 1. Recovery and completeness

**How:** kanpur-idss 0.2.3 with `ONLY_MISSING`, run in stages:
- 1 day (10 Sep), then a week (8–14 Sep), each fully verified;
- then the full period (08:37–09:58 UTC), as checkpointed, resumable runs.

Requests were paced under the broker limit, with 2 bounded gap rounds and a disk guard (stop below 8 GB).

**Before the full write:**
- a targeted snapshot of Kanpur's readings (159,648 rows, sha256 recorded, off-host);
- a rollback-by-id list (`tools/kanpur/rollback-20261220T080000.txt`, 28,588 ids).

**Result:**
- **28,588 sensor-hours recovered.** All are version 1. **0 gaps, 0 unresolved, 0 write errors.**
- Kanpur's iDSS readings went from **154,236 to 182,824**.

**Checks (week sample):**
- **Preservation:** 7,329/7,329 pre-existing records were byte-identical (version and content).
- **Idempotency:** a re-run wrote 0 records.
- **Windows:** 100% correct.
- **Values against the research workbook:** r 1.000, 98% identical.

**Completeness against the research workbook** (sensor-hours present in both / research-only):

| Network | Before | After | Still research-only |
|---|---|---|---|
| Aurassure | 71,375 / 30,866 | 95,964 / **6,277** | Scattered hours (111 periods ≥ 6 h, 1,860 h) |
| Airveda | 66,686 / 45,374 (incl. 30,204 in Nov) | 68,549 / **43,511 (incl. 30,204 in Nov)** | Late October and all of November: **not in the live API** |
| Atmos | 2,556 / 228 | 2,715 / **69** | |
| CPCB | 3,183 / 112 | 3,183 / 112 | Within the research file's 30-min window offset |
| Sensors not in the registry | 0 / 2,099 | 0 / 2,099 | Unplaceable (§4) |

**Missing periods of ≥ 6 h:** 1,877 (72,902 h) → **959 (46,194 h)**, of which **Airveda is 42,153 h**.

## 2. Unresolved gaps and their causes

| Gap | Hours | Cause | Next step |
|---|---|---|---|
| Airveda, ~20 Oct → 30 Nov | ≈ 42,100 | **The live iDSS API has no Airveda PM readings** (DIAG 10 Nov: `source=airveda` 0 rows; `sensorType=airveda` only `aws_wind_interp`). The research workbook has them, from the separate "port 4001 historical snapshot". | iDSS request (`proposals.md` §1). If refused, a governed import (§2 there). The live API is **not** queried again. |
| 6 unlisted sensors | 2,099 + part of the above | Absent from `/sensors`, even with `isActive=false` | Location history from the research metadata (unverified), and the iDSS request R1.3 |
| Aurassure, scattered | ~1,860 h in periods + single hours | The live API returns fewer sub-hourly samples than the snapshot (one an hour). Some hours fall in the 30-min window offset. | Accept, or get them through the snapshot |
| 5–9 Aug (all networks) | ~120 h | No data in either source (6–8 Aug) or in the live API (5, 9, 10 Aug) | Ask iDSS |

## 3. Timestamp and aggregation semantics

**Evidence:**
- **(a) Upstream sampling:** live-API low-cost samples are stamped **on the UTC hour**. In DIAG, each day's first and last samples were at :00, and the low-cost networks send about 1 sample per sensor-hour; CPCB sends about 2.
- **(b) Best alignment:** registry UTC hour H matches the research row labelled IST time H+06:00, which is UTC H:30 (r 0.988, against 0.941 for the other alignment).
- **(c) Airveda:** 90% identical. Aurassure: only 41% identical, with fractional research values (means of several samples).

**Most likely explanation:**
- **Different labelling conventions on the same upstream data:**
  - The research export labels each value by the **end** of its IST clock hour, so a 00:00 UTC (05:30 IST) sample falls in (05:00, 06:00] and is labelled 06:00 IST.
  - The registry labels by the **start** of the UTC hour.
- **Different sample density:**
  - The snapshot holds **sub-hourly Aurassure samples**, which it averages; the live API gives one an hour, so the values differ.
  - Airveda is one sample an hour in both, so the values are identical.

**It is not a timezone conversion without re-aggregation, and it is not the same window.**

**Status:** a strong, evidence-based hypothesis. kanpur-idss 0.2.4's DIAG (PR #92) reports the minute-of-hour and samples-per-sensor-hour histograms that confirm (a) from upstream data. iDSS request R1.3 confirms (b) and (c) from their side.

**Handling until then:**
- the two sources stay separate, each with its own window fields;
- any comparison is labelled approximate;
- nothing is re-binned.

## 4. Sensor metadata reconciliation

- **Registry and research workbook:** all 115 shared sensors have identical coordinates (within 1e-4°).
- **Six ids have readings but aren't in iDSS `/sensors`:** `1203260082`, `1203260122`, `1204260013`, `5IBEQ5HV`, `QVIX68VS` and `ZNHFRNY3`.
  - The research metadata has coordinates for five of them (not `QVIX68VS`).
  - Most stop reporting in mid-September.
- **Proposal:** `air.sensor` with a **time-bounded location history** recording each location's source and whether it's verified. Readings are joined to locations by time, never placed by guesswork, and never dropped for lacking a location. This needs `air.sensor_reading` 0.4.0 with `space` optional and an `unplaced` quality flag (`proposals.md` §3).

## 5. Versioned datasets

**`v2-post-recovery-20261220`:** built from a fresh export (`retracted=false`) by builder 0.2.0, with window provenance.

| Table | Rows |
|---|---|
| G2 (sensor-hour) | 182,824 |
| G1 (context) | 26,352 |
| G3 (res 8) | 3.46M |
| Research source (kept separate) | — |

- **QA:** 170,353 OK, 6,046 suspect, 1,498 reject, 4,927 missing.
- **Build:** 43 s, 1.4 GB peak memory, 58 MB of Parquet.
- **Tests:** 7/7 pass.
- **Integrity:** file hashes in `SHA256SUMS`. The previous snapshot `v1` (`aq-out2`, pre-recovery) is kept for comparison.

## 6. Regional and baseline results, before → after recovery

**MAE, common populations** (`results/compare_v1_v2.json`).

**Against CPCB, regional baselines** (train Oct, test Nov; 3 stations):

| Model | v1 | v2 | Leave-station-out (v2) |
|---|---|---|---|
| Persistence 1 h | 11.5 | 11.8 | 11.8 |
| Climatology | 29.3 | 31.5 | 33.8 |
| CAMS raw | 48.2 | 47.3 | 47.3 |
| CAMS calibrated | 38.7 | 38.7 | 40.2 |
| CAMS + ERA5 | 26.7 | **28.5** | 29.5 |
| + fire | 26.7 | 28.3 | 29.2 |
| Low-cost cohort, raw | 198.1 | 201.1 | 201.1 |
| Low-cost cohort, calibrated | 37.2 | 37.4 | 37.4 |

**Agreement with low-cost sensors** (train Aug–Sep, test Nov):
- the common population grew from **8,790 to 11,259**;
- city median 74.0 → 76.5; sensor-ratio model 60.5 → 59.4.

**What changed:**
- The recovery mostly added Aurassure hours, so **network composition shifted towards Aurassure**. November's low-cost mean rose from 244 to **280** µg/m³ (Aurassure only), against CPCB 76.
- **The ranking of models is unchanged.** Errors moved by ≤ 2–3 µg/m³. The Gate 2 conclusions hold:
  - CAMS + ERA5 is the best regional estimate in hindsight;
  - calibrated low-cost data is competitive with CAMS;
  - raw low-cost data is unusable as ambient.
- **Fire adds ≤ 0.2 MAE.** This is not a fire share.

## 7. Dynamic calibration (out-of-sample; truth CPCB; `results/dyn_calib.json`)

Every prediction uses only data from before it, and the reference value updates a model only after it has been scored.

| Pair (source) | Raw MAE | Static | Rolling 7 d | EW (3 d) | **Kalman** | Kalman 80% cover |
|---|---|---|---|---|---|---|
| Airveda 16 m from FTI (G, Oct) | 75.3 | 15.2 | 13.8 | — | **13.2** | 0.64 |
| Airveda 16 m from FTI (R, Oct–Nov) | 194.2 | 61.8 | 16.4 | 16.6 | **14.7** | 0.62 |
| Aurassure 1.2 km from FTI (G) | 158.2 | 27.8 | 18.2 | — | **14.9** | 0.57 |
| Aurassure, co-location site, 1.7 km from NSI (G) | 196.5 | 47.3 | 15.4 | — | **8.9** | 0.81 |
| Airveda, co-location site (R) | 134.1 | 52.7 | 15.8 | 15.1 | **9.6** | 0.76 |

**How the response changes over time:**
- **One common change point, 3 November**, in every pair, both networks and both sources: the sensor/CPCB ratio goes from about 2.1–2.5 to **4.5–5.2**.
- **CPCB/CAMS stays about 0.6–1.2 across that date, so the reference didn't change.** The step coincides with the jump from a clean, humid spell (30 Oct – 2 Nov, RH 84–89%, CPCB 7–22) to the burning-season regime (CPCB 90–105).
- The response is therefore **concentration- and regime-dependent**, consistent with the co-location finding (the ratio rises with concentration).
- **How much the environment explains:** daily log ratio ~ RH + T + BLH + level gives R² 0.59–0.73; adding a trend gives 0.73–0.89. A residual drift remains (≈ 3–6% a day).

**Conclusions:**
1. **A static calibration fails** within weeks (bias +44 to +56 in November).
2. **A state-space (Kalman) calibration** keeps bias near 0 and has the lowest MAE. It **needs ongoing reference data**, so it applies only to sensors paired with a reference.
3. **For unpaired sensors**, the transferable part is the **concentration/regime dependence**, plus a network-level drift learnt from the paired ones. That is the next experiment, with validity limits enforced.
4. **The intervals still under-cover** (0.57–0.81 against 0.80). Conformal re-calibration on recent residuals is next.

**Data note:** the co-location site's Airveda units reach November only in the research source (R). Those results are labelled R and kept apart from G.

## 8. Storage (done today)

- **A 300 GB volume** is mounted at `/data`, formatted XFS, in fstab with `nofail`.
- **The database (69 GB) and filestore (14 GB) now run from `/data`** via bind mounts, after a **~3-minute cutover**:
  - copies verified identical;
  - counts identical before and after;
  - Vault unsealed;
  - sign-in 200;
  - scheduler reloaded (47 schedules);
  - a broker run returned 200.
- **The old copies are kept for rollback** until the owner approves deleting them (~83 GB back on the root disk).
- **Still to arrange:** nightly off-host backups and a tested restore (`storage-backup-recovery.md`).

## Open items for the owner
1. **The iDSS snapshot request** (`proposals.md` §1): KMC to issue.
2. **Approve:**
   - the `air.sensor_reading` 0.4.0 direction (optional `space` + `unplaced`);
   - the `platform.ingestion_run` and `platform.ingestion_gap` record types.
3. **PR #92** (driver 0.2.4, assurance + timestamp diagnostics): merge, then publish and install, so that §3 can be confirmed.
4. **PR #91** (uninstall lifecycle): a separate review; deployment to be scheduled.
5. **The isolated routing test** (`proposals.md` §5), run by kanpur-admin.
6. **Delete the pre-move volume copies** after a day of normal running.
7. **Backups:** provision off-host backup storage.
