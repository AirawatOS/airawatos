# P1 shadow-validation runner (Air Intelligence, Kanpur)

The runner records prospective PM2.5 predictions at the three CPCB stations **before** their reference values exist.
- **Protocol:** `gate5/p1-protocol.md`, plus amendments AM-1 to AM-3 in `p1runner/config/p1_runner_config.json`.
- **Isolation:** it reads one input folder (read-only), writes one output folder (append-only), and has no network, no credentials and no registry writes.

| Document | Content |
|---|---|
| `timestamp_policy.md` | observation time, aggregation window, label, availability (`stored_at`) and issuance; the leakage guard; the atmos exclusion |
| `stats_methodology.md` | paired comparisons, 24 h / 168 h block bootstrap, strata, episodes, M8-vs-M7 threshold, power, availability |
| `interpretations_for_approval.md` | the five open choices, with alternatives, consequences and recommendations, **for approval before the freeze** |

## Staging operation (hourly, at :50 UTC)

```
systemd timer (:50) -> tools/p1-hourly.sh -> tools/extract.sh   (read-only SQL via docker exec psql)
                                          -> docker run --network none --read-only --memory 2g --cpus 1 --user 10001
                                               -v IN:/in:ro -v /data/p1:/out p1-runner:<tag>
               OnFailure -> p1-alert@.service -> tools/p1-alert.sh (journal + optional host alert command)
weekly + before start: tools/isolation_check.sh
```

### Install

1. Build the image: `docker build -t p1-runner:<frozen-commit-short> .`
   - Dependencies are pinned in `requirements.txt`: numpy 2.3.5 and pandas 2.2.3, cp312 wheels only.
2. Copy the tools to the host:
   - `tools/` to `/opt/p1/tools/`;
   - `tools/systemd/*` to `/etc/systemd/system/`;
   - `tools/systemd/p1.env.example` to `/etc/p1/p1.env`, then fill it in.
3. Create the service user `p1ops` in the `docker` group.
4. Create the folders:
   - `/data/p1` owned by uid 10001;
   - `/data/p1-ops` owned by `p1ops`.
5. Record the isolation baseline: `sudo -u p1ops /opt/p1/tools/isolation_check.sh --init`.
6. Enable the timer: `systemctl enable --now p1-runner.timer`.

### `tools/extract.sh <IN_DIR>`: what each hour reads

The extraction is a read-only transaction with `statement_timeout = 60s`. It uses only index-friendly filters:

```sql
(object #>> '{schema}') = 'air.sensor_reading' | 'cell.cams'   -- rv_live_schema_id
AND id LIKE 'ds:kmc:...%'  AND tx_to IS NULL  AND NOT retracted
AND seq > <cursor - overlap>                                    -- primary key
```

- **Cursor:** stored in `extract/<stream>.cursor`. Each run pulls only new rows, re-reading a small seq overlap (deduplicated by seq) so a late-committing transaction isn't missed.
- **First run:** bounded by `observed_at` instead of the cursor, with one longer timeout (`BOOTSTRAP_TIMEOUT`).
- **`stored_at`** = `tx_from`. All times are normalised to UTC `Z`.
- **`now.txt`** is captured **before** the queries.
- **Rolling store:** 22 days are kept in `extract/`. `readings.csv` is the last 21 days.
- **`cams.csv`** is the mean over the CAMS sample cells per hour. Its `stored_at` is when the last cell was stored.

Origins are normalised by the runner, e.g. `idss-aurassure` becomes `aurassure` and `cpcb` becomes `caaqms`.

> **Check on the first staging run:** the field paths for origin and position are coalesced over the known shapes: `origin` / `source` / `prov.origin`, and `space.point.{lat,lon}` / `space.{lat,lon}` / `space.centroid`. Confirm that `readings.csv` has the expected origins and positions.

### `tools/p1-hourly.sh`

1. Takes a lock.
2. Extracts into `in/<timestamp>/`.
3. Runs the container with `--rm --network none --read-only --memory 2g --cpus 1 --user 10001 --cap-drop ALL`.
4. While the container runs, records `docker inspect` (to `ops/last_inspect.{json,txt}`) and samples memory once a second for the peak (to `ops/last_run.json` and `ops/runs.ndjson`).
5. Keeps the last 48 input folders as audit evidence.
6. Exits with the runner's exit code. A non-zero code triggers the `OnFailure` alert.

### `tools/isolation_check.sh`

It reports, and exits 1 on any violation:
- registry writes by any agent containing `p1` since the baseline (must be 0);
- kmc `platform.case`, `platform.task` and `platform.inbox_item` deltas, plus new ones mentioning P1 or air outputs (must be 0);
- the kmc `platform.subscription` count (must be unchanged);
- the last container's `NetworkMode=none`, `ReadonlyRootfs=true` and `User=10001`;
- peak memory.

### Manual run (any host)

```sh
docker run --rm --network none --read-only --tmpfs /tmp -e P1_PROTOCOL_COMMIT=<commit> -e P1_START_HOUR=2026-12-21T00:00Z \
  -v "$IN":/in:ro -v /data/p1:/out p1-runner:<tag>
```

`P1_START_HOUR` is read on the first run only. `run.sh` refuses to run without `P1_PROTOCOL_COMMIT`.

## What the runner does each hour

Inputs (in `IN`):
- `readings.csv`: `sensor_id, origin, lat, lon, observed_at, pm25, stored_at`;
- `cams.csv`: `hour, pm25, stored_at`;
- `now.txt`.

Rows stored after `now` are dropped and counted.

**Targets** are CPCB label hours H, using low-cost hour H−1 (AM-3).
- Every H up to `now` (within 48 h) gets the baselines M0, M1, M2 and M2c at its first run.
- M3–M8 are issued once low-cost hour H−1 is stored. If it is still missing 2 h after H, they are issued as null lines that give the reason.
- Re-running an hour writes nothing.

**Fallback estimate E.** A separate output gives one line per (station, hour), issued with that hour's baselines.
- It uses the first available level of M8 → M7 → M1 → M2c → M0 (M0 only if ≤ 3 h old).
- Each line records the method, why each higher level was unavailable, input freshness, validity limits and any interval.
- It never replaces a model line and is never scored as if it were M8.

### Outputs (`/out`)

| Path | Content |
|---|---|
| `predictions/YYYY-MM-DD.ndjson` | one line per (target hour, station, model, instance): M0 `at_station`, M1–M8 `lso:<station>` |
| `estimates/YYYY-MM-DD.ndjson` | the fallback estimate E (`model: "E"`, `instance: "operational_fallback"`) |
| `eligibility/YYYY-MM-DD.ndjson` | daily v1.1 assessments at the first run at or after 00:30 UTC: network level and per leave-station-out instance |
| `faults/YYYY-Www.ndjson`, `faults/schedule.json` | the §7 shadow copies `M6_fault` and `M7_fault`, plus the pre-generated schedule; never mixed into `predictions/` |
| `state/` | the 56-day as-stored archive, daily gains, conformal quantiles, fault-anchor draws and first target hour; atomic writes |
| `runs/YYYY-MM.log` | one JSON line per run |

Each prediction line carries:
- `y_pred`, `pred_lo` and `pred_hi` (M6–M8, 80%) and `null_reason`;
- `inputs_present`;
- `inputs`: sensors, low-cost hour, CPCB labels and ages, CAMS hour, gains with anchors and weights, anchors in use, hours since the last anchor pair, references offline, and `excluded_origins: {"atmos": "atmos_timestamp_offset_unresolved"}`;
- `inputs_max_stored_at`, `predicted_at`, `written_at` and `truth_known_at_prediction`;
- `target_definition`, `protocol_commit`, `config_sha256`, `code_sha256` and `eligibility_version`;
- the sha256 chain fields `prev` and `chain`.

Verify a log with `python -c "from p1runner import ledger; print(ledger.verify('/data/p1/predictions'))"`. The runner verifies every log on start and refuses to append to a broken one. Every line passes the leakage guard (`timestamp_policy.md`).

## Scoring

```sh
python score.py --out /data/p1 --truth later_extract/readings.csv --from 2026-12-21T00:00Z --to 2027-02-15T00:00Z \
  --emit reports/week08 [--fire fire.csv]
```

The scoring rules are in `stats_methodology.md`. score.py emits:
- Model Lab bundles `<name>_{config,truth,predictions}` for the models and `<name>_E_*` for E (by method);
- `<name>_report.json`, containing:
  - metrics and strata;
  - paired comparisons with 24 h and 168 h block CIs;
  - the M8-vs-M7 conclusion and a power note;
  - episodes and intervals;
  - availability (a) source, (b) conditional model, (c) end-to-end E, plus latency and staleness;
  - A1–A6 and the fault shadow.

## Tests and checks

```sh
python tools/replay.py --snap <snapshot> --work tests/_work/replay --out tests/_work/replay/out \
  --runs-from 2026-10-15T00:30Z --runs-to 2026-11-30T23:30Z --start-hour 2026-10-15T00:00Z      # ~30 min
python -m pytest -q -W ignore tests/                                                             # 27 tests
# cross-version: same inputs through python 3.12 + pandas 2.2.3 + numpy 2.3.5 must give identical outputs
python tools/compat_check.py run <inputs_root> <out_a>; python3.12 tools/compat_check.py run <inputs_root> <out_b>
python tools/compat_check.py diff <out_a> <out_b>
```

| Test file | Checks |
|---|---|
| `test_replay.py` | intact chains; 30 lines for each of the 720 November hours; null low-cost lines in ingestion gaps while CPCB baselines continue; E consistent with its source lines and the hierarchy; no input stored after `predicted_at` (checked independently); truth-known flags; leave-station-out; the leakage guard raises; atmos excluded; score.py matches the upstream Model Lab scorer |
| `test_isolation.py` | no networking or process imports; only numpy and pandas; an audit-hooked run writes only under OUT and opens no socket; tamper detection |
| `test_idempotence.py` | re-runs, restart with lost state, catch-up, partial line |
| `test_ops_tools.py` | `extract.sh` against a fake `docker exec psql`: read-only, index-friendly SQL, cursor and overlap dedupe, the runner accepts the output; static checks of container flags, the timer and `OnFailure` |

`tools/compat_check.py` gave a maximum relative difference of 0.0 over 1,089 values. That run covered 30 hourly runs, including two daily refits and the fault shadow. score.py reports were also identical across both stacks.

## Replay validation (1–30 Nov 2026; not a P1 result)

**How the replay was run**
- Source: the snapshot `aq-snap-v2-post-recovery-20261220`.
- Stored-at delays: sensors +1:25, CPCB +1:20, CAMS +0:10.
- The stream starts 7 Oct; runs go from 15 Oct.
- No parameter was changed after seeing these numbers.

**Population:** 2,014 QA-ok station-hours, 0 excluded, 1,906 common to all models.

**Common-population MAE (µg/m³)**

| Model | MAE | Bias | 80% coverage / width | By station (FTI / Nehru / NSI) | Offline reference |
|---|---|---|---|---|---|
| M0 | 12.0 | −0.1 | | 11.4 / 17.1 / 7.5 | |
| M1 | 30.7 | +5.1 | | 29.7 / 36.3 / 25.9 | 28.9 (same-hour CPCB; replay same-hour diagnostic 30.1) |
| M2 / M2c | 47.0 / 30.7 | +28.0 / −8.7 | | | |
| M5 | 42.7 | +25.9 | | | |
| M6 | 43.6 | +18.4 | 0.835 / 93 | 35.7 / 34.7 / 60.2 | 37.1 regional; **37.0 on the offline rows** |
| M7 | **26.9** | −4.7 | 0.836 / 86 | 24.9 / 35.9 / 19.7 | 28.8 (v1.0 gate); 27.4 on the offline rows |
| M8 | **25.3** | −7.9 | 0.843 / 79 | 21.2 / 37.1 / 17.1 | 26.7 (v1.0 gate), 25.6 (weighted mean); 26.2 on the offline rows |

Why the replay differs from offline:
- the population is larger;
- M1 uses previous-hour values (operational latency);
- QA is recomputed from the as-stored readings, and AM-1 adds clip flags (583 hours);
- detector history starts 7 Oct;
- M5 and M2c are in-sample (their fit period includes November).

**Paired differences, 24 h-block 95% CIs** (168 h-block CIs are in the report)

| Comparison | Difference [95% CI] |
|---|---|
| H1 M7 − M1 | −3.8 [−7.0, −0.1] |
| H2 M6 − M5 | +0.9 [−10.4, +13.2] |
| H3 M7 − M6 | −16.7 [−27.2, −7.8] |
| H4 M8 − M7 | −1.7 [−2.9, −0.6] |
| H6 M2 − M7 | +20.1 [+11.8, +29.7] |
| M2c − M7 | +3.8 [+0.9, +6.7] |

**M8 against M7 is inconclusive.** M8 is significantly better than M7, but the CI spans the 2 µg/m³ practical threshold.

**Power at 8 weeks** (approximate minimum detectable difference): about 3.8 µg/m³ for M7 − M1 and about 1.2 µg/m³ for M8 − M7.

**Episodes.** 35 episodes (CPCB ≥ 120 for ≥ 3 h). Every spatial method under-predicts the peaks:

| Model | Episode MAE | Mean peak error |
|---|---|---|
| M8 | 74 | −118 |
| M7 | 76 | −117 |
| M1 | 64 | −79 |
| M0 (ceiling) | 33 | −42 |

This is the main weakness to watch in winter.

**Availability**

| Kind | Result |
|---|---|
| (a) Source, present and fresh at issuance | low-cost 0.921; CAMS 0.971; CPCB 0.90 / 0.95 / 0.94 |
| (b) Conditional model | M3–M8 0.9985 given low-cost present; baselines 1.0 |
| (c) End-to-end E | 1.0 of station-hours, all issued before truth was stored. Methods: M8 1,986, M1 173, M2c 1. E MAE by method: M8 25.2, M1 30.2 |
| Latency | issued 30 min before the label hour ends (median); low-cost null lines up to 90 min after it |

**Acceptance (replay):** A1–A6 all pass.
- A1: M7 is better than M1 at 3 of 3 stations.
- A2: coverage M7 0.836, M8 0.843.
- A3: M7 MAE 26.9, bias −4.7.
- A4: worst week M7 45.0 against M6 97.0.
- A5: the worst M7/M1 week ratio is 1.11.
- A6: 720 of 720 hours.
