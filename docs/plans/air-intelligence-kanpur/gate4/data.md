# Gate 4, workstream B: data integration and assurance

## B1. Final historical reconciliation (`b1_reconciliation/`)

**Sources compared:**
- the original registry (pre-recovery, `aq-out2`);
- the recovered registry (`aq-snap-v2…`);
- the research workbook (iDSS "port 4001" export);
- the expected inventory: every hour between a sensor's first and last reading in any source.

Hours are sensor-hours with PM2.5 present. Research hours are aligned **approximately**: an IST clock hour is [h:30, h+1:30) UTC.

**The three measures, by network** (1 Aug – 30 Nov 2026):

| Network | Expected | Registry before | Registry after | Research | Any source | QA ok | **Ingestion** before → after | **Source** (live API) | **Source** (any upstream) | **Analytical** (QA ok / expected) |
|---|---|---|---|---|---|---|---|---|---|---|
| Airveda | 150,433 | 67,556 | 69,464 | 112,060 | 112,975 | 65,312 | 0.97 → **1.00** | **0.46** | 0.75 | 0.43 |
| Aurassure | 137,388 | 76,361 | 102,164 | 102,241 | 108,441 | 98,821 | **0.75 → 1.00** | 0.74 | 0.79 | 0.72 |
| Atmos | 2,928 | 2,583 | 2,742 | 2,784 | 2,811 | 2,736 | 0.94 → 1.00 | 0.94 | 0.96 | 0.93 |
| CPCB (caaqms) | 3,926 | 3,527 | 3,527 | 3,295 | 3,639 | 3,484 | 1.00 → 1.00 | 0.90 | 0.93 | 0.89 |
| Unplaced sensors (6) | 4,753 | 0 | 0 | 2,099 | 2,099 | 0 | n/a (dropped by design) | 0 | 0.44 | 0 |

**How the measures are defined:**
- **Ingestion completeness** = registry ÷ what the live API returns. "After = 1.00" rests on the Gate 3 recovery: every window was requested, with 0 errors and 0 open gaps. PR #92's per-run `assurance` block will measure it on every future run.
- **Source completeness** = what upstream holds ÷ expected.
- **Analytical completeness** = QA-usable ÷ expected.
- Every pre-recovery record is present after recovery: 0 rows exist only in the pre-recovery snapshot.

**By month:**
- Aurassure ingestion in September was **0.40** before recovery and 1.00 after.
- **Airveda's live-API source completeness falls to 0.54 in October and 0.00 in November.** The research export still holds 0.81 and 0.79 of the expected hours for those months.

**Remaining discrepancies, by reason** (`b1_research_only_by_sensor.csv` lists them per sensor):

| Reason | Hours | Who can close it |
|---|---|---|
| Airveda PM after ~26 Oct exists only in the 4001 snapshot | **36,274** | iDSS snapshot request (KMC), or the governed import |
| Absent from the live API at other times (retried during recovery; snapshot-only) | Airveda 6,310 · Aurassure 2,191 · CPCB 71 · Atmos 36 | Same |
| Window offset: the registry holds the neighbouring UTC hour (IST half-hour alignment, sparse sub-hourly samples) | Aurassure 4,086 · Airveda 927 · CPCB 41 · Atmos 33 | Not missing. A labelling difference (B2). |
| Unplaced sensors: not listed by `/sensors`, so the driver cannot place them | 2,099 (6 sensors, Aug–Sep) | `air.sensor_reading` 0.4.0 + `air.sensor` location history + driver 0.2.5 |
| Registry-only, with no research row | Aurassure 1,043 · CPCB 263 · Airveda 82 · Atmos 20 | The research export is incomplete there; the registry is authoritative |

**Other inventory facts:**
- **18 sensors stopped reporting** before 23 November: 7 Airveda, 6 Aurassure, 5 unplaced. They are listed in `b1_results.json` and are inspection candidates (C8).

**Analytical sufficiency:**

| Task | Measure | Result |
|---|---|---|
| City map | Hours with ≥ 30 QA-ok low-cost sensors | Aug 84%, Sep 98%, Oct 97%, Nov 90% |
| Regional evaluation | Hours with ≥ 2 CPCB stations | Oct 72%, Nov 94% |
| Calibration | Hours with at least one paired sensor within 2 km and CPCB | Oct 73%, Nov 90% |

Airveda calibration in November is possible **only** with the research export.

**Still open:** the iDSS 4001 snapshot request, to be issued by KMC (drafted at Gate 3, `gate3/proposals.md` §1). If it is refused, a governed import of the workbook as a **separate labelled source**: never merged, never re-binned, and no authoritative record overwritten (`gate3/proposals.md` §2).

## B2. Timestamp and aggregation semantics

**Status:** the hypothesis is unchanged. Both sources carry the same upstream readings, labelled differently:
- the research export labels by the **end of the IST clock hour**;
- the registry labels by the **start of the UTC hour**.
- Aurassure differs in aggregation: several samples per hour in the snapshot, one in the live API.

New supporting evidence at Gate 4:
- **About 5,100 research-only and registry-only hours are a neighbouring-hour offset.** They are not missing data (B1).
- **C6 found 7 sensors with a recurring ±1 h lag** against their peers, consistent with mixed start and end labelling.

**Confirmation needs driver 0.2.4 installed** (PR #92 is merged). One `IDSS_DIAG` run then reports the raw timestamp formats, minute and second of hour, and samples per sensor-hour. Together with the vendor and iDSS documentation requested (R1.3), that establishes:
- the observation time;
- the window start and end;
- the label convention;
- the aggregation method;
- the number of samples;
- when the data becomes available;
- the timezone.

The request window is **not** treated as the observation window.

**Effect on evaluation** (measured at Gate 4, C3): the same sensor calibrated against CPCB within each source gives Kalman MAEs that differ by about 2.5 µg/m³ or less between the registry and the research export:
- `zqqzb912`: 14.9 vs 16.5;
- `uxzo74li`: 15.6 vs 17.8;
- `3c59flib`: 8.9 vs 8.4;
- `u0qnqbmy`: 9.4 vs 8.4.

There is no consistent direction. So the labelling and aggregation difference matters less than calibration drift, **as long as each source is paired with the reference from the same source**. Mixing sources within a pair would add a half-hour misalignment; C3 never does this.

## B3. Immutable analytical datasets

| Dataset | Built | Rows (G2) | Files verified against SHA256SUMS today | Lineage in `manifest.json` |
|---|---|---|---|---|
| `aq-out2` (v1, pre-recovery) | 2026-12-20 07:06 UTC | 154,236 | 13 / 13 OK | builder `aq-build 0.2.0` + code sha256; input export hashes; QA spec version and rules; fire config; leave-out policies; feature groups; AOI; period; exclusions; row counts; timings |
| `aq-snap-v2-post-recovery-20261220` (v2) | 2026-12-20 10:23 UTC | 182,824 | 12 / 12 OK | same |

**Per-row fields:**
- source record references (`record_id`, `record_version` in `qa_readings`);
- quality flags (`qa_pm25`, `qa_flags`, `qa_weight`);
- spatial resolution (point + H3 res 9; grid res 8);
- temporal resolution and aggregation (`obs_window_*`, `obs_aggregation`, `obs_sample_count`);
- the source system for the research export.

**Availability constraints** are now stated per feature group in `DATA_BRIEF.md`, and used in C2 to keep operational and retrospective models apart:
- CAMS: available in real time (forecast) or ~5 days late (reanalysis);
- ERA5: about 5 days late;
- FIRMS: about 3 hours;
- iDSS: real time;
- the research export: retrospective.

**Experiments re-run on identical populations:**
- Gate 3 compared v1 and v2 on common populations (`gate3/results/compare_v1_v2.json`).
- Gate 4 experiments use v2 only, with population hashes in each scored result.

## B4. Continuous data assurance (generic)

1. **Per-run counts, now:** `kanpur-idss` 0.2.4 emits them per source in `RESULT.assurance`: expected, received, new, existing, missing, completeness, rejected values, unplaced rows and sensors, gaps.
2. **Generic records:** `platform.ingestion_run` and `platform.ingestion_gap` 0.1.0 (`platform-ingestion-0.1.json`). Any driver writes them through `ctx.ingestion_report()`. They keep apart:
   - **ingestion failure** (we failed to fetch);
   - **source unavailable** (upstream lacks it);
   - **sensor silent** (the entity stopped);
   - unknown.
3. **Delayed and duplicate observations** are counted per run.
4. **Recovery attempts** are versions of the gap record.
5. **Completeness** is reported by entity, source and period.
6. **Telling an ingestion problem from a sensor fault from upstream unavailability**, in order:
   - a source error or 429 means ingestion;
   - an empty source response for a sensor that other sources (the research export) still hold means source unavailable;
   - an empty response with no data anywhere and peers reporting means sensor silent, which feeds C6's missing and delayed detector.
7. **Delivery** (each step needs governance):
   - record types;
   - the SDK helper and self-pacing `ctx.fetch`;
   - "continue / retry gaps" in the scheduler;
   - a completeness view in the Data app;
   - then FIRMS, ERA5, CAMS and OpenAQ adopt it.
