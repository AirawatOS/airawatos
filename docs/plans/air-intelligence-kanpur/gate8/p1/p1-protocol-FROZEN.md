# P1 prospective shadow validation: FROZEN protocol (Air Intelligence, Kanpur)

**Status: FROZEN.** Approved by the owner on 22 December 2026: this protocol, the five interpretations as recommended, condition C3 = fix the CAMS extract, and start. Prepared 21 December 2026 from the Gate 5 draft (`gate5/p1-protocol.md`, sha256 `0dcfca6c…c77d3e960`), amendments AM-1 to AM-3, the statistics and timestamp documents of the runner, the Gate 6 v3 impact check and the 24-hour dry run (`dryrun-report.md`).

**What freezing means.** Nothing in this file, the runner image, its configs or the eligibility rules changes during P1. Any change is an amendment under §16: dated, justified, reported separately and **never retroactive**.

## 0. Freeze record

| Item | Value |
|---|---|
| Protocol file | this file. Its sha256 is computed after the final edit and recorded in the approval commit message and the P1 start note. It is never written into the file itself. |
| Freeze commit | the commit that adds this file **and** the exact runner source (see the "Source" row). It is written into every P1 line as `protocol_commit` (env `P1_PROTOCOL_COMMIT`). The dry-run value `DRYRUN-not-frozen-6b6e726` must not appear in P1. |
| Runner image | `p1-runner:g6-6b6e726`, image ID `sha256:84337356cbba85630fc7ca410302f961a2bd7cbd6bcd0c0a0ae73b79eac49c5a` (built on airos 2026-12-20 15:33 UTC; python 3.12.15, numpy 2.3.5, pandas 2.2.3) |
| Runner version | `p1-runner-1.1.0` |
| `code_sha256` (runner.py, qa.py, eligibility.py, eligibility_v11.py, detectors.py, ledger.py) | `070c730551d738ed3f6d8af3e60dc9b5b3136c78ea867cb6a10bf042bb31bd57` |
| `config_sha256` (p1_models.json, p1_runner_config.json, fault_schedule.json) | `4e5ea724489d5bb170d85ba6973accd150827178585335e88036e313c0ee39df` |
| Config files (sha256) | `p1_models.json` 7568a86c…5bd679 · `p1_runner_config.json` 8f6f09e0…8763ed · `fault_schedule.json` 80684d78…67edc42 · `VENDORED.json` f934cc2c…c47c139 |
| Image build inputs (sha256) | `Dockerfile` acf24a9b…883895 · `requirements.txt` 8a228ee1…26640ab · `run.sh` 941b7514…6628af · `score.py` 630df52a…2377fe |
| Host tools (sha256, as deployed to `/opt/p1/tools` for P1) | `extract.sh` **7486c49b…e9bfb5cc** (C3 fix, see below; the dry run used 80c02dba…cdf46) · `p1-hourly.sh` 41d60b0f…d34ee · `isolation_check.sh` 6aee9e4d…3e |
| Eligibility | `eligibility-rules-1.1.0`, on top of the vendored `eligibility-rules-1.0.0` |
| QA | `qa-basic-0.1.0 (P1 reimplementation) + clip-hours-1.1.0` |
| C3 change (22 Dec, before any P1 data) | `extract.sh` now averages only the **latest version per (cell, hour) stored at or before the cut**, over a **fixed list of the 25 cells** of kmc's live `cams-regional` series. It is a host tool outside the image: the runner's `code_sha256` and `config_sha256` are unchanged. Verified offline on the 34 retained dry-run inputs (`dryrun-report.md` §8). Adding its new sha256 here changed this file's hash, so the protocol was re-frozen: the first freeze (21 Dec draft) had sha256 `936197d3…28e46`; the final sha256 is recorded in the freeze commit message and the P1 start note. |
| Source | `…/tmp/gate5/p1-runner`. Its code and config hashes are **identical** to those in all 930 dry-run prediction lines (20 Dec 17:03 → 21 Dec 23:50). It is committed at `docs/plans/air-intelligence-kanpur/gate5/p1-runner/` in the freeze commit. Before that, commit `6b6e726` held an older runner (1.0.0, without AM-3 or E). All 14 runner files in the image (`/app`) were checked byte for byte against the committed copy. |

The image tag names the Gate 6 build based on commit `6b6e726`. The **identity** of what runs is the image ID plus the two hashes above. These are checked on every line.

## 1. Purpose and hypotheses

P1 tests **prospectively**, over 8 weeks, whether the Gate 4–6 findings hold out of sample. Each prediction is recorded before its reference value exists.

| ID | Hypothesis (pre-registered) | Primary comparison |
|---|---|---|
| H1 | Eligibility-aware adaptive calibration of the low-cost network estimates reference PM2.5 at a held-out CPCB station better than reference-only interpolation | M7 vs M1, MAE, leave-station-out |
| H2 | Adaptive calibration beats static calibration | M6 vs M5 |
| H3 | Eligibility gating does not make results worse than all-anchor adaptive calibration, and limits damage from a faulty anchor | M7 vs M6 (MAE and worst-week MAE) |
| H4 | Calibrated spatial estimation (regional + neighbourhood residual) beats the regional estimate alone at held-out stations | M8 vs M7, against the 2 µg/m³ practical threshold (§8.5) |
| H5 | The 80% intervals of the calibrated models cover 0.75–0.85 of reference values | M6–M8 coverage |
| H6 | Operational CAMS (as fetched at prediction time) is worse than the calibrated network | M2 vs M7 |

Persistence (M0) is reported as the at-station ceiling. It is **not** a spatial method.

## 2. Three strands, kept separate

| Strand | What it is | Where it is reported | May it change P1? |
|---|---|---|---|
| **Prospective evaluation (P1)** | The lines in the P1 prediction log, scored against later CPCB values under §8 | weekly P1 reports, final P1 report | Not applicable: this *is* P1 |
| **Retrospective research** | Replays and analyses of stored data: the v2 and v3 November replays, the t↔t alignment sensitivity, ERA5 comparisons, the CAMS version check, anything computed after the fact | separate documents, always labelled "retrospective" | **No.** Its findings can only lead to a future amendment (§16) or to P2 |
| **Product development** | The S1–S5 components, engines, apps and UI built from the frozen reference code (implementation roadmap) | development tenant only | **No.** Nothing routes to officers. Component outputs never enter the P1 log. |

A number from one strand is never presented as a number from another. In particular:
- dry-run and replay numbers are not P1 results;
- E is never presented as M8.

## 3. Data and availability: only what exists at prediction time

| Input | Source (tenant kmc) | Used for | Availability rule |
|---|---|---|---|
| Low-cost PM2.5: Aurassure, Airveda | `air.sensor_reading` (kanpur-idss, hourly at :25) | M3–M8, E | Hour *t* is usable once stored, normally by t+1:26. Values that arrive later are **never** back-filled into a committed prediction. |
| **Atmos: excluded** (AM-2) | — | nothing | Its registry timestamps are offset by about 5–6 h: its daily cycle matches CPCB only when shifted +5 h (r 0.95, against −0.18 unshifted). This is a source or labelling defect under investigation, **not** an exclusion for poor performance. Every line records `excluded_origins: {"atmos": "atmos_timestamp_offset_unresolved"}`. Re-inclusion is a dated amendment, never retroactive. |
| CPCB PM2.5 (FTI Kidwai Nagar, Nehru Nagar, NSI Kalyanpur) | `air.sensor_reading`, origin caaqms | **Truth**; also M0/M1 and calibration pairs (past only) | A prediction for target H may use CPCB labels ≤ H−1 only |
| CAMS PM2.5 | `cell.cams` (cams-regional, hourly at :10) | M2, M2c | the value stored at prediction time |
| FIRMS fires | `signal.fire` (every 3 h) | reporting strata only | as stored |
| ERA5 boundary layer | `cell.boundary_layer` | **not used** by any P1 model (about 5 days late) | retrospective comparison only |
| Sensor eligibility | v1.1 rules (§9) | M7, M8 | computed daily at the first run at or after 00:30 UTC, from data up to the end of the previous day |

**Availability is decided only by `stored_at` (the registry's `tx_from`).**
- **No override of availability time is permitted, for any purpose.** No back-dated cut, and no "as-of" replay presented as prospective.
- The integrated S1–S3 validation (F2) showed that a retrospective run with an availability override is not equivalent to a prospective one: about 10% of eligibility classes differed.
- The runner has no override path, and none may be added during P1.

## 4. Time alignment (frozen)

- Low-cost hour *t* is paired with CPCB label *t+1*. A prediction for target H, the CPCB label hour, uses low-cost hour H−1 and CPCB labels ≤ H−1.
  - Gate 5 found this offset for 13 of 17 sensors.
  - It improves the Kalman MAE in 9 of 10 pairs.
- t↔t alignment is a **sensitivity analysis only**. It is computed retrospectively at the end of P1 (§2), and never replaces the primary result.
- If iDSS or CPCB documentation later establishes the labelling conventions, an amendment may be filed. The pre-registered alignment stays the primary result.
- Five times are kept distinct (`timestamp_policy.md`):
  - physical observation;
  - aggregation window;
  - label;
  - availability (`stored_at`);
  - issuance (`predicted_at`, `written_at`).

## 5. Models (frozen; `p1_models.json`, `p1_runner_config.json`)

| ID | Model | Calibration | Update |
|---|---|---|---|
| M0 | CPCB persistence at the station: last QA-ok value with label ≤ H−1, at most 24 h old | — | none |
| M1 | CPCB interpolation: inverse-distance-squared weighting of the **other two** stations' last QA-ok values (label ≤ H−1, at most 24 h old) | — | none |
| M2 | Operational CAMS, raw: hour H, otherwise the latest stored hour within 6 h | — | none |
| M2c | CAMS with a static log-linear correction, log(cpcb) = 0.9673 + 0.7051·log(cams), fitted 7 Oct – 30 Nov 2026 | Gate 4 | **frozen** |
| M3 | Raw low-cost city median | — | none |
| M4 | QA-screened low-cost city median (QA §0) | — | none |
| M5 | Static per-network gain (Airveda 1.4507, Aurassure 2.7568), fitted 7 Oct – 30 Nov 2026 | Gate 4 | **frozen, never updated** |
| M6 | Adaptive, all anchors: per-network gain = median log ratio over (LC_t, CPCB_t+1) pairs within 2 km of a CPCB station, previous 7 days, ≥ 24 pairs | rolling | daily, past data only |
| M7 | **Eligibility-aware adaptive (v1.1, AM-1).** Network gain = reliability-weighted median of the pooled pairs of anchors **not** classed `suspected_faulty` or `restricted` that day. Anchors with < 12 pairs or weight 0 contribute nothing. Carry-forward ≤ 3 days. Clipped Aurassure hours are QA-flagged per hour. | rolling | daily |
| M8 | Calibrated spatial: M7 regional × neighbourhood residual over the 8 nearest calibrated sensors (decorrelation 9 km, shared fraction 0.35) | as M7 | daily (calibration), hourly (residual) |
| **E** | **Fallback estimate (AM-3)**: one line per (station, hour), the first available of M8 → M7 → M1 → M2c → M0 (M0 only if ≤ 3 h old). It records the method, why each higher level was unavailable, input freshness and validity limits. | — | — |

**Rules for E:**
- It is logged separately (`estimates/`).
- It never replaces a model line.
- It is scored **per method used**, and is never pooled with or presented as M8.

**Leave-station-out (every model except M0):**
- The prediction for station S uses no data from S.
- It uses no calibration pair whose nearest reference is S.
- S's CPCB column is removed before that instance's eligibility and gains are computed.
- Three independent instances run, one per held-out station.

**Intervals:**
- Each M6–M8 line carries an 80% split-conformal interval.
- It is computed on the previous 14 days of that instance's **out-of-sample** log residuals: truth stored after the prediction and before the refit.
- It is recomputed daily, and needs ≥ 3 distinct days. Until then the interval is null (in P1, roughly days 1–4).

**Allowed updates during P1:**
- only the daily refits above;
- no hyper-parameter, threshold, feature, QA or eligibility-rule change.

## 6. The five runner interpretations (frozen on approval)

These are as recommended in `interpretations-for-approval.md`. If the owner picks an alternative, the runner is changed, a new image is built, the hashes in §0 are replaced, and a new dry run of at least 24 h is run **before** this protocol is frozen.

| # | Frozen reading |
|---|---|
| I1 | M7 network gain = **weighted median** of pooled pair log ratios, weighted by the anchor's `reliability_weight` (not the weighted mean of per-anchor medians) |
| I2 | Aurassure clip flag = the value exactly 700.0, **or** ≥ 3 consecutive hours all ≥ 650 with max/min ≤ 1.02. As-of: the first plateau hours are flagged once the third hour arrives. |
| I3 | Interval widths use the instance's own past out-of-sample residuals, i.e. errors at its held-out station, stored before the refit. Point predictions, gains and eligibility never use that station's data. |
| I4 | Targets are CPCB label hours. M0–M2c are issued for every hour at its first run, whether or not low-cost data exist. M3–M8 are issued once low-cost hour H−1 is stored. If it is still missing 2 h after H (`lc_wait_hours` = 2), they are issued as null lines with the reason. (AM-3) |
| I5 | Staleness: CPCB ≤ 24 h (M0, M1); CAMS ≤ 6 h (M2, M2c); persistence in E ≤ 3 h. Ages are recorded on every line; "reference offline" = at least one other CPCB station with no QA-ok value in the last 3 h. |

## 7. Ledger, leakage guard and idempotence

**The log.** Every line carries:
- `y_pred` and, for M6–M8, `pred_lo`/`pred_hi`;
- `null_reason`, `inputs_present` and `inputs` (sensors, hours, labels and ages, gains with anchors and weights, gated anchors, excluded origins);
- `inputs_max_stored_at`, `predicted_at`, `written_at` and `truth_known_at_prediction`;
- `target_definition`, `protocol_commit`, `config_sha256`, `code_sha256` and `eligibility_version`;
- a sha256 chain (`prev`, `chain`) across files in name order.

**On start**, the runner verifies every chain and refuses to append to a broken log.

**The leakage guard** raises before commit if:
- any input was stored after `predicted_at`;
- a low-cost hour ≥ H was used;
- a CPCB label ≥ H was used;
- a gain was fitted after `predicted_at`;
- a leave-station-out instance used its held-out station.

**Idempotence:**
- Re-running an hour writes nothing.
- Missed hours are caught up within 48 h. A caught-up line whose truth was already stored is flagged `truth_known_at_prediction: true`.

## 8. Evaluation

### 8.1 Population

**A scored row** is a (station, CPCB label hour H) in the P1 window where:
- the CPCB value is QA-ok, **and**
- the line was committed **before** the reference was stored: `committed_at = max(predicted_at, written_at)` < `tx_from`, the earliest `stored_at` of that (station, hour).

**The truth value** is the latest stored version in the truth extract. CPCB hours are often re-stored about 1 h later, sometimes with a changed value. Weekly reports use an extract taken at least 48 h after the week ends. The final report uses an extract taken 7 days after P1 ends. Each extract's time and sha256 are recorded.

**Excluded rows:** rows whose truth was already known at commit are excluded from primary scoring and counted.

**Populations:**
- Paired comparisons use the rows where both models have a value.
- The acceptance criteria use the common population of M1, M6, M7 and M8.
- Nulls are never imputed.

### 8.2 Metrics

- MAE, bias, RMSE, R² and median absolute percentage error;
- 80% interval coverage and mean width;
- SD of the daily bias and worst-week MAE;
- for episodes (CPCB ≥ 120 for ≥ 3 consecutive QA-ok hours): episode MAE and peak error.

### 8.3 Strata (all reported)

- held-out station;
- calibration network;
- ISO week;
- CPCB regime (< 60, 60–90, 90–120, 120–250, > 250 µg/m³);
- gain age;
- fire tertile (upwind index, from FIRMS);
- robustness during outages:
  - anchors with weight > 0 (0, 1, 2, 3+);
  - hours since the newest anchor pair;
  - a reference station offline.

### 8.4 Acceptance criteria (judged at the end of week 8 on the full common population)

| Criterion | Threshold |
|---|---|
| A1 (H1) | M7 MAE < M1 MAE overall, **and** at ≥ 2 of 3 stations |
| A2 (H5) | M7 and M8 80% coverage within 0.75–0.85 overall, on rows that have an interval |
| A3 | M7 MAE ≤ 30 µg/m³ overall; bias within ±10 µg/m³ |
| A4 (H3) | M7 worst-week MAE ≤ M6 worst-week MAE |
| A5 | No week where M7 MAE > 2 × M1 MAE |
| A6 | Pipeline availability: committed prediction lines for ≥ 90% of window hours |

**Reporting rules:**
- Results are reported whether they pass or fail.
- **No criterion is changed after P1 starts.**
- A6 measures the pipeline. Low-cost outages are reported separately as source availability (a) and conditional model availability (b) (`stats_methodology.md` §6).

### 8.5 Statistics (`stats_methodology.md`, `score.py`)

| Item | Frozen value |
|---|---|
| Method | circular moving-block bootstrap of the paired MAE difference over the hourly series. The three stations of an hour stay together. |
| Block length | **24 h (primary)**; 168 h always reported alongside |
| Resamples | **2,000** |
| Seed | **20261220** |
| Output | 95% percentile CI and bootstrap SE, overall and per held-out station |
| Comparisons | H1 M7−M1, H2 M6−M5, H3 M7−M6, H4 M8−M7, H6 M2−M7; additionally M2c−M7 and M8−M1 |
| M8 vs M7 practical threshold | **2 µg/m³**, judged on the 24 h-block CI. Entirely below −2: M8 better by a meaningful margin. Entirely above +2: M8 worse. Entirely within ±2: no meaningful difference. Crossing ±2: **inconclusive**. |
| Power note | MDD ≈ 2.8 × SE₈w, with SE₈w ≈ SE × √(window hours / 1,344) |
| Not done | no multiplicity correction (each of the six hypotheses is reported with its CI); no model selection on P1 results; no exclusion of hours by hand |

**Three stations only:**
- Spatial generalisation is tested at three city-centre points, 4.7–11.9 km apart.
- Station-level conclusions have wide uncertainty.
- Performance at the edges of the area of interest is **not** tested.

## 9. Sensor eligibility (frozen)

**The rules:**
- `eligibility_v11.py` on top of the vendored v1.0 rules.
- The clipping-restriction rule is disabled, because clipped hours are QA-flagged instead.
- Hard-gate classes: `suspected_faulty` and `restricted`.

**The classes:**
- reference anchor;
- anchor eligible;
- spatial eligible;
- transfer eligible;
- observation only;
- restricted;
- suspected faulty;
- insufficient evidence.

**Assessments:**
- Every assessment carries its reasons and evidence.
- **No sensor is excluded by hand.**

**Disclosure:** the rules contain no sensor ids, but they were written knowing from Gate 4 that `idss-ehaej1m3` was suspect. In the dry run it was classed `suspected_faulty` in every instance on both days, and listed as a verification case.

## 10. Missing data, interruptions and back-fill

- Hours with no CPCB truth are not evaluated.
- A model that cannot produce a value records `null` with a reason. Nulls are never imputed.
- **Back-filled data never revise a committed prediction.**
  - A line first issued after its truth was stored, for example after a back-fill, is flagged `truth_known_at_prediction: true` and excluded from primary scoring.
- Each weekly operational report shows two things **separately**:
  - (i) what was available to each hourly run at its run time (live operational availability);
  - (ii) what exists after any retrospective recovery.
- Driver or component changes in the ingestion path are recorded with their date, version and evidence of output equivalence (§13).

## 11. Synthetic fault injection

- Once per ISO week, a parallel shadow copy of M6 and M7 runs with a fault injected into one anchor.
  - The anchor is drawn with that week's pre-generated seed (`fault_schedule.json`, master seed 20261220, 2026-W41 to 2027-W13).
  - The faults are: gain ×0.4, gain ×2, drift 2%/day, timing +1 h, and frozen.
- Fault lines go to `faults/` only and never affect primary predictions.
- They are reported as "contamination robustness".

## 12. Duration and start rule

**Duration:** 8 weeks = 56 days = 1,344 target hours from the start hour.

**Start:** P1 starts **only after the owner approves this protocol and the five interpretations**, at the **first scheduled :50 UTC run after the approval**, and only once preconditions P1–P6 are met. No earlier hour is ever predicted or scored as P1.

The start hour, `P1_START_HOUR`, is the hour of that first run. For example, a first run at 17:50 UTC gives `P1_START_HOUR=<date>T17:00Z`. It must never be set earlier, because catch-up would then issue lines whose truth is already known.

| # | Precondition (checked and recorded in the start note) |
|---|---|
| P1 | Owner approval of this protocol and of I1–I5 (dated) |
| P2 | The runner source whose hashes match §0 is committed together with this file. The freeze commit is recorded. |
| P3 | `/etc/p1/p1.env` is switched to P1 values: <br>• `P1_PROTOCOL_COMMIT=<freeze commit>`; <br>• `P1_START_HOUR` as above; <br>• `P1_OUT` = a **new, empty** directory owned by uid 10001 (never `/data/p1/dryrun`); <br>• `P1_HOME` = a new ops directory. <br>The image tag is unchanged, or a retag of the same image ID. |
| P4 | `isolation_check.sh --init` baseline recorded for the new `P1_HOME` before the first run |
| P5 | Ingestion is live for iDSS, CAMS and FIRMS in kmc, from kmc's own installs at pinned versions |
| P6 | The dry-run conditions in `dryrun-report.md` §10 are closed or explicitly accepted by the owner |

**End:** the last target hour is start + 1,343 h. The timer is then stopped. The final truth extract is taken 7 days later (§8.1).

## 13. Operations

- **Schedule.** The systemd timer runs at **:50 UTC** every hour. The sequence is:
  1. read-only extraction (`extract.sh`: read-only transaction, 60 s statement timeout, seq cursor with overlap);
  2. the runner, in a container with `--network none --read-only --tmpfs /tmp --memory 2g --cpus 1 --pids-limit 256 --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges`;
  3. inspect before start, recorded for every run, plus 1 s memory sampling.

  A failure triggers `p1-alert@`.
- **Manual runs.** Operators may start an extra run, for example after a fix. It can only issue hours not yet issued, and never revises a line. It is logged with its reason in the ops log.
- **Data path dependencies.** The registry (Postgres), the kmc ingestion schedules (scheduler + kernel writes), the network service (version lookups for pinned installations), and the drivers kanpur-idss, cams-regional and firms-fire installed in kmc.

  Any platform change to these during P1 is recorded with a dated note:
  - the PORT-QUEUE id;
  - the time window;
  - the effect on the next runs.

  **No model change follows from a platform change.**
- **Driver upgrades.** An ingestion driver may be upgraded during P1 only by kmc's administrator, flags off. Before or with the upgrade:
  - output equivalence is shown on the same inputs;
  - the change is reported in the weekly operational report.

## 14. Isolation (no actionable outputs)

The runner:
- reads one input folder read-only;
- writes one append-only output folder;
- has no network, no credentials and no registry writes, so it emits no events, and no subscription can match.

**Checks, before start and weekly** (`isolation_check.sh`):
- 0 registry writes by any `p1` agent;
- the kmc subscription count is unchanged;
- 0 new kmc `platform.case`, `platform.task` or `platform.inbox_item` records attributable to P1 or air outputs;
- the last container shows `NetworkMode=none`, `ReadonlyRootfs=true`, `User=10001`, `CapDrop=[ALL]` and `no-new-privileges`;
- prediction time precedes reference availability for every scored row.

## 15. Stop conditions

| Condition | Action |
|---|---|
| Any registry write, case, task or Inbox item attributable to P1 | **Stop immediately.** Report within 24 h. |
| Ingestion completeness < 70% for 48 h | Pause scoring for those hours and report. Continue when data return. The window is extended only by a dated amendment. |
| CPCB outage at a station > 7 days | Continue; report that station separately |
| Runner failure > 6 h | Restart. Hours with no committed line count as unavailable (A6). |
| A broken hash chain | The runner refuses to append. Investigate, report, and resume only into a new chained folder by dated amendment. Never edit lines. |
| A security fix or platform change that alters the data path | Dated note; no model change |

## 16. Amendment procedure

**Who may amend.** Only the owner may approve an amendment, in writing.

**What each amendment records:**
- an id (AM-4, AM-5, …);
- the date and time of approval;
- the text;
- the justification;
- whether it was written with knowledge of any P1 result (and which);
- the hours it applies from: never earlier than the first run after approval.

**Where it is recorded:**
- in `p1_runner_config.json` `amendments` when it changes the runner (new image, new hashes, new `config_sha256` on every later line);
- in this file's amendment log in every case.

**Rules:**
- **Never retroactive.** Lines committed before an amendment are scored under the protocol in force when they were committed.
- Pre-amendment and post-amendment periods are reported separately, as well as together.
- Acceptance criteria A1–A6, the statistics in §8.5 and the alignment in §4 cannot be amended during P1. A change to them requires a new study.

**Amendment log**

| Id | Date | Title | Before any P1 data? |
|---|---|---|---|
| AM-1 | 2026-12-20 | M7 = eligibility v1.1 (reliability-weighted median; hard gate only `suspected_faulty`/`restricted`; clip flag per hour) | yes |
| AM-2 | 2026-12-20 | Exclude origin atmos (`atmos_timestamp_offset_unresolved`) | yes |
| AM-3 | 2026-12-20 | Baselines issued when low-cost data are missing; fallback estimate E | yes |

## 17. Reporting

**Weekly** (both reports change no criterion):
- **Scientific report:** metrics by strata, paired comparisons, fault-injection results, eligibility changes and their reasons.
- **Operational report:**
  - availability (a)/(b)/(c);
  - live availability versus after recovery;
  - ingestion completeness per source;
  - latency;
  - isolation results;
  - platform changes touching the data path.

**End of P1:**
- comparison against A1–A6;
- unresolved uncertainties;
- recommended models;
- calibration validity limits;
- a proposed inspection strategy;
- the evidence for and against operational deployment.

## 18. Retrospective reference (not a P1 result)

**v3 is the retrospective reference.** It is the frozen runner replayed hour by hour over 15 Oct – 30 Nov on snapshot `aq-snap-v3-airveda-restored-20261220` (Airveda restored), and scored on November. Report `gate6/v3-impact/replay_nov_v3_report.json` (sha256 `5a50f433…c503f6`). No parameter was changed.

| | M1 | M7 | M8 | M7−M1 (24 h CI) | M8−M7 (24 h CI) |
|---|---|---|---|---|---|
| v3 (reference) | 30.7 | 28.0 (bias −3.8) | 25.5 | −2.7 [−5.8, +0.7], not significant | −2.5 [−4.1, −1.1], inconclusive against 2 µg/m³ |
| v2 (superseded) | 30.7 | 26.9 | 25.3 | −3.8 [−7.0, −0.1] | −1.7 [−2.9, −0.6] |

- v3 passes A1–A6, with M7 better than M1 at 2 of 3 stations: FTI and NSI better, Nehru Nagar 36.4 against 36.3.
- The approximate 8-week minimum detectable differences are 3.5 µg/m³ (M7−M1) and 1.7 µg/m³ (M8−M7).
- P1 uses the live iDSS API values only. The API-versus-snapshot divergence for Airveda (r 0.978, 2.7% identical) is a known data property.

## 19. Known limitations at freeze

**Design limits:**
- Three city-centre reference stations only (§8.5).
- No interval for about the first 4 days of P1 (§5).
- Every spatial method under-predicts high-pollution peaks (replay: mean peak error about −118 µg/m³ for M8). This is the main weakness to watch in winter.
- The t↔t sensitivity and ERA5 are retrospective only.

**Data properties found in the dry run** (`dryrun-report.md` §8).

**Product testing runs concurrently but separately** (owner, 22 Dec): Air Explorer in airawatdeveloper and a restricted KMC preview. They must not alter P1 inputs, the runner or its schedule (`dryrun-report.md` §9.1).
 They are recorded, not acted on:
- the CAMS city value is the mean of whatever sample cells are stored, and it mixes superseded versions unless the extract fix (dry-run condition C3) is applied;
- FIRMS stored no detection after 30 Nov;
- ERA5 stored nothing after 30 Nov;
- CPCB values are often re-stored about 1 h later;
- the set of reporting Airveda sensors changed during the dry run.
