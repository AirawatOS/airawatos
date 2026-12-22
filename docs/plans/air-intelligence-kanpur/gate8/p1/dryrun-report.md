# P1 24-hour dry run: report (Air Intelligence, Kanpur)

| | |
|---|---|
| **Window** | first run 20 Dec 2026 17:03 UTC → final run 21 Dec 16:50 UTC (hourly at :50) |
| **Collected** | 21 Dec 23:53 UTC, after the final run (16:50) and seven further runs (17:50–23:50), all exit 0 (the timer was left running; those runs are outside the 24 h window and not counted below) (read-only: journal, `/data/p1/dryrun`, `/data/p1-ops-dryrun`, the registry via read-only SQL, scheduler logs). Nothing on the host was changed. |
| **What ran** | the frozen runner image `p1-runner:g6-6b6e726` (image ID `sha256:84337356…eac49c5a`), `code_sha256 070c7305…`, `config_sha256 4e5ea724…`, with `P1_PROTOCOL_COMMIT=DRYRUN-not-frozen-6b6e726`. Output went to `/data/p1/dryrun`, ops files to `/data/p1-ops-dryrun`. |
| **Status** | **not a P1 result.** The dry run tests the pipeline, isolation and availability only. No accuracy was computed from it: no MAE, coverage or comparison, so December data cannot influence the five interpretation choices or the freeze. |
| **Recommendation** | **GO, with conditions** (§10) |

## 1. Summary

| Check | Result |
|---|---|
| Hourly runs | 26 runs (24 scheduled at :50, plus the manual first run at 17:03 and one manual fix run at 03:31); **26/26 exit 0**. One set-up attempt before the first run failed (exit 1, 17:03:14). The timer never skipped. |
| Container isolation | `--network none`, read-only root, uid 10001, cap-drop ALL, no-new-privileges, 2 GiB / 1 CPU / 256 pids. Per-run evidence exists for 17 of 26 runs; 3 overnight runs were not recorded and 6 more are unverifiable (§2.2). |
| Registry isolation | 0 registry writes by P1. kmc case / task / inbox_item / subscription live counts unchanged (3 / 33 / 95 / 4). 0 records attributable to P1 or air outputs. |
| Ledger | All four hash chains verify: predictions 930 lines, estimates 93, eligibility 850, faults 186 (as of collection, including the seven runs after the window). No partial lines. |
| Leakage | 0 input rows stored after the cut in any run. Every prospective line was committed **≥ 35 min** before its CPCB truth was stored (§5). 36 lines were correctly flagged `truth_known_at_prediction` (the back-filled hours, §7). |
| Prediction availability, live | Baselines M0–M2c: 24/24 hours (72/72 station-hours) for each. Low-cost models M3–M8: 22/24 hours (66/72, 91.7%). Fallback E: 72/72 station-hours (M8 66, M1 6) (§3). |
| Live ingestion | iDSS: 22 of 24 low-cost hours available at their run. CAMS: 23 of 24 hourly runs ok. FIRMS: 8 of 8 runs ok, but 0 detections stored since 30 Nov (unverified). ERA5: daily run failed, nothing after 30 Nov (not used by P1). |
| Latency | Low-cost hour H−1 ends at H and is stored at H+0:26 (median). The prediction is issued at H+0:50. The CPCB truth for H is stored at H+1:26. |
| Resources | 1.5–4.8 s per hourly run, extraction included. Recorded container peak ≤ 74 MiB (limit 2 GiB). About 2.0 MB of output per day. |
| Interruption | kmc iDSS was refused at 05:25, 06:25 and 07:25 (PQ-568), and back-filled at 07:36. 2 target hours had no prospective M3–M8. Baselines and E were unaffected (§7). |
| New finding | the CAMS hourly run at 15:10 was **refused** by the scheduler (the network version lookup returned HTTP 500, after the window-1 pinning change). Target 15:00 used 1-h-old CAMS (§7.4). |

## 2. Per-run log

### 2.1 Runs

Sources:
- Wall time: systemd start → finish, extraction included.
- Exit code, peak memory and recorded isolation: `ops/runs.ndjson`.
- Lines and rows: the runner's `runs/2026-12.log`.

"Rows read" is readings / CAMS hours in the 21-day input. "Atmos excl." is rows dropped by AM-2. Lines are written as predictions / E / fault shadow.

| # | Run start (UTC) | Trigger | Wall (s) | Exit | Target hours issued | Lines (pred / E / fault) | Daily refit | Rows read | Stored after cut | Atmos excl. | Peak MiB | Isolation record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 20 Dec 17:03:14 | set-up attempt | 0.5 | **1** | — | — | — | (extract only) | — | — | — | none: failed before the run record. Retried 25 s later. Cause not retained (stderr overwritten). |
| 1 | 20 Dec 17:03:39 | first run (manual start) | 4.1 | 0 | 20 Dec 17:00 | 30 / 3 / 6 | **yes** (20 Dec) | 41,363 / 95 | 0 | 479 | 59 | live sample ✔ |
| 2 | 17:50:01 | timer | 3.2 | 0 | none (17:00 already issued) | 0 / 0 / 0 | – | 41,447 / 510 | 0 | 480 | 0 | unverifiable ◐ |
| 3 | 18:50:01 | timer | 2.7 | 0 | 18:00 | 30 / 3 / 6 | – | 41,457 / 509 | 0 | 481 | 0 | unverifiable ◐ |
| 4 | 19:50:02 | timer | 2.8 | 0 | 19:00 | 30 / 3 / 6 | – | 41,467 / 508 | 0 | 482 | 0 | **not recorded** ✖ |
| 5 | 20:50:03 | timer | 2.9 | 0 | 20:00 | 30 / 3 / 6 | – | 41,477 / 507 | 0 | 483 | 0 | unverifiable ◐ |
| 6 | 21:50:03 | timer | 3.0 | 0 | 21:00 | 30 / 3 / 6 | – | 41,487 / 506 | 0 | 484 | 0 | unverifiable ◐ |
| 7 | 22:50:04 | timer | 2.9 | 0 | 22:00 | 30 / 3 / 6 | – | 41,497 / 505 | 0 | 485 | 0 | unverifiable ◐ |
| 8 | 23:50:04 | timer | 2.8 | 0 | 23:00 | 30 / 3 / 6 | – | 41,507 / 504 | 0 | 486 | 0 | unverifiable ◐ |
| 9 | 21 Dec 00:50:04 | timer | 4.1 | 0 | 21 Dec 00:00 | 30 / 3 / 6 | **yes** (21 Dec) | 41,515 / 504 | 0 | 487 | 62 | live sample ✔ |
| 10 | 01:50:04 | timer | 2.6 | 0 | 01:00 | 30 / 3 / 6 | – | 41,521 / 504 | 0 | 488 | 0 | **not recorded** ✖ |
| 11 | 02:50:04 | timer | 1.5 | 0 | 02:00 | 30 / 3 / 6 | – | 41,529 / 504 | 0 | 489 | 0 | **not recorded** ✖ |
| 12 | 03:31:48 | manual (PQ-564 fix) | 2.7 | 0 | 03:00 | 30 / 3 / 6 | – | 41,535 / 504 | 0 | 490 | 0 | before start ✔ |
| 13 | 03:50:05 | timer | 2.8 | 0 | none (03:00 already issued) | 0 / 0 / 0 | – | 41,535 / 504 | 0 | 490 | 0 | before start ✔ |
| 14 | 04:50:01 | timer | 2.6 | 0 | 04:00 | 30 / 3 / 6 | – | 41,540 / 504 | 0 | 491 | 0 | before start ✔ |
| 15 | 05:50:01 | timer | 4.1 | 0 | 05:00 (baselines only: low-cost 04:00 missing) | 12 / 3 / 0 | – | 41,454 / 504 | 0 | 491 | 0 | before start ✔ |
| 16 | 06:50:02 | timer | 4.1 | 0 | 06:00 (baselines only: low-cost 05:00 missing) | 12 / 3 / 0 | – | 41,404 / 504 | 0 | 491 | 74 | before start ✔ |
| 17 | 07:50:03 | timer | 4.4 | 0 | 07:00, plus catch-up of M3–M8 for 05:00 and 06:00 | 66 / 3 / 18 | – | 41,677 / 504 | 0 | 495 | 71 | before start ✔ |
| 18 | 08:50:04 | timer | 3.5 | 0 | 08:00 | 30 / 3 / 6 | – | 41,733 / 504 | 0 | 495 | 4 | before start ✔ |
| 19 | 09:50:05 | timer | 2.7 | 0 | 09:00 | 30 / 3 / 6 | – | 41,747 / 504 | 0 | 496 | 0 | before start ✔ |
| 20 | 10:50:01 | timer | 3.9 | 0 | 10:00 | 30 / 3 / 6 | – | 41,803 / 504 | 0 | 497 | 0 | before start ✔ |
| 21 | 11:50:03 | timer | 4.2 | 0 | 11:00 | 30 / 3 / 6 | – | 41,821 / 504 | 0 | 498 | 45 | before start ✔ |
| 22 | 12:50:04 | timer | 3.0 | 0 | 12:00 | 30 / 3 / 6 | – | 41,840 / 504 | 0 | 499 | 0 | before start ✔ |
| 23 | 13:50:00 | timer | 3.0 | 0 | 13:00 | 30 / 3 / 6 | – | 41,857 / 504 | 0 | 500 | 0 | before start ✔ |
| 24 | 14:50:02 | timer | 2.6 | 0 | 14:00 | 30 / 3 / 6 | – | 41,873 / 504 | 0 | 501 | 0 | before start ✔ |
| 25 | 15:50:01 | timer | 4.8 | 0 | 15:00 | 30 / 3 / 6 | – | 41,889 / 503 | 0 | 502 | 45 | before start ✔ |
| 26 | 16:50:02 | timer (final run) | 3.0 | 0 | 16:00 | 30 / 3 / 6 | – | 41,905 / 504 | 0 | 503 | 0 | before start ✔ |

**Why some runs issued nothing.** Runs 2 and 13 had no new target: hour 17:00 was issued by the manual first run at 17:03, and 03:00 by the manual fix run at 03:31.

### 2.2 Isolation settings: what was recorded, and the overnight gap

Every run used the same `docker` command:
- `--network none --read-only --tmpfs /tmp:rw,size=64m --memory 2g --memory-swap 2g --cpus 1 --pids-limit 256 --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges`;
- input mounted `:ro`;
- only `/out` writable.

That command is in both the pre-fix script (committed in `014db06`, sha256 `fbaef60e…`) and the current one (`41d60b0f…`, identical on airos and in the source). **Per-run evidence differs, though:**

| Runs | Recording method | Evidence |
|---|---|---|
| 1–11 (20 Dec 17:03 → 21 Dec 02:50), **before PQ-564** | A 1 s sampler inspected the container while it ran. Runs often finished in under a second. When it missed the container, the old script left the previous run's inspect file in place. | **✔ 2 runs** (1 and 9) were really seen: memory was sampled, so the container was inspected live. **◐ 6 runs** (2, 3, 5, 6, 7, 8) recorded the right settings, but they may have been carried over from an earlier run. **✖ 3 runs** (19:50, 01:50 and 02:50) recorded nothing. The 03:31 isolation check therefore failed (a false alarm). For these 9 runs the settings rest on the script, not on a per-run observation. |
| 12–26 (03:31 →), **after PQ-564** | `docker create` → `inspect` → `start -a`: the settings are recorded before every run | ✔ every run: `NetworkMode=none ReadonlyRootfs=true User=10001:10001 Memory=2147483648 NanoCpus=1000000000 CapDrop=[ALL] Image=p1-runner:g6-6b6e726` |

**Gaps that remain:**
- The per-run line does not include `SecurityOpt` (no-new-privileges) or `PidsLimit`. These two are visible only in `last_inspect.json`, which keeps the latest run only. For run 26 it shows `SecurityOpt=[no-new-privileges]`, `PidsLimit=256`, `Privileged=false`, `CapAdd=null`, `AutoRemove=true`, binds `in/…:/in:ro` and `/data/p1/dryrun:/out`.
- Recommendation C6 (§10) adds them to the per-run record.

**Host side.** The service runs as `ec2-user`, because there is no `p1ops` user (documented in PQ-563). It has `NoNewPrivileges=yes` and `PrivateTmp=yes`, and `OnFailure` → `p1-alert@`. The one alert fired was for the set-up attempt (run 0).

### 2.3 Isolation checks

**`isolation_check.sh` runs:**
- 20 Dec 17:04: **PASS**.
- 21 Dec 03:31 (twice): **FAIL**. This was the monitoring artefact above; the registry checks were clean.
- 03:31:52 and 03:58: **PASS**, after the fix.

**My read-only replication at 16:11 and 21 Dec 23:53.** I did not run the script, because it writes into `/data/p1-ops-dryrun`.
- 0 registry rows with a `p1` agent since the baseline seq 89,329,359.
- kmc live counts: case 3, task 33, inbox_item 95, subscription 4. These equal the baseline.
- 0 new case/task/inbox records mentioning P1 or air outputs.
- The two inbox-item versions written since the baseline are kanpur-admin's own: "Flood response case updated" and "Project proposal approved" (08:41), unrelated to P1.

## 3. Prediction availability per model and hour

**Targets:** CPCB label hours 20 Dec 17:00 → 21 Dec 16:00 (24 hours × 3 stations).

**What "available" means here.** A value was committed **before** that hour's CPCB truth was stored, i.e. what an operator would have had live. Every line in the log has a value: there are 0 null lines.

| Target hours (UTC) | M0 | M1 | M2 | M2c | M3 | M4 | M5 | M6 | M7 | M8 | E (method) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 Dec 17:00 – 21 Dec 04:00 (12 h) | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | M8 |
| 21 Dec 05:00 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 † | 0/3 † | 0/3 † | 0/3 † | 0/3 † | 0/3 † | **M1** |
| 21 Dec 06:00 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 † | 0/3 † | 0/3 † | 0/3 † | 0/3 † | 0/3 † | **M1** |
| 21 Dec 07:00 – 16:00 (10 h) | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | M8 |
| **Total, station-hours** | 72/72 | 72/72 | 72/72 | 72/72 | 66/72 | 66/72 | 66/72 | 66/72 | 66/72 | 66/72 | M8 66, M1 6 |

**† The two back-filled hours.** Low-cost hours 04:00 and 05:00 were not stored at the 05:50 and 06:50 runs (§7).
- M3–M8 for these targets were issued at the 07:50 catch-up, from the back-filled data. That was **after** their truth was stored (07:38).
- So they carry `truth_known_at_prediction: true` and are excluded from primary scoring (36 lines).
- They were never null lines: the low-cost hour arrived before the 2-hour wait (`lc_wait_hours`) expired.

**Other notes:**
- **Intervals:** M6–M8 carried no 80% interval (0 of 216 lines). This is expected: an interval needs ≥ 3 days of P1's own out-of-sample residuals. P1 will also have none for about its first 4 days (protocol §5).
- **Fallback E:** issued for every station-hour, all before truth was stored. The methods were M8 (66) and M1 (6). E never needed M2c or M0.
- **Stale inputs, all within the frozen limits:**
  - **M2:** CAMS hour H was used for every target except 20 Dec 17:00 (the 17:03 run preceded CAMS's 17:04 store) and 21 Dec 15:00 (the CAMS run was refused, §7.4). Both used CAMS 1 h old. CAMS hour 15:00 was stored retrospectively by the 16:11 run; it was not available to the 15:50 run.
  - **M0/M1:** the CPCB label H−1 was used, except for:
    - 20 Dec 17:00 (label 15:00, first run);
    - 05:00 and 06:00 (label 03:00, iDSS interruption);
    - Nehru Nagar for targets 09:00–11:00 (labels 07:00, 2–4 h old, a CPCB source gap).

    M1 for FTI and NSI at 11:00 records `stations_offline = 1`.
- **Eligibility:**
  - Assessments were written on 20 Dec (17:03, the cold start) and 21 Dec (00:50). The day 1 refit happened at the first run after 00:30, as designed.
  - `idss-ehaej1m3` was classed `suspected_faulty`, with weight 0, in all four instances on both days.
  - The NSI leave-station-out instance classes many sensors `observation_only` (85 on 20 Dec, 39 on 21 Dec), because a network loses its anchors when NSI is held out. The November replay showed the same (34–38 a day).
- **Fault shadow:**
  - W51: "frozen" fault, 21 + 21 lines.
  - W52: "gain ×2" fault, 51 + 51 lines.
  - Both weeks drew anchor `idss-3c59flib`.
  - The lines are only in `faults/`.

## 4. Live ingestion: completeness and freshness per source

**Two views are given:**
- **At run** = stored by the time of the run that used it, i.e. live operational availability.
- **Now** = stored at collection, i.e. after the back-fill.

**What "expected" means:** low-cost, the median number of reporting sensors per hour over 13–19 Dec (Airveda 43, Aurassure 40; 52 and 48 sensors reported at least once that week); CPCB, 1 value per station per hour; CAMS, one stored hour per hourly run (25 sample cells); FIRMS, one run every 3 h.

### 4.1 iDSS low-cost and CPCB, per network (low-cost hours 20 Dec 16:00 → 21 Dec 1T15:00, used by targets 17:00 → 16:00)

| Hour | Run that used it | Airveda at run / now | Aurassure at run / now | CPCB FTI | CPCB Nehru Nagar | CPCB NSI | Store lag after hour end (median) |
|---|---|---|---|---|---|---|---|
| 20 Dec 16:00 | 20 Dec 17:03 | 34 / 34 | 0 / 35 | late | late | late | 26 min |
| 20 Dec 17:00 | 20 Dec 18:50 | 32 / 32 | 37 / 37 | ✔ | ✔ | ✔ | 26 min |
| 20 Dec 18:00 | 20 Dec 19:50 | 31 / 31 | 34 / 34 | ✔ | ✔ | ✔ | 26 min |
| 20 Dec 19:00 | 20 Dec 20:50 | 33 / 33 | 36 / 36 | ✔ | ✔ | ✔ | 26 min |
| 20 Dec 20:00 | 20 Dec 21:50 | 33 / 33 | 35 / 35 | ✔ | ✔ | ✔ | 26 min |
| 20 Dec 21:00 | 20 Dec 22:50 | 32 / 32 | 35 / 35 | ✔ | ✔ | ✔ | 26 min |
| 20 Dec 22:00 | 20 Dec 23:50 | 32 / 32 | 36 / 36 | ✔ | ✔ | ✔ | 26 min |
| 20 Dec 23:00 | 21 Dec 00:50 | 35 / 35 | 35 / 35 | ✔ | ✔ | ✔ | 27 min |
| 21 Dec 00:00 | 21 Dec 01:50 | 36 / 36 | 34 / 34 | ✔ | ✔ | ✔ | 26 min |
| 21 Dec 01:00 | 21 Dec 02:50 | 35 / 35 | 34 / 34 | ✔ | ✔ | ✔ | 26 min |
| 21 Dec 02:00 | 21 Dec 03:31 | 31 / 31 | 34 / 34 | ✔ | ✔ | ✔ | 26 min |
| 21 Dec 03:00 | 21 Dec 04:50 | 35 / 35 | 35 / 35 | ✔ | ✔ | ✔ | 26 min |
| 21 Dec 04:00 | 21 Dec 05:50 | 0 / 45 | 0 / 36 | late | late | late | 158 min |
| 21 Dec 05:00 | 21 Dec 06:50 | 0 / 48 | 0 / 36 | late | late | late | 98 min |
| 21 Dec 06:00 | 21 Dec 07:50 | 50 / 50 | 38 / 38 | ✔ | ✔ | ✔ | 38 min |
| 21 Dec 07:00 | 21 Dec 08:50 | 50 / 50 | 40 / 40 | ✔ | ✔ | ✔ | 2 min |
| 21 Dec 08:00 | 21 Dec 09:50 | 50 / 50 | 39 / 39 | ✔ | ✖ | ✔ | 26 min |
| 21 Dec 09:00 | 21 Dec 10:50 | 50 / 50 | 40 / 40 | ✔ | ✖ | ✔ | 25 min |
| 21 Dec 10:00 | 21 Dec 11:50 | 50 / 50 | 38 / 38 | ✔ | ✖ | ✔ | 26 min |
| 21 Dec 11:00 | 21 Dec 12:50 | 48 / 48 | 40 / 40 | ✔ | ✔ | ✔ | 26 min |
| 21 Dec 12:00 | 21 Dec 13:50 | 46 / 46 | 41 / 41 | ✔ | ✔ | ✔ | 26 min |
| 21 Dec 13:00 | 21 Dec 14:50 | 42 / 42 | 39 / 39 | ✔ | ✔ | ✔ | 26 min |
| 21 Dec 14:00 | 21 Dec 15:50 | 40 / 40 | 40 / 40 | ✔ | ✔ | ✔ | 26 min |
| 21 Dec 15:00 | 21 Dec 16:50 | 37 / 37 | 37 / 37 | ✔ | ✔ | ✔ | 26 min |

| Source | Hours present at run | Hours present now | Sensor-hours at run vs expected | Sensor-hours now vs expected | Freshness (stored after hour end) |
|---|---|---|---|---|---|
| iDSS Airveda | 22/24 (92%) | 24/24 (100%) | 862 / 1032 (84%) | 955 / 1032 (93%) | median 26 min after hour end |
| iDSS Aurassure | 21/24 (88%) | 24/24 (100%) | 777 / 960 (81%) | 884 / 960 (92%) | median 26 min after hour end |
| CPCB FTI Kidwai Nagar | 21/24 (88%) | 24/24 (100%) | 21 / 24 (88%) | 24 / 24 (100%) | median 26 min after hour end |
| CPCB Nehru Nagar | 18/24 (75%) | 21/24 (88%) | 18 / 24 (75%) | 21 / 24 (88%) | median 26 min after hour end |
| CPCB NSI Kalyanpur | 21/24 (88%) | 24/24 (100%) | 21 / 24 (88%) | 24 / 24 (100%) | median 26 min after hour end |

**Reading the table.**
- **20 Dec 16:00.** Only Airveda was available to the first run (17:03). Its hour came from the afternoon recovery; Aurassure and CPCB for 16:00 were stored at 17:26.
- **04:00 and 05:00 (all networks, CPCB included).** Missing live: the iDSS runs were refused (§7). They were back-filled at 07:38.
- **Airveda count.** Live it was 31–36 sensors an hour until 03:00, then 46–50 from 06:00 to 12:00, falling to about 40 by 13:00–15:00. Ten Airveda sensors had no data from about 20 Dec 08:00–16:00 until 21 Dec 04:00, and the 07:36 back-fill found nothing for them in 00:00–03:00 either.
  - So the evidence points to a source-side gap, not to the driver change from 0.2.4 to 0.2.5. With only 3 refused runs in between, this is not proven.
  - It changes the input mix: M7 used 53–64 QA-ok sensors per hour before 04:00, 84–90 from 07:00 to 12:00, and 69–74 by 14:00–15:00 as Airveda fell back to about 40.
- **CPCB Nehru Nagar 08:00–10:00.** No values were stored, then or since: a source gap.
- **Earlier CPCB gaps.** In 13–19 Dec, FTI had values in 128 of 168 hours and NSI in 104 of 168.
- **Re-stored values.** CPCB values are usually re-stored about 1 h later, and 18 of 54 re-stored station-hours changed value. Truth uses the latest version, and availability the first store time (protocol §8.1).

### 4.2 CAMS, FIRMS and ERA5

| Source | Schedule | Runs in the window | Data stored | Freshness | Notes |
|---|---|---|---|---|---|
| CAMS (`cams-regional` 0.3.0) | hourly :10 | 23 / 24 `ok` (16:11 20 Dec … 16:12 21 Dec); 15:10 **refused** | Hour H stored at H+0:11–0:12 (25 cells). The run at 10:12 also re-stored hours 00–09. | age 0 h at the :50 run for 22 targets; 1 h for 2 | 20 Dec hours carried 33 cells (back-filled set), 21 Dec 25 cells (§8) |
| FIRMS (`firms-fire` 0.3.1) | every 3 h at :40 | 8 / 8 `ok` (18:40 … 15:40) | **0 new `signal.fire` records.** Newest stored detection 30 Nov 20:55; last write 20 Dec 00:48. | — | Cannot tell "no fires" from a silent failure (condition C4). Used only for the fire stratum. |
| ERA5 (`era5-pblh` 0.3.0) | daily 06:00 | 1 / 1 **failed** (exit 1, 21 Dec 06:00, running from its listing source) | Newest observation 30 Nov 23:00 (expected about 16 Dec) | — | Not used by any P1 model (retrospective only) |

## 5. Latency: from observation to prediction

| Step | Time (median; range) |
|---|---|
| Low-cost hour H−1 window ends | H:00 |
| … stored in the registry (iDSS at :25) | H+0:26 (0:25–0:27) |
| CPCB label H−1 stored | H+0:26 |
| CAMS hour H stored | H+0:11 |
| **Prediction issued** (`predicted_at`, data cut) | **H+0:50**; lines written 1–4 s later |
| Data age at issuance (low-cost window end → `predicted_at`) | 0.83 h |
| **CPCB truth for H stored** | H+1:26 |
| **Margin, prediction → truth availability** | **minimum 35.4 min, median 36.3 min** over 654 prospective lines; never ≤ 0 |
| Catch-up lines (05:00 and 06:00, M3–M8) | issued at H+2:50 and H+1:50, after the truth (excluded) |

## 6. Resource consumption

| Item | Value |
|---|---|
| Wall time per hourly run (extraction + container) | 1.5–4.8 s, median about 3 s |
| Extraction | read-only transaction, 60 s timeout. About 160–530 new rows per hour after the bootstrap, which pulled 19,753 rows in under 1 s. |
| Container peak memory | ≤ 74 MiB recorded, against a 2 GiB limit. The 1 s sampler records 0 for sub-second runs (19 of 26 runs), so this is a lower bound on observed peaks, not a measured maximum for every run. |
| CPU | limited to 1 CPU, `Nice=10`. Host: 8 vCPU, 31 GiB RAM, 195 GB free on `/data`. |
| Output (`/data/p1/dryrun`) | 4.1 MB after about 24 h. The eligibility log is about 440 KB per day. For 8 weeks, about 110–150 MB in all. |
| Ops evidence (`in/`, 48 folders kept) | about 3.7 MB per folder, about 180 MB steady state. Extract store 5.0 MB. |

## 7. Interruption, driver upgrade and back-fill (reported separately from live availability)

### 7.1 What happened (PQ-567/568)

1. **05:25, 06:25, 07:25:** the scheduler refused kmc's hourly kanpur-idss runs. Publishing kanpur-idss 0.2.5 had moved the Marketplace listing, and kmc's installed 0.2.4 had no fetchable source ("only 0.2.5 can be fetched — reinstall it").
2. **Before 07:36:** kanpur-admin reinstalled **0.2.5** in kmc with the optional features off. The kmc check found 0 `platform.ingestion_run` and 0 `air.observation_flags` records. With flags off, 0.2.5's output is byte-identical to 0.2.4's on the same inputs (Gate 7 review L1).
3. **07:36:** a back-fill via kmc's own install (`ONLY_MISSING=1`, 21 Dec) wrote 364 hourly readings and left 310 present readings untouched. It also wrote the **in-progress hour 07:00** at 07:38, for 52 Airveda, 38 Aurassure and 1 Atmos sensors. The regular 08:26 run superseded those readings before any run could use hour 07:00 (target 08:00, issued at 08:50).
4. **08:26 onwards:** the hourly runs were normal (0.2.5).

### 7.2 Live: what each hourly run had

| Run | Low-cost hour needed | Present at run? | What was issued |
|---|---|---|---|
| 05:50 | 04:00 | **no** (last stored hour 03:00) | M0–M2c for 05:00 on time. E = M1. M3–M8 held for up to 2 h. |
| 06:50 | 05:00 | **no** | M0–M2c for 06:00 on time. E = M1. M3–M8 held. |
| 07:50 | 06:00 | yes (back-filled 07:38) | the full set for 07:00, on time; M3–M8 for 05:00 and 06:00 as catch-up (truth already known) |

**Live operational availability:**
- **Pipeline (A6):** 24/24 target hours had committed lines.
- **Baselines:** every hour.
- **Low-cost models:** 22/24 hours prospectively.
- **E:** every station-hour. It fell back to M1 for 6 station-hours.
- **CPCB labels 04:00 and 05:00** were also missing live, because CPCB comes through the same driver. So M0/M1 for 05:00 and 06:00 used label 03:00 (2 and 3 h old, within 24 h).

### 7.3 After back-fill: what exists now

| Hour | Live at its run | Now | Stored |
|---|---|---|---|
| 04:00 | 0 sensors, 0 CPCB | Airveda 45, Aurassure 36, CPCB 3/3 | 07:38 |
| 05:00 | 0 sensors, 0 CPCB | Airveda 48, Aurassure 36, CPCB 3/3 | 07:38 |
| 06:00 | — (needed only at 07:50) | Airveda 50, Aurassure 38, CPCB 3/3 | 07:38 |

The back-filled values were used only by:
- the catch-up lines, which are flagged and excluded;
- later daily refits. A refit uses whatever is stored by its time, as the protocol allows for calibration pairs.

**They never revised a committed line.** For retrospective research, the recovered hours are complete.

### 7.4 Other interruptions in the window

- **CAMS 15:10 refused.** The scheduler raised `[ALERT] installed-artefact-missing ds:airawatdeveloper:driver/cams-regional @kmc: 0.3.0: the network refused the lookup (HTTP 500)`.
  - It followed window 1 (PQ-570, 14:00–14:05), which made scheduled runs resolve their pinned version through the network. The 14:10 run did this successfully ("[pin] … running installed 0.3.0").
  - The 15:10 lookup failed 8 minutes after window 2 (15:00–15:02, kernel and app-host restarts). The cause is not established; pre-existing `/v1/components` pool-exhaustion errors are a candidate.
  - The 16:10 run resolved the pin normally. It also re-stored hour 15:00 (retrospective recovery, 16:11); every later run to 23:12 was ok.
  - P1 effect: target 15:00 used CAMS hour 14:00 (1 h old, within 6 h).
- **CPCB Nehru Nagar 08:00–10:00:** a source gap, not recovered (§4.1).

## 8. Platform deploys during the dry run, and their effect

**The dry run depends on:**
- Postgres (`airawat-postgres`, read directly by `extract.sh`);
- the scheduler and kernel (kmc ingestion runs and their writes);
- the network service, for pinned version lookups since PQ-570;
- the kmc drivers kanpur-idss, cams-regional and firms-fire;
- Docker on airos.

**It does not depend on** app-host, automation, `/v1/query` or identity.

**Index builds:** none was run (0 at every window pre-check). The ADR-0907 indexes are still awaiting approval.

| Item | Deployed? (UTC) | Services restarted | In the dry-run data path? | Effect on the dry run |
|---|---|---|---|---|
| PQ-562 scheduler tenant isolation + own-install-only | yes, 20 Dec 16:14 (before the start) | scheduler, app-host | scheduler | none: kmc iDSS 16:26 ok, then the dry run started at 17:03 |
| PQ-565 SDK `aos/assurance.py` | yes, 21 Dec (file added, no restart) | — | in-process SDK of the scheduler | none |
| PQ-568 kanpur-idss 0.2.5 publish → kmc upgrade + back-fill | yes, 05:25–07:36 | — | **yes** | **3 refused iDSS runs; 2 target hours without prospective M3–M8** (§7) |
| PQ-572 modelling runtime 0.3.0 | yes, about 08:37 | — | no | none |
| PQ-573 kernel X-Component-Id binding | yes, 10:00 (kernel restart, healthy 10:00:33) | kernel | kernel (ingestion writes) | none: CAMS 10:12, iDSS 10:25 ok; P1 10:50 exit 0 |
| PQ-571 uninstall lifecycle | yes, 10:56–10:58 | network → kernel → scheduler → app-host | yes | none: iDSS 11:26, CAMS 11:12 ok; P1 11:50, 12:50 exit 0 |
| Window 1: PQ-570 immutable installations (+ 28-record back-fill), PQ-578 schedule owner, PQ-579 reserved run env, PQ-581 automation tenant | yes, 14:00–14:05 | network, scheduler, automation | yes (network, scheduler) | none at once: CAMS 14:11, iDSS 14:26 ok; P1 14:50 exit 0. But it made runs depend on the network version lookup. See the 15:10 CAMS refusal. |
| Window 2: PQ-577 dev-token gate, PQ-586 `/v1/query` push-down (no indexes) on the kernel; PQ-575, 576, 580, 583, 584, 585 on app-host | yes, 15:00–15:02 | kernel, app-host | kernel (writes); P1 does not read through `/v1/query` | **CAMS 15:10 refused** (network lookup HTTP 500; cause not established). iDSS 15:26 ok; P1 15:50 exit 0. |
| PQ-589-DEPLOYED `SUBSCRIPTION_ENFORCE=1`; personal apps cannot write subscriptions | yes, automation recreated 15:15, app-host 15:36 | automation, app-host | no: P1 emits no events | none. kmc subscriptions still 4. |
| PQ-574 publish guard; images 20261221a | prepared / built, **not deployed** | — | — | none |
| PQ-588 installed app version decides bundle | prepared, **not deployed** | — | — | none |
| PQ-589 images 20261221b/c (except automation) | built, **not deployed** | — | — | none |
| PQ-590 token-less installation rows | prepared, **not deployed** | — | — | none |
| PQ-567 / PQ-587 S1–S3 validation in airawatdeveloper | read-mostly work, 05:16–05:31 and 09:51–14:00 | none | shares Postgres | none. Heavy reads were kept out of :20–:35 and :45–:55. P1 exit 0 throughout. |

**No dry-run hourly run failed or ran late because of a deploy.** Two ingestion runs feeding it did not happen:
- the three kmc iDSS runs at 05:25–07:25, which were a publish side-effect;
- the CAMS run at 15:10.

**Data properties found, recorded for the protocol (§19), not acted on:**
- **CAMS version mixing in the extract (fixed under C3, 22 Dec).** The dry-run `extract.sh` kept every pulled version of a CAMS cell-hour and averaged them all. That included cells present only in the back-fill. A re-stored hour was averaged across versions and cells, and stamped with the newest store time.
  - **Verification of the fix,** offline on all 34 retained `in/` folders. The new CAMS block was run against the extract store, with each run's own cut. The old and new values for the hour each run predicted:

    | Target (20 Dec) | Old (dry run) | New (C3) | Why it changed |
    |---|---|---|---|
    | 17:00 (the 17:50 run's hour) | 78.46 | 77.42 | 33 cells instead of the fixed 25 |
    | 18:00 | 74.06 | 73.08 | 33 cells |
    | 19:00 | 72.46 | 71.54 | 33 cells |
    | 20:00 | 74.24 | 73.32 | 33 cells |
    | 21:00 | 76.30 | 75.36 | 33 cells |
    | **22:00** | **165.39** | **196.60** | 9 superseded 17:04 rows (8 back-fill-only cells) mixed with the 25 re-stored at 22:11 |
    | **23:00** | **164.99** | **195.22** | as 22:00 |

  - **Every other hour is unchanged.** Over all runs, the 273 hour-instances with one version over exactly the 25 listed cells are **identical** (value and `stored_at`). That covers every 21 Dec target hour. Only hours with superseded versions (2,438 instances) or non-list cells (13,594, mostly the back-filled 1–20 Dec history) changed. 33 hour-instances at the 21-day window edge (29 Nov, a non-list cell only) are no longer produced; none is a target hour.
  - My earlier estimate of the 20 Dec effect (−2.6 µg/m³) compared against the 33-cell latest mean. Against the fixed 25 cells, the mixing depressed M2 by about 31 µg/m³ at 22:00–23:00.
  - Low-cost and CPCB readings were never affected: the runner itself takes the latest version stored at or before the cut.
  - **New test:** `tests/test_extract_cams_c3.py` covers latest version, fixed list and post-cut rows. It passes, as does `test_ops_tools.py`. The new `extract.sh` has sha256 `7486c49b…e9bfb5cc`.
- **CAMS cell set.** It changed from 33 cells (back-filled 20 Dec hours) to 25 (live 21 Dec hours). The "city value" is the mean of whichever cells are stored.
- **Calibration inputs** (pre-P1 data, not outcomes). The daily M6/M7 network gains are Airveda ×2.8–2.9 and Aurassure ×6.3, against the frozen M5 gains of ×1.45 and ×2.76 (Oct–Nov).
  - This is the regime shift that adaptive calibration is meant to absorb. M5 stays frozen by design (H2).
  - For retrospective research and iDSS, not for P1: why Aurassure now reads about 6× CPCB.

## 9. P1 as an independent experiment alongside product testing

**Owner direction (22 Dec).** P1 runs as an independent scientific experiment. Product testing proceeds at the same time: Air Explorer in airawatdeveloper and a restricted KMC preview. Product work must not alter P1's inputs, the frozen runner or its schedule.

### 9.1 How P1 stays isolated from product changes

| Protection | How it works |
|---|---|
| **Separate runner** | P1 runs only in its own container (`p1-runner`, image ID `sha256:84337356…`), started by its own systemd timer. It is not a platform component and is not installed in any organisation. No Marketplace publish, install, upgrade or uninstall can reach it. The product engines (S1–S5) are separate copies in airawatdeveloper and never write to the P1 log. |
| **Frozen code hash** | Every line carries `code_sha256 070c7305…`, `config_sha256 4e5ea724…` and the freeze commit. A changed runner shows up on the very next line and breaks comparability, so it is forbidden except by amendment (protocol §16). The weekly report checks that all lines carry the frozen hashes. |
| **Data-cut rules** | Inputs are read read-only from kmc's registry. Only values stored at or before the run's cut (`stored_at`) are used, and there is no override path. Product apps that *read* kmc data cannot change what P1 sees. Writes into kmc's `air.sensor_reading` / `cell.cams` by anything other than kmc's own ingestion installs are not permitted during P1. If any occurred, they would be visible by agent and `tx_from`. |
| **No outputs to act on** | P1 writes only its append-only log. It emits no events, so no product subscription, case or Inbox item can be triggered by it. The isolation check (protocol §14) proves this weekly. |
| **Schedule** | The :50 timer belongs to P1 alone. Product jobs keep heavy reads out of :45–:55, as the S1–S3 validation did. |
| **Shared dependencies** | These are the real coupling: kmc's ingestion drivers, scheduler, kernel, network and Postgres (§8). A product deploy that touches them is logged against P1 (condition C5) and never leads to a model change. |

### 9.2 What starting the official 8-week run needs from the owner

1. **Approve** `p1-protocol-FROZEN.md` and the five choices in `interpretations-for-approval.md` (recommended: all five as implemented).
2. **Approve the freeze commit (C1)**: the exact runner source plus the protocol.
3. **Decide C3** (CAMS extract: fix, recommended, or accept) and **C5** (change control for kmc's drivers during P1).
4. **Say "start".** P1 then starts at the next :50 UTC run, after the operator completes C2 (new output folders, start hour, freeze commit, isolation baseline). It ends 56 days (1,344 target hours) later. Weekly scientific and operational reports follow; no criterion changes.

### 9.3 Expected resource use over 8 weeks

| Resource | Expected |
|---|---|
| CPU | about 3 s per hour, 1 CPU cap, `Nice=10`: about 1.2 CPU-hours in total |
| Memory | under 100 MiB peak, against a 2 GiB cap |
| Registry load | one read-only extraction per hour, about 200–500 new rows, under 1 s, 60 s timeout |
| Disk | output 110–150 MB; ops evidence about 180 MB rolling; extract store about 5 MB |
| People | about 1 h a week for the reports and the isolation check; incidents as they occur |

## 10. Recommendation: GO, with conditions

The pipeline did what the protocol needs:
- it ran every hour without a runner failure;
- it kept isolation;
- its log is intact and leakage-free;
- it showed the AM-3 behaviour under a real ingestion outage: baselines and E kept going, low-cost models were deferred, and back-filled data never revised a committed line.

**Nothing found requires a change to the frozen image, models or criteria.**

**Start rule:** P1 starts at the first :50 UTC run after the owner approves the frozen protocol and the five interpretations, once C1–C2 are done and C3–C4 are decided.

| # | Condition | Blocking? | Who |
|---|---|---|---|
| C1 | Commit the exact runner source (`…/tmp/gate5/p1-runner`, hashes in protocol §0) together with `p1-protocol-FROZEN.md`; record the freeze commit. Commit `6b6e726` holds an older runner (1.0.0), not what the image runs. | **yes** | operator (with the owner's commit approval) |
| C2 | Switch `/etc/p1/p1.env` to P1 values: <br>• `P1_PROTOCOL_COMMIT` = the freeze commit; <br>• `P1_START_HOUR` = the hour of the first run; <br>• new empty `P1_OUT` (uid 10001) and `P1_HOME`. <br>Then run `isolation_check.sh --init` before the first run, and check it after. Keep the dry-run folders as evidence. | **yes** | operator |
| C3 | **Approved 22 Dec: FIX (done, §8).** CAMS extract: either fix `extract.sh` to average only the **latest version per (cell, hour)** stored at or before the cut (and to use a fixed cell list), verified offline against the retained `in/` folders; or accept the mixing as a documented limitation of M2/M2c. Recommended: fix. It is a host tool, outside the image, so no new dry run is needed. | decision needed before start | owner (decide), operator |
| C4 | FIRMS: confirm that 0 detections since 30 Nov is real, for example from the driver's run output or the FIRMS API for the same area and days. Until confirmed, the fire stratum is reported as "not verified". | no (strata only) | operator |
| C5 | Change control during P1: <br>• no publish of kanpur-idss, cams-regional or firms-fire versions that affect kmc's installs; <br>• announce any deploy touching the scheduler, kernel or network to the P1 ops log; <br>• include scheduler `[ALERT]` lines for kmc drivers in the weekly operational report. <br>PQ-570 now pins installs, which prevents a repeat of PQ-568. The 15:10 case shows that the pin lookup is itself a dependency. | no (operational) | owner, operator |
| C6 | Add `SecurityOpt` and `PidsLimit` to the per-run inspect line, and keep each run's inspect JSON (ops tool only, outside the image) | no, recommended | operator |
| C7 | ERA5 daily run failing (exit 1), nothing after 30 Nov | no (not used by P1) | operator, outside P1 |

**No-go triggers:** if C1 cannot reproduce the hashes in §0, rebuild from the committed source, re-run the tests and run a new 24 h dry run.

## 11. Outstanding limitations (carried into P1)

- **Intervals** are absent for about the first 4 days.
- **E** fell back to M1 during low-cost outages. It is scored per method, never as M8.
- **Inputs at first issuance** depend on supplier timing:
  - iDSS hourly at :25;
  - CAMS hourly at :10;
  - CPCB values sometimes revised an hour later;
  - sensors appear or disappear at the source (the 10 Airveda sensors).
- **Monitoring limits:**
  - The memory sampler cannot see sub-second runs.
  - For 9 of the first 11 runs the isolation settings rest on the script, not on per-run evidence (§2.2).
- **The two refused-run causes are only partly explained:**
  - The publish side-effect (PQ-568) is understood, and its fix (PQ-570) is deployed.
  - The 15:10 network lookup failure is not explained.
- **Three city-centre stations only.** Peaks are under-predicted (retrospective).

## 12. Evidence (all read-only)

- **Journal:** `journalctl -u p1-runner.service` and `-u p1-alert@*`, 20 Dec 16:50 → 21 Dec 23:53.
- **Dry-run output and ops files:**
  - `/data/p1/dryrun/{predictions,estimates,eligibility,faults}/*.ndjson`, `runs/2026-12.log`, `state/state.json` and `gains.json`;
  - `/data/p1-ops-dryrun/ops/{runs.ndjson,last_inspect.json,last_inspect.txt,last_run.*,isolation_*.txt,isolation_baseline.env}`;
  - `/data/p1-ops-dryrun/extract/*_store.csv`, `in/*/now.txt`.
- **Registry** (read-only transactions, 30–60 s timeouts): kmc `platform.schedule` versions (run history), `signal.fire` and `cell.boundary_layer` coverage, and the isolation counts.
- **Logs:** the scheduler's JSON log file (`[pin]`, `[ALERT]`, `[v2]` and `[SC5]` lines).
- **Ops log:** PORT-QUEUE PQ-562 … PQ-590, WINDOW-1/2-DEPLOYED, PQ-571/573/589-DEPLOYED.
- **Not used:** `/etc/p1/p1.env` beyond its non-secret keys (`P1_HOME`, `P1_OUT`, `P1_TOOLS`, `P1_IMAGE_TAG`, `P1_PROTOCOL_COMMIT`, `KEEP_IN_DIRS`; there are no others); no secret, token or environment dump.
