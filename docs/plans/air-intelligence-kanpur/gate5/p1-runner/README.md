# P1 shadow-validation runner (Air Intelligence, Kanpur)

The runner records prospective PM2.5 predictions at the three CPCB stations **before** their reference values exist. It follows `gate5/p1-protocol.md` and amendments AM-1 and AM-2 (in `p1runner/config/p1_runner_config.json`).

What it does and does not do:
- reads one input folder, read-only;
- writes one output folder, append-only;
- has no network access, credentials or registry writes, and emits nothing actionable.

## Operator: one hourly run

Run this every hour at about HH:30 UTC. Low-cost hour *t* is stored by t+1:25 and CAMS by :10, so the run at HH:30 can predict the target hour HH:00.

1. **Extract**, read-only, from the registry into a fresh `IN` folder:

   | File | Columns | Content |
   |---|---|---|
   | `readings.csv` | `sensor_id, origin, lat, lon, observed_at, pm25, stored_at` | `air.sensor_reading`, last 21 days. Origins `airveda`, `aurassure`, `atmos`, `caaqms`. ISO UTC times. `pm25` is empty when missing. `stored_at` is the registry's `tx_from`. |
   | `cams.csv` | `hour, pm25, stored_at` | the CAMS city value per hour |
   | `now.txt` | one ISO UTC time | the extraction time. This is the data cut and `predicted_at`. |

   Keep every stored version of a value. The runner reads, for each value, the latest version stored at or before `now`. It drops anything stored after `now` and counts it in the run log.

2. **Run:**

   ```sh
   docker build -t p1-runner:<protocol-commit> .
   docker run --rm --network none --read-only --tmpfs /tmp \
     -e P1_PROTOCOL_COMMIT=<frozen protocol commit> \
     -e P1_START_HOUR=2026-12-21T00:00Z \
     -v "$IN":/in:ro -v /data/p1:/out \
     p1-runner:<protocol-commit>
   ```

   - The container runs as uid 10001, so `/data/p1` must be writable by that uid.
   - `P1_START_HOUR` is read on the **first** run only. It is then kept in `state/`.
   - `run.sh` refuses to run without `P1_PROTOCOL_COMMIT`.

3. **If a run was missed:** the next run catches up every hour of the last 48 h that has no prediction yet. If a target's reference was already stored when it was predicted, the line carries `truth_known_at_prediction: true` and is excluded from primary scoring. Hours older than 48 h stay unavailable and count against A6. Re-running the same hour writes nothing.

## Outputs (`/out`)

| Path | Content |
|---|---|
| `predictions/YYYY-MM-DD.ndjson` | One line per (target hour, station, model, instance), filed by write date. Models: M0 (`at_station`), M1–M8 (`lso:<station>`). |
| `eligibility/YYYY-MM-DD.ndjson` | The daily v1.1 assessments, written at the first run at or after 00:30 UTC. One set at network level (`network`) and one per leave-station-out instance (`lso:<station>`). |
| `faults/YYYY-Www.ndjson`, `faults/schedule.json` | The §7 shadow copies (`M6_fault`, `M7_fault`) and the pre-generated schedule. **Never mixed into `predictions/`.** |
| `state/` | The archive of as-stored readings (56 days; detector baselines need more than the 21-day input), daily gains, conformal quantiles, fault-anchor draws and first target hour. Writes are atomic. |
| `runs/YYYY-MM.log` | One JSON line per run: targets, lines written, rows dropped for being stored after the cut, chain head. |

Each prediction line carries:
- `y_pred`;
- `pred_lo` and `pred_hi` (M6–M8, 80%);
- `null_reason`;
- `inputs`: number of sensors, low-cost hour, CPCB labels or CAMS hour used, and per-network gains with their anchors and weights (M6: pairs per anchor; M7: reliability weights and gated-out anchors). Every line also records `excluded_origins: {"atmos": "atmos_timestamp_offset_unresolved"}`;
- `inputs_max_stored_at`, `predicted_at`, `written_at` and `truth_known_at_prediction`;
- `protocol_commit`, `config_sha256` (over `p1_models.json`, `p1_runner_config.json` and `fault_schedule.json`), `code_sha256` and `eligibility_version` (`eligibility-rules-1.1.0`);
- `prev` and `chain`: `chain = sha256(prev + "\n" + canonical JSON of the line without chain)`.

The chain runs across files in name order, so an edited, deleted, inserted or reordered line breaks it. The runner verifies the whole chain on every start and refuses to append to a broken log. To verify it yourself:

```sh
python -c "from p1runner import ledger; print(ledger.verify('/data/p1/predictions'))"
```

**Leakage guard.** Each line is checked before it is committed. The runner raises `LeakageError` if:
- any input was stored after `predicted_at`;
- a CPCB label at or after the target was used;
- a gain was fitted after `predicted_at`;
- a leave-station-out instance used its held-out station's CPCB or a calibration pair whose nearest reference is that station.

The held-out station's CPCB column is removed before the instance's eligibility rules and gains run.

## Scoring (weekly and at the end of P1)

```sh
python score.py --out /data/p1 --truth later_extract/readings.csv \
  --from 2026-12-21T00:00Z --to 2027-02-15T00:00Z --emit reports/week08 [--fire fire.csv]
```

- `--truth` is a **later** extract in the `readings.csv` format.
- A reference's availability is the earliest `stored_at` of its (station, hour).
- A row is scored only if the prediction was committed before that time. `committed_at = max(predicted_at, written_at)`; `--replay` uses `predicted_at`.

score.py emits:
- `<name>_config.json`, `<name>_truth.ndjson` and `<name>_predictions.ndjson` for the Model Lab experiment scorer (vendored unchanged);
- `<name>_report.json`, containing:
  - metrics on the common and own populations;
  - strata: station, ISO week, regime, reference availability (gain age), network, and fire tertile (needs a `fire.csv` with `hour, upwind_index`);
  - SD of daily bias and worst week;
  - weekly block-bootstrap CIs for H1–H4 and H6;
  - A1–A6;
  - the fault-injection contamination results;
  - a retrospective-only same-hour M1 diagnostic, which is never used in a criterion.

## Frozen choices (documented, not tuned)

The configs are frozen: `p1_models.json` (vendored unchanged) and `p1_runner_config.json` (amendments AM-1 and AM-2, and the interpretations below).

**Inputs and QA**
- **Low-cost inputs:** `airveda` and `aurassure` only (AM-2: `atmos` excluded, reason `atmos_timestamp_offset_unresolved`).
- **QA:** qa-basic 0.1.0 as frozen (PM2.5 in [0.5, 999]; ≥ 6 identical consecutive hours are frozen), plus the AM-1 hour-level clip flag. For Aurassure, an hour is flagged if it is exactly 700.0, or part of ≥ 3 consecutive hours all ≥ 650 with max/min ≤ 1.02.

**Eligibility v1.1 (AM-1)**
- It is `eligibility_v11.py` on top of the unchanged vendored v1.0 rules.
- The clipping restriction rule is off, because clipped hours are now QA-flagged.
- M7 gain: the reliability-weighted median of the pooled pairs of anchors not classed `suspected_faulty` or `restricted`.
- M8 spatial inputs are all QA-ok sensors.

**Models**
- **M0 and M1:** the last QA-ok CPCB value with label ≤ H−1, at most 24 h old. M1 is inverse-distance-squared weighting of the other two stations.
- **M2:** the CAMS value for hour H, otherwise the latest stored value within 6 h. M2c = exp(a + b·log CAMS).
- **Intervals:** split-conformal on the instance's own out-of-sample log residuals over the previous 14 days, with at least 3 days needed. Truth must be stored after the prediction and before the refit.

  An instance's residuals are measured at its held-out station. So interval *widths* use that station's past truth, as protocol §3 specifies. Point predictions, gains and eligibility never do.
- **Fault shadow:** one fault per ISO week, as scheduled in `config/fault_schedule.json` (seeds pre-generated). The anchor is drawn with the week's seed from the anchors that are `anchor_eligible` at network level at the week's first refit. Injected values keep their original QA mask.

## Tests

The tests need the local venv and the snapshot; the container does not need pytest.

```sh
python tools/replay.py --snap <snapshot> --work tests/_work/replay --out tests/_work/replay/out \
  --runs-from 2026-10-15T00:30Z --runs-to 2026-11-30T23:30Z --start-hour 2026-10-15T00:00Z   # ~25 min
python -m pytest -q -W ignore tests/
```

| Test file | What it checks |
|---|---|
| `test_replay.py` | Chain intact; one line per key; no input stored after `predicted_at` (checked independently from the simulated stream); truth-known flags match the stream; every primary row's truth is stored after `predicted_at`; leave-station-out holds in predictions, eligibility files and gains; the leakage guard raises on a future input and on a held-out calibration pair; score.py metrics equal the upstream Model Lab scorer's. |
| `test_isolation.py` | Static scan for networking and process imports; only numpy and pandas are third-party; an audit-hooked run writes only under OUT and opens no socket; the hash chain detects an edited line, a deleted line, and an edited line whose own hash was recomputed. |
| `test_idempotence.py` | A same-hour re-run writes nothing; a restart, even with `state/` wiped, matches a continuous run exactly; missed runs are caught up; a partial line from a crash is quarantined. |

## Replay validation (1–30 Nov 2026; not a P1 result)

**How the replay was run**
- Source: the snapshot `aq-snap-v2-post-recovery-20261220`.
- Stored-at delays: sensors +1:25, CPCB +1:20, CAMS +0:10.
- The stream starts 7 Oct. Hourly runs go from 15 Oct 00:30 to 30 Nov 23:30.
- Outputs: `tests/_work/replay/out`. Scoring: `tests/_work/replay/score/replay_nov_*` (`score.py --replay`).
- No parameter was changed after seeing these numbers.

**Population**
- 2,014 QA-ok CPCB station-hours.
- 0 were excluded because truth was already known when they were predicted.
- 1,906 rows are common to all models.

**Common-population MAE (µg/m³) and offline references**

| Model | Replay MAE | Bias | 80% coverage | Offline reference (Gate 5 elig., Nov) | Replay on the offline 1,434 rows |
|---|---|---|---|---|---|
| M0 at-station persistence | 12.0 | −0.1 | | — | |
| M1 reference IDW | 30.7 | +5.1 | | 28.9 (same-hour CPCB) | 29.9 |
| M2 / M2c CAMS | 47.0 / 30.7 | +28.0 / −8.7 | | — | — / 29.0 |
| M3 / M4 raw low-cost median | 212 / 209 | ≈ +208 | | — (uncalibrated, ×≈2.7) | |
| M5 static gain | 42.7 | +25.9 | | — | 40.7 |
| M6 adaptive, all anchors | 43.6 | +18.4 | 0.835 | 37.1 regional (34.9 with residual) | **37.0** |
| M7 eligibility v1.1 | **26.9** | −4.7 | 0.836 | 28.8 (v1.0 gate), 27.4 (hand exclusion) | **27.4** |
| M8 = M7 + residual | **25.3** | −7.9 | 0.843 | 26.7 (v1.0 gate), 25.6 (reliability-weighted mean, 1,602 rows) | **26.2** (26.0 on the 1,602 rows) |

**Why the replay differs from the offline numbers.** Nothing was tuned; each difference has a cause:
1. **Population.** The offline common populations (1,434 and 1,602 rows) were cut down by the hard-gated arms' missing gains. The replay keeps every QA-ok hour (1,906 common rows), including hours where NSI's all-anchor M6 gain is dominated by `ehaej1m3`. On exactly the offline rows, M6 matches offline (37.0 against 37.1), and M7 and M8 improve slightly on the v1.0-gated offline arms.
2. **M1 uses operational latency.** The other stations' same-hour values are not stored at prediction time, so M1 uses their H−1 values. On the same rows, the retrospective same-hour M1 is 30.1 against 30.7 operational.
3. **QA is recomputed from the as-stored readings**, following the frozen string: range plus ≥ 6 h frozen. The registry also flags 3–5 h repeats, after-gap hours and PM2.5 > PM10, and readings.csv carries no PM10. In November this changes 574 low-cost hours and adds 18 CPCB hours as ok. The AM-1 clip flag removes 583 Aurassure hours.
4. **Detector history starts 7 Oct**, not 1 Aug. Eligibility classes match the offline assessments, apart from occasional one-day shifts.
5. **M5 and M2c are in-sample here.** Their frozen fit period (7 Oct – 30 Nov) includes November.

**Acceptance criteria (replay only):**

| Criterion | Result | Values |
|---|---|---|
| A1 | pass | M7 26.9 against M1 30.7; M7 better at 3 of 3 stations |
| A2 | pass | coverage M7 0.836, M8 0.843 |
| A3 | pass | M7 MAE 26.9, bias −4.7 |
| A4 | pass | worst week M7 45.0 against M6 97.0, both in W45 (the 3 Nov step) |
| A5 | pass | worst ratio M7/M1 = 1.11, in W45 |
| A6 | pass, but read the note | 663 of 720 hours |

The 57 missing hours in A6 are exactly the snapshot's low-cost ingestion gaps. Targets need low-cost hour H−1, so those hours have no prediction from any model.

**Weekly block bootstrap 95% CI** (only about 5 weeks, so these are wide):

| Difference | 95% CI |
|---|---|
| M7 − M1 | [−7.8, +1.7] |
| M7 − M6 | [−37.3, −2.8] |
| M8 − M7 | [−3.4, −0.25] |
| M2 − M7 | [+6.5, +39.0] |

**Fault shadow.** Each week a single anchor received a gain ×0.4 or ×2, frozen, timing +1 h or drift fault. The weekly MAE moved by ≤ 1 µg/m³ for M6 and M7, consistent with the offline single-anchor result. In W44 the drawn anchor was an Airveda sensor with no November data, so the fault had no effect.
