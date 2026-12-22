# Air Intelligence S1–S3: integrated validation (staging, airawatdeveloper)

**Date:** 2026-12-21, 09:51–14:00 UTC. **Organisation:** airawatdeveloper only. No schedules were created. Nothing was
deleted, retracted or overwritten. No service was restarted by this work.

## Summary

1. **S1 and S2 run on staging.** Each S2 engine on staging gives the **same output as the frozen P1 code** on the same
   inputs: 102/102 eligibility assessments and 4/4 network gains per day, on 10 and 11 Nov.
2. **S3 cannot run on staging.**
   - Its input reads go through the kernel's all-tenant slow path. That path fails on `air.quality` (about 4.0 M versions
     staging-wide): TimeoutError on one run, `temp_file_limit` exceeded on the next.
   - S3 waits for the kernel's time-range push-down; an ADR is needed.
   - S3 was therefore **computed locally** from an export of airawatdeveloper's actual inputs. There it equals the frozen
     runner exactly: 3,465 lines, 0 differences, two-sided.
3. **A retrospective run with an availability override is not equivalent to a prospective run.**
   - Moving the daily cut does not move the hourly availability that the detectors see.
   - Every backfilled row still counts as stored on 21 Dec, so alarm evidence is lost. About 10 % of eligibility classes
     differ, and the M7 aurassure gain differs by 7 % (log gain 1.312 vs 1.379).
   - **Such overrides must never be permitted in P1.** The frozen P1 runner has no override path. The S2/S3 engines
     accepted the override silently (a fix is in a separate PR).
4. **Kernel load.** Each S2 run on staging raised kernel latency p95 from 15 ms to 1.9–3.5 s, and kernel memory from
   260 MiB to 1.0–2.8 GiB. kmc's hourly run and the P1 dry-run were not affected.

## Run modes

Every run, record and table below states its mode.

| Mode | What it means | Where |
|---|---|---|
| **PROSPECTIVE (staging)** | default configuration, wall-clock NOW, inputs read as known at the cut or NOW | calibration-eligibility DAY 2026-12-21; air-regional-estimate at NOW (twice) |
| **RETROSPECTIVE (staging)** | `CONFIG_OVERRIDES {"refit_after_utc_minutes": N}` moves the daily cut to 2026-12-21T11:15Z, past today's storage time of the backfilled data. The records show it only through `prov.as_of` (2026-12-21T11:15Z) and a non-default `config_sha256`; they carry **no explicit "retrospective" label** (a finding) | S2 for 10, 11 and 12 Nov |
| **LOCAL, simulated prospective** | engines run on this machine against an export of airawatdeveloper's actual inputs. Availability is the live one (low-cost observed + 85 min, reference + 80 min, CAMS + 10 min, the P1 replay convention); S2 at D 00:30, S3 at NOW, default availability rules. One labelled configuration override: S2 `leave_reference_out` = the three CPCB stations, as the frozen runner computes them. **Not produced on staging** | S2 27 Oct–12 Nov; S3 28 Oct–12 Nov; Explorer demo |
| **REFERENCE** | the frozen P1 runner (`gate5/p1-runner`, unmodified), run locally: (a) its refit on the same inputs; (b) its full replay (`tools/replay.py`) on a snapshot-shaped copy of airawatdeveloper's data, 27 Oct 00:30–12 Nov 00:30 (126 s); (c) the existing v3-snapshot replay (`g7-replay-v3`) | equivalence |

## Component dependencies

```mermaid
flowchart LR
  IDSS[(iDSS API)] -->|broker egress, org login| KI[kanpur-idss 0.2.5]
  OM[(Open-Meteo CAMS)] --> CR[cams-regional 0.3.0]
  KI --> RD[air.sensor_reading 0.4.0]
  KI --> IR[platform.ingestion_run / gap / attempt 0.1.0]
  KI --> SN[/sensors snapshot file/]
  SN --> SR[sensor-registry 0.2.2] --> AS[air.sensor 0.1.0]
  AS -->|PLACE_FROM_HISTORY| KI
  RD --> QA[aq-qa 0.2.0] --> OF[flag file + manifest; air.observation_flags 0.1.0]
  CR --> CC[cell.cams]
  RD --> SH[sensor-health 0.1.0]
  CC --> SH
  RD --> CE[calibration-eligibility 0.1.0]
  SH --> HA[air.sensor_assessment health]
  CE --> EA[air.sensor_assessment eligibility]
  EA --> SC[sensor-calibration 0.1.0]
  RD --> SC
  SC --> SP[air.sensor_profile calibration]
  RD & SP & EA & HA & CC --> RE[air-regional-estimate 0.1.1]
  RD & SP & EA & HA & CC --> AI[air-interpolation 0.3.1]
  RE --> AQ[air.quality 0.3.0 regional + reference_point]
  AI --> AQ2[air.quality grid_summary + reference_point; hourly grid files]
  AQ & AQ2 & RD & SP & HA --> EX[Air Explorer estimates page 0.3.0, read-only]
```

### Installation sequence (as done on staging)

1. File the record types: platform.ingestion_run / _gap / _attempt 0.1.0, air.sensor 0.1.0, air.sensor_reading 0.4.0,
   air.observation_flags 0.1.0, air.sensor_assessment 0.2.0, air.sensor_profile 0.2.0, air.quality 0.3.0 and
   cell.cams 0.1.0. All were checked `active`.
2. Add the SDK `aos/assurance.py` to the in-process SDK (PQ-565). Upgrade and certify the modelling runtime 0.3.0
   (PQ-572).
3. Install in airawatdeveloper, in this order:
   - kanpur-idss 0.2.5, with the organisation's own iDSS login;
   - sensor-registry 0.2.2;
   - aq-qa 0.2.0;
   - cams-regional 0.3.0;
   - sensor-health, calibration-eligibility and sensor-calibration 0.1.0;
   - air-regional-estimate 0.1.1 and air-interpolation 0.3.1.

   All were checked read-only in the kernel's `installed` store.
4. Air Explorer 0.3.0 is not published, pending PR #111.
5. Daily order:
   - ingestion hourly;
   - registry on each new snapshot;
   - aq-qa per month;
   - at D 00:30: eligibility, then calibration (it refuses without the day's eligibility), and health;
   - S3 hourly at :30.

## Results

| # | Check | Mode | Numbers | Result |
|---|---|---|---|---|
| 1a | Installs and versions | read-only | all 10 components `@airawatdeveloper` at the stated versions; sensor-registry 0.2.1 was refused before its upgrade ("installed 0.2.1, only 0.2.2 can be fetched") | PASS |
| 1b | sensor-registry 0.2.2: Atmos fixed | staging | `idss-ac0bfbe34cc7` → network atmos, basis inferred, rule `kanpur-idss/atmos-12-hex: ^(idss-)?[0-9a-f]{12}$`. 1 updated, 122 unchanged, 0.3 s | PASS |
| 2a | iDSS backfill (ONLY_MISSING, INGESTION_RECORDS, RUN_KEY `s1s3-backfill-20261221`, 8 req/min) | staging | 27 Oct–4 Nov: 18,583 readings, 0 gaps, 836 s. 5–12 Nov: 12,264 new + 3,948 already present, 0 gaps, 672 s. 13–26 Oct and 14–20 Dec: completed in the runtime manager after the PQ-571 restart cut the scheduler connection. airawatdeveloper now has 75,282 readings | PASS (see F4) |
| 2b | CAMS backfill 13 Oct–20 Dec (AOI kanpur-dev, 3×3 points) | staging | 14,904 facts, 8.6 s. The hourly city median equals kmc's on all 719 November hours (mean abs. difference 0.00) | PASS |
| 3a | S2 PROSPECTIVE at 21 Dec, default config | staging | calibration-eligibility refused correctly, because nothing backfilled was known at 00:30: "no air.sensor_reading … [2026-10-25, 2026-12-21)". Exit 1, nothing written, 12.6 s | PASS (correct refusal) |
| 3b | S2 RETROSPECTIVE, 10 / 11 / 12 Nov | staging | eligibility 105 per day (29 s); calibration 4 profiles per day (28 s); health 93 findings for 10 Nov (37 s); 0 rejected. M7 gain (exp): airveda 3.289 / 3.244 / 3.223, aurassure 3.713 / 3.837 / 3.794 | PASS (mode labelled) |
| 3c | S3 PROSPECTIVE at NOW | staging | air-regional-estimate exit 1 twice: HTTP 500 from the kernel `/v1/query` reading its own air.quality lines. First run: `TimeoutError` in `pg_store.resolve_as_of` (34 s); second: `temp_file_limit (524288kB)` exceeded (40 s). air-interpolation was not attempted (same read). **Reproducible: a genuine slow-path limit** | **FAIL (platform, F1)** |
| 3d | S3 LOCAL (simulated prospective) | local | 15 issuance runs per engine, 28 Oct–12 Nov. Records written: see below. Every value carries method, freshness and evidence; intervals once 3 or more days of lines exist | PASS (local) |
| 4a | S2 vs frozen code, same inputs **and same storage times and cut** | retrospective vs reference (a) | 10 Nov and 11 Nov: eligibility **102/102 identical** (class, reasons, every evidence value, weight, candidate); M6 + M7 network gains **4/4 identical** | PASS |
| 4b | Inputs: staging readings vs the v3 snapshot | — | 21 days before 11 Nov: **40,804 / 40,804 sensor-hours identical** | PASS |
| 4c | Retrospective vs prospective availability | retrospective vs reference (a, replay availability) | 10 Nov: 47/102 identical (91 same class); 11 Nov: 50/102 identical (92 same class). M7 aurassure log gain 1.3118 vs 1.3787 (10 Nov); airveda 1.1770 vs 1.1814 (11 Nov). Cause: the hourly detectors (bias, gain change-point, drift) see every backfilled row as stored on 21 Dec, so alarm hours are lost (e.g. bias 0 h vs 3 h, gain change-point 0 h vs 12 h). The runner with replay availability is identical on staging data and on v3 | **finding (F2)** |
| 4d | S3 vs frozen runner, same inputs | local vs reference (b) | 27 Oct–12 Nov: **3,465 lines, 0 different**; 0 runner lines without a component line and 0 the other way; 1,878 lines with intervals; all 432 lines of 10–11 Nov have intervals | PASS |
| 4e | Local chain (S2 + S3 engines) vs runner replay, same data | local vs reference (b) | see "Local chain vs runner" below | see below |
| 4f | Runner on staging data vs runner on v3 (10–11 Nov) | reference (b) vs (c) | M0–M6 and M2c: 1,152/1,152 identical. M7: 65/144 identical (median rel. difference 0.9 %, max 2.9 %); M8 and E: 48/144 (0.6 %, max 1.9 %). Cause: staging history starts 13 Oct, v3 starts 7 Oct; the drift detector looks back further. 20/429 eligibility differ, all by a drift alarm; 2 of 6 LSO airveda gains differ (e.g. nsi_kalyanpur 1.1118 vs 1.1401, anchor weight 0.2815 vs 0.2195) | explained (input history) |
| 5 | Lineage | staging + local | see "Lineage" below | PASS with gaps (F5) |
| 6a | Nothing written outside `ds:airawatdeveloper:` by these runs | staging | since seq 89,542,942 (09:51), the only non-airawatdeveloper writes of these schemas are kmc's own scheduled kanpur-idss (:25, 410 readings) and cams-regional (:10, 35,506 facts) runs. Their times match kmc's schedules; my CAMS run wrote at 10:05 into airawatdeveloper ids only | PASS |
| 6b | No Inbox, case or task created; kmc unchanged | staging | live counts before / after: airawatdeveloper case 2 / 2, task 4 / 4, inbox 18 / 18; kmc case 3 / 3, task 33 / 33, inbox 95 / 95, subscription 4 / 4. 0 new case/task/inbox mentioning air outputs | PASS |
| 6c | Shadow marking | staging + local | S2 assessments and profiles carry no `status: shadow` or `valid_for_operations: false` (they are inputs, not estimates). Every local S3 air.quality record is `status: shadow`, `valid_for_operations: false` | PASS for S3; note for S2 |
| 6d | kmc hourly and P1 dry run during the work | staging | kmc kanpur-idss ok at 10:25, 11:25, 12:25 and 13:25 (561 / 571 written); P1 dry run exit 0 at 10:50, 11:50, 12:50 and 13:50 | PASS |
| 7 | Idempotency | staging + local | eligibility 10 Nov re-run: 0 written, 105 unchanged (29 s). Local S3 re-run of the last NOW: see below | PASS |
| 8 | Failure recovery | staging + local | calibration for 12 Nov before eligibility: refused ("run calibration-eligibility first"), exit 1, 1.5 s, 0 written. Then eligibility 12 Nov (105) and calibration 12 Nov (4): ok. S3 local refusal: see below | PASS |
| 9 | Storage | staging + local | see "Storage" below | — |
| 10 | Air Explorer demo | local | see "Air Explorer" below | — |

### Processing performance per step (staging)

Kernel latency comes from a 2-second probe of a cheap kernel GET; memory and CPU from 10-second docker stats.

**Baseline**, 15 min with backfill running: p50 6.4 ms, p95 15.5 ms, kernel 261 MiB, Postgres CPU mean 80 %.

**Light runs** (no kernel slow path):

| Run | Mode | Wall | Written |
|---|---|---|---|
| kanpur-idss 2 days (S1) | — | 158 s | 3,948 |
| kanpur-idss 9 days | — | 836 s | 18,583 |
| kanpur-idss 8 days | — | 672 s | 12,264 |
| sensor-registry | — | 0.3 s | 1 |
| cams-regional 69 days | — | 8.6 s | 14,904 |
| aq-qa (S1) | — | 0.7 s | 6 |

**Slow-path runs:**

| Run | Mode | Wall | Written | Kernel p95 / max | Kernel mem peak | Postgres CPU peak |
|---|---|---|---|---|---|---|
| eligibility 21 Dec | PROSPECTIVE | 12.6 s | 0 (refused) | 284 ms | 346 MiB | 114 % |
| regional-estimate at NOW | PROSPECTIVE | 34.2 s | 0 (kernel 500) | 1,066 ms / 2.3 s | 796 MiB | 239 % |
| regional-estimate at NOW (repeat) | PROSPECTIVE | 39.8 s | 0 (kernel 500) | 489 ms / 2.9 s | 1,402 MiB | 205 % |
| eligibility 10 Nov | RETROSPECTIVE | 29.2 s | 105 | 1,878 ms | 2,535 MiB | 101 % |
| calibration 10 Nov | RETROSPECTIVE | 28.1 s | 4 | 2,032 ms | 1,051 MiB | 172 % |
| eligibility 11 Nov | RETROSPECTIVE | 29.1 s | 105 | 3,502 ms | 1,589 MiB | 230 % |
| calibration 11 Nov | RETROSPECTIVE | 28.6 s | 4 | 3,184 ms | 2,827 MiB | 109 % |
| health 11 Nov | RETROSPECTIVE | 36.8 s | 93 | 350 ms / 2.9 s | 2,191 MiB | 119 % |
| eligibility 10 Nov re-run | RETROSPECTIVE | 29.2 s | 0 | 2,279 ms | 2,068 MiB | 184 % |
| calibration 12 Nov, no eligibility | RETROSPECTIVE | 1.5 s | 0 (refused) | 14 ms | — | 98 % |
| eligibility 12 Nov | RETROSPECTIVE | 27.9 s | 105 | 3,044 ms | 2,742 MiB | 81 % |
| calibration 12 Nov | RETROSPECTIVE | 27.5 s | 4 | 3,328 ms | 1,661 MiB | 194 % |

- The latency probe saw no pool errors.
- The engines' own peak memory is not visible: the runtime manager's `docker logs` fail with "invalid character '\x00'".
- The heavy runs were kept out of :20–:35 and :45–:55 UTC.

## Local chain vs runner (simulated prospective, local vs reference b)

| Item | Compared | Identical | Differences and cause |
|---|---|---|---|
| Eligibility, all 4 instances, 27 Oct–12 Nov | 7,100 | **7,100 classes**; 6,992 fully identical | 108 differ only in a distance in the reason text (e.g. "8.2 km" vs "8.1 km"). The runner reads sensor positions from the snapshot-shaped copy, the engine from each reading. Weights differ by at most 5e-5: the runner's ledger stores 4 decimals |
| M7 gains, leave-reference-out instances, every day | 102 | **102** | — |
| M7 / M8 / E station lines, 10–11 Nov | 432 | 214 values; 0 intervals | Issuance cadence. The local chain issued once a day (48 h catch-up); the runner issues every hour. A later issuance sees later-arriving rows (values differ in the 3rd decimal, e.g. 59.577 vs 59.575) and a different set of earlier lines (intervals). With the runner's cadence the result is identical (check 4d: 3,465/3,465) |

**Local per-step performance** (laptop, Python 3.14 / pandas 3.1.2; airawatdeveloper's real data):

| Step | Runs | Records written | Wall | Peak RSS |
|---|---|---|---|---|
| eligibility | 17 days | 7,253 (4 instances) | 11 s | — |
| calibration | 17 days | 272 | 4 s | — |
| health | 17 days | 1,529 | 17 s | — |
| air-regional-estimate | 16 issuances | 1,448 | 11 s | — |
| air-interpolation | 16 issuances | 2,534 records + 1,086 files (362 hours × parquet + display copy + manifest) | 3,279 s, about 9 s per grid hour | — |
| whole process | — | — | — | 1.03 GB |

**Idempotency (local).** Re-issuing at the last NOW wrote 0 records with both engines. air.quality holds 3,982
versions for 3,982 ids (write-once).

**Failure recovery (local).** S3 at NOW 2026-10-05 (no inputs yet) refused cleanly with both engines: "FAIL: no
air.sensor_reading", exit 1, nothing written. The run at the next NOW succeeded.

## Lineage (3 estimates, LOCAL, 11 Nov 12:00 UTC)

| Estimate | Value | Trace | Result |
|---|---|---|---|
| Regional M7 `…/regional--kanpur-dev--2026-11-11t12--network` | 28.2 µg/m³ | `status shadow`, `valid_for_operations false`. → 2 profiles (`calibration--2026-11-11--m7--network--{aurassure, airveda}`, gains 3.987 / 3.259, `sensor-calibration-0.1.0/M7/eligibility-rules-1.1.0`, config sha 6408c751…, as of 2026-11-11 00:30) → **108/108** eligibility refs resolve; 11 health assessments referenced; AOI `kanpur-dev`; component air-regional-estimate 0.1.1, core air-estimation-core-0.1.0, config sha 5f23ae5a… | consistent |
| Grid M8 `…/grid--2026-11-11t12--network` | 3,750 cells | same 2 profiles and 11 assessments. Parquet file sha **verified**; display copy sha **verified**; the manifest names the spec, component, core, config sha d8e9a3de…, input sha256, rows and tenant | consistent |
| Evaluation M8 at nehru_nagar | 25.7 µg/m³ | leave-reference-out profiles for nehru_nagar (gains 3.987 / 3.326); the subject is the reference sensor `air/sensor/idss-caaqms_nehru_nagar_kanpur_uppcb`; 9 assessments | consistent |

**Lineage gaps (F5):**
- Regional and evaluation records carry no `input_sha256`; only the grid manifest has one.
- No estimate references reading ids. They are reconstructible: ids are deterministic per sensor and hour, and the
  sensors are named.
- S2 records carry no input hash either, only `rows_used`.
- The S2/S3 engines use their own frozen QA (S2 decision D5), not the S1 aq-qa flag file. No record links an estimate to
  the S1 flags.

**Staging retrospective profile.** `calibration--2026-11-10--m7--network--aurassure`:
- gain 3.713, 623 pairs, 5 anchors;
- 105/105 eligibility refs resolve;
- `prov.as_of` 2026-12-21T11:15Z shows the override, and the config sha fe3a17e1… is non-default.

## Storage (measured; per year for Kanpur)

| Item | Size per item (Postgres jsonb, or file) | Rate | Per year |
|---|---|---|---|
| air.sensor_reading | 1,104 B | about 2,000/day | about 0.8 GB |
| cell.cams (3×3 points) | 894 B | 216/day | 70 MB |
| eligibility (network + 3 leave-out instances) | 1,304 B | 429/day | 0.20 GB (0.05 GB network only) |
| health | 1,304 B | about 93/day | 44 MB |
| calibration profiles | 2,777 B | 16/day | 16 MB |
| ingestion run / gap / attempt | 1,381 / 1,072 / 498 B | per run | < 50 MB |
| air.observation_flags (S1) | 1,302 B | about 6–170 per month | < 3 MB |
| S3 air.quality | JSON: regional 17.1 KB, evaluation 7.4 KB × 9, grid summary 7.9 KB; about 91 KB per hour | 11/hour | about 0.8 GB as JSON (less in jsonb) |
| S3 grid files (AOI kanpur-dev, 3,750 cells) | parquet 438 KB + display 434 KB + manifest 1.7 KB per hour | 24/day | **about 7.6 GB** |

- The grid files dominate.
- A smaller AOI, or a coarser display resolution, scales them down linearly.

## Air Explorer demo (LOCAL)

The page is `components/apps/air-explorer/dist/estimates.html` from main, served locally with the app-host CSP, in
fixture mode:

| Layer | Source |
|---|---|
| Readings | ACTUAL airawatdeveloper records, 4,021 over 10–11 Nov, exported read-only |
| S2/S3 layers | COMPUTED LOCALLY from airawatdeveloper's inputs: 528 air.quality records, 80 profiles, 4,744 assessments, 144 grid files |

Fixture: `/Users/manishsv/.claude/jobs/8ad4875a/tmp/explorer-demo/demo-fixture.json` (76 MB; its `_note` states the
provenance). Screenshots: `explorer-desktop.png` (1440 px) and `explorer-390.png` (390 × 844 frame).

What the page shows:
- The shadow banner: "SHADOW — not validated, not for decisions".
- Four kinds, each with its own badge:
  - MODEL: M7 calibrated regional and the M8 H3 grid;
  - CAL: calibrated sensors, "raw ÷ network gain 3.987 (M7 profile of 2026-11-11)";
  - RAW;
  - VERIFIED: CPCB reference stations.
- Field co-locations: none exist, and none were invented.
- For each value: method, 80 % split-conformal interval ("36 residuals / 13 d"), freshness ("low-cost hour present,
  reference 1 h, CAMS 0 h"), sensor health ("16 sensors: 15 with detector findings"), evidence (anchors, neighbours,
  grid file sha), and "uncertainty validated only near reference stations".
- The resolution note: "display grid, not measurement resolution".
- The grid display copy is sha256-verified in the browser.

Phone check at 390 px: inner width 390, scroll width 390, no element wider than the frame.

## Findings

| # | Finding | Owner action |
|---|---|---|
| **F1** | Kernel filtered/as-of queries resolve the whole schema for all tenants (`broker_query` → `resolve_as_of` without a tenant prefix or time range). `air.quality` (4.0 M versions) times out or exceeds `temp_file_limit`, so S3 cannot run on staging. S2 runs raise kernel p95 to 2–3.5 s and kernel memory to 2.8 GiB. | ADR: push the time range and tenant prefix down for filtered/as-of queries **before any scheduled S2/S3** (being designed) |
| **F2** | A retrospective run with an availability-cut override is **not equivalent** to a prospective run: about 10 % of eligibility classes and 1–2 of 4 network gains per day differ. **Overrides must never be permitted in P1.** The P1 runner has no override path. The S2/S3 engines accepted `refit_after_utc_minutes` silently, and the records carry no "retrospective" label. | merge the separate PR: refuse availability overrides unless explicitly marked, and label the records |
| F3 | The S2 kanpur-idss config has no `leave_reference_out`, so staging S2 writes network instances only. S3 evaluation lines need the leave-out gains the frozen runner computes. | add the three stations to the S2 kanpur-idss config (eligibility + calibration) |
| F4 | The PQ-571 deploy (10:56–10:58) restarted kernel, network, scheduler and app-host while two backfills were in flight. They finished in the runtime manager, but their RESULT and the scheduler's in-flight guard were lost (the next run answered `skipped-overlap`). | deploy outside running jobs; scheduler in-flight state should survive restarts |
| F5 | Lineage gaps: no `input_sha256` on S2 records or on S3 regional/evaluation records; no estimate references the S1 aq-qa flag file (D5 still open). | decide D5; add input hashes |
| F6 | The runtime manager's `docker logs` are unreadable ("invalid character '\x00'"), so engine peak memory on staging is not observable. | fix log rotation / driver |
| F7 | S2 assessments and profiles carry no shadow marking; S3 records do. | confirm that this is intended |

## What was written on staging (airawatdeveloper only)

| Type | Count |
|---|---|
| air.sensor_reading | 71,334 new versions (75,282 live) |
| cell.cams | 14,904 |
| air.sensor | 1 version (Atmos fix) |
| platform.ingestion_run / gap / attempt | 4 / 3 / 3 |
| air.sensor_assessment | 408: RETROSPECTIVE eligibility for 10–12 Nov (315) and health (93) |
| air.sensor_profile | 12, RETROSPECTIVE |
| air.quality | **0** (S3 blocked) |

Local files (not on staging): `/Users/manishsv/.claude/jobs/8ad4875a/tmp/s1val/`, `…/explorer-demo/` and
`…/s1val/rr/` (the runner replay on airawatdeveloper data).

## S3 on staging after the kernel query push-down (PQ-586, deployed 15:00 UTC)

**Baseline** (15:03–15:07, iDSS ingest running): kernel latency p50 7.7 ms, p95 9.8 ms; kernel 140 MiB; Postgres CPU
mean 71 %.

### Run set 1: during the ADR-0907 index builds

The `rv_schema_idc` validation scan was running throughout this set, so its load is in every number below.

| Run | Mode | Wall | Result | Kernel p95 / max | Kernel mem peak | Postgres CPU peak / mean | Postgres temp |
|---|---|---|---|---|---|---|---|
| kanpur-idss 21 Dec so far (S1) | prospective ingest | 246.5 s | 1,338 readings, 0 gaps | 9.8 ms / 265 ms | 140 MiB | 118 % / 71 % | — |
| air-regional-estimate at NOW, kanpur-idss config | **PROSPECTIVE** | 13.9 s | **every input read completed** (own air.quality, as-of readings and CAMS); then a correct refusal: "no air.sensor_profile … run sensor-calibration first" (no prospective gain exists, see 3a) | 1,848 ms | 517 MiB | 184 % / 142 % | +3 files, +162 MB |
| air-interpolation at NOW | **PROSPECTIVE** | 13.1 s | reads completed; same refusal | 3,509 ms | 294 MiB | 104 % / 103 % | +3 files, +162 MB |
| calibration-eligibility 21 Dec | **RETROSPECTIVE** (cut 15:15, run at 15:15) | 13.8 s | 111 written | 2,705 ms | 301 MiB | 137 % / 103 % | — |
| sensor-calibration 21 Dec | **RETROSPECTIVE** | 9.6 s | 4 written; M7 gain airveda 2.821, aurassure 5.988 | 2,263 ms | 320 MiB | 108 % / 85 % | — |
| air-regional-estimate at NOW 15:16, FIRST_HOUR 11:00 | S3 default config; its gains come from the RETROSPECTIVE S2 | **14.5 s** | **20 air.quality written on staging**: M7 for 11:00–15:00 (48.2, 56.5, 70.3, 84.5, 82.6 µg/m³); shadow, valid_for_operations false | 3,182 ms | 597 MiB | 142 % / 126 % | +3 files, +162 MB |
| air-interpolation at NOW 15:16 | same | **70.4 s** | **35 written**, 5 grids (3,750 cells each, all M8), 5 × 3 filestore files | 1,475 ms / 2,278 ms | 547 MiB | 154 % / 81 % | +3 files, +162 MB |

Compared with before the push-down:
- S3 reads now complete. Before, air.quality failed with a timeout and then `temp_file_limit`.
- S2 runs take 10–14 s instead of 28–37 s.
- Kernel memory peaks at 0.3–0.6 GiB instead of 1.0–2.8 GiB.
- Kernel p95 latency during a run is still 1.5–3.5 s, because the as-of reads still sort in Postgres: +162 MB of temp
  files per S3 run.

**Not changed: S2 `leave_reference_out`.** The Kanpur values live in the component's own `config/kanpur-idss.json`.
Changing them means a new package version (code), or an install setting `CONFIG_OVERRIDES` that only the owner can
save. I did neither.

### Run set 2: after both ADR-0907 indexes (rv_schema_idc, rv_schema_tenant_observed; finished 15:37:56)

**Baseline** 15:40–15:55, idle: kernel p50 6.9 ms, p95 9.4 ms; kernel 289 MiB; Postgres CPU mean 72 %.

**First end-to-end attempt** (15:55): the app-host was restarted at 16:00:25 by others.
- That restart cut my S1 ingest call and the latency probe.
- The ingest itself finished in the runtime manager: 1,426 rows were present by the re-run.
- The later stages ran. S3 issued the new hour 16:00 as regional `none` (no low-cost data yet) and a grid of M1
  fallback cells.

**End-to-end S1 → S3 re-run** (16:04:32–16:08:41, **249 s in total**; label per stage):

| Stage | Mode | Wall | Written | Kernel p95 | Kernel mem peak | Postgres CPU peak / mean |
|---|---|---|---|---|---|---|
| S1 kanpur-idss 21 Dec, ONLY_MISSING | prospective ingest | 67.8 s | 0 (1,426 already present) | 256 ms | 110 MiB | 101 % / 62 % |
| S1 sensor-registry 0.2.2 | — | 0.2 s | 0 (unchanged) | 9 ms | 49 MiB | 13 % |
| S1 aq-qa December | — | 8.4 s | flags file + summaries | 315 ms | 138 MiB | 50 % / 45 % |
| S2 calibration-eligibility 21 Dec | RETROSPECTIVE (cut 15:15) | 8.9 s | 0 (111 unchanged, idempotent) | 1,834 ms | 509 MiB | 106 % / 67 % |
| S2 sensor-calibration 21 Dec | RETROSPECTIVE | 8.6 s | 0 (4 unchanged) | 1,730 ms | 553 MiB | 104 % / 81 % |
| S2 sensor-health 21 Dec (assesses 20 Dec) | RETROSPECTIVE | 11.8 s | 0 (68 written by the first attempt) | 3,289 ms | 670 MiB | 26 % / 13 % |
| S3 air-regional-estimate at NOW 16:07 | default config; RETROSPECTIVE gains | 12.1 s | 3 new; 1 already issued (write-once) | 1,842 ms | 560 MiB | 96 % / 69 % |
| S3 air-interpolation at NOW 16:08 | same | 12.0 s | 3 new; 3 already issued | 1,508 ms | 660 MiB | 182 % / 125 % |
| **Whole run** | — | **249 s** | — | **p50 7.9 ms, p95 1,051 ms, max 3.3 s; 2 probe errors** | **670 MiB** | 182 % / 62 % |

- Postgres temp during the run: +17 files, +598 MB (about +160 MB per slow-path stage).
- kmc's 15:25 run (562 written) and P1's 15:50 run (exit 0) were normal.

**Comparison: before the push-down / run set 1 (index build running) / run set 2 (indexes built)**

| Measure | Before the push-down | Run set 1 | Run set 2 |
|---|---|---|---|
| S3 regional | kernel 500 | 14.5 s | 12.1 s |
| S3 interpolation | not possible | 70.4 s for 5 grid hours | 12.0 s for 1 new hour |
| S2 runs | 28–37 s | 10–14 s | 9–12 s |
| Kernel memory peak | 1.0–2.8 GiB | 0.3–0.6 GiB | 0.5–0.67 GiB |
| Kernel p95 during a stage | 1.9–3.5 s | 1.5–3.5 s | 1.5–3.3 s |

- The as-of reads still use about 160 MB of Postgres temp per stage and still stall other kernel callers for 1.5–3 s.
- The remaining cost is the as-of resolution (DISTINCT ON over a sort), not the scan.
- Recommendation: a further push-down of the as-of resolution before a schedule; this is the review's ADR item.

**Prospective S3 on staging, summary.**
- With default availability, S3 runs to completion. It refuses cleanly while no current calibration profile exists.
- A genuine prospective profile for 21 Dec cannot exist: the inputs were backfilled today, after 00:30. The first one
  will be for 22 Dec at 00:30, once a daily S2 runs.
- The S3 values written on staging (20 + 35 + 6 + 1 + 3 + 3 records, 6 grid hours) used gains from the RETROSPECTIVE S2
  of 21 Dec, labelled so. They are shadow and `valid_for_operations: false`.
