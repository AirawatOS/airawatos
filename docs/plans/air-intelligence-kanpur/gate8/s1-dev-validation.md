# Air Intelligence S1: validation in airawatdeveloper (staging)

**Date:** 2026-12-21, 05:16–05:31 UTC. **Organisation:** airawatdeveloper only.

**Result:** the three S1 components work in the development organisation. Two things need the owner:

1. **kmc's live iDSS ingestion stopped at 05:25 UTC.** The failure was caused by the publication of 0.2.5, not by these
   runs. See "Found during validation".
2. **The `airawat` installs are not gone.** Their install records and grants are still on the platform. The Marketplace
   uninstall fails because of a field-name mismatch.

An earlier attempt the same morning stopped at step 1: the components were then installed in `airawat`, not
airawatdeveloper. The owner then installed them in airawatdeveloper.

## How the runs were started

- Each run was one `POST http://scheduler:8103/run` from inside `airawat-app-host`, with `tenant` fixed to
  `airawatdeveloper` (the helper script asserted it).
- Log lines that mentioned a token, secret, password or authorization were redacted.
- No schedules were created. Nothing was deleted, retracted or restarted.
- Database reads all filtered on `object->>'schema'`, and on `id like 'ds:…'` where possible.
- Pacing: `IDSS_REQS_PER_MIN=8`, below the driver default of 15, to leave headroom for kmc's hourly run on the same
  host.

## Results

| # | Check | Found | Result |
|---|---|---|---|
| 1a | Installs in airawatdeveloper | kanpur-idss 0.2.5, sensor-registry 0.2.1 and aq-qa 0.2.0 `@airawatdeveloper`. Grants issued at 05:14:45–05:14:58. | PASS |
| 1b | `airawat` installs gone | **No.** The kernel `installed` records `…@airawat` (all three) and the grants `ds:airawat:grant/{kanpur-idss,sensor-registry,aq-qa}` are still present. Cause: see "Found during validation", item 2. No run used them, and no record was written in `airawat`. | **FAIL (owner)** |
| 1c | Record types approved | air.sensor 0.1.0, air.sensor_reading 0.4.0, air.observation_flags 0.1.0 and platform.ingestion_run / _gap / _attempt 0.1.0 are all `active` | PASS |
| 1d | iDSS login in the airawatdeveloper install | A probe (`IDSS_PROBE=1`, writes nothing) logged in and read `/sensors` plus 337 rows for 10 Nov 06:00Z. The airawatdeveloper install has its own working login. | PASS |
| 2a | sensor-registry: `air.sensor` records | **123 records**: 117 from the `/sensors` snapshot, plus 6 known unlisted sensors with an empty history ("no location known"). All ids are `ds:airawatdeveloper:air/sensor/…`. A dry run first gave the same counts. | PASS |
| 2b | Network basis | 122 are `inferred` with `network_rule` and `network_provenance`: 63 airveda, 55 aurassure, 4 caaqms. **1 is `unknown` with no basis**: the Atmos sensor `idss-ac0bfbe34cc7`. Its 12-hex id should match `kanpur-idss/atmos-12-hex` but does not. | PASS with 1 defect |
| 2c | validity_basis | All 117 entries: `verified: first documented in idss:/sensors@2026-12-21`, valid from 2026-12-21T05:18:24Z, not backdated. | PASS |
| 2d | Unplaced sensors | 6 sensors have no location: 1203260082, 1203260122, 1204260013, 5IBEQ5HV, ZNHFRNY3, QVIX68VS. No research sheet was uploaded to the airawatdeveloper filestore, so the 5 that the sheet places stay unplaced. None of the 6 reported on 10–11 Nov: `unplaced_rows` = 0. | PASS (sheet not loaded) |
| 3a | kanpur-idss 2-day backfill, 10–11 Nov (`INGESTION_RECORDS=1`, `PLACE_FROM_HISTORY=1`, `SENSOR_SNAPSHOT=1`, `RUN_KEY=s1-dev-validation-20261221-a`) | 7,177 raw rows → **3,948 hourly readings**, 0 errors, 0 gaps. 1 `platform.ingestion_run` (status ok), 0 gap records. Missing: 468 sensor-hours, all `sensor_silent` inferred (airveda 356, aurassure 112). Completeness per network: caaqms 1.0, atmos 1.0, aurassure 0.908, airveda 0.787 (new / expected). kscl had no rows. | PASS |
| 3b | Replay with the same env and `RUN_KEY` | Same run id. **0 new reading ids** (still 3,948). The run record got a new version, and `status_history` continues. | PASS |
| 3c | Versions only where expected | Replay 1 re-versioned all 3,948 readings. The only change is the new `prov.placement` note, added because `air.sensor` now existed; values, `space` and ids are identical. Replay 2, with the registry unchanged: **0 new reading versions**, 1 new run-record version. Both replays still report `written: 3948`; the RESULT counts writes the broker accepted, not new versions. | PASS |
| 3d | Completeness vs snapshot v3 (`G2_sensor_hour.parquet`, 10–11 Nov) | Same 3,948 sensor-hours. PM2.5 present in G2 for 3,918 (airveda 1,919, aurassure 1,808, caaqms 143, atmos 48); the dev run has the **same 3,918, all identical** (median abs. difference 0, r = 1.0). No G2 sensor is missing in dev. | PASS |
| 3e | Alignment and time | All `observed_at` are UTC clock hours (`…:00:00Z`), with `prov.window_start` = `observed_at` and `window_basis: utc_clock_hour`. No IST re-binning. Values carry the hour label the API gives. Against G2 shifted by ±1 h only 72/3,738 match, so the t↔t+1 lag is untouched, not corrected. | PASS |
| 4a | aq-qa, November (`QA_CONFIG=kanpur-idss`, `FLAG_RECORDS=1`) | 3,948 sensor-hours assessed (ok 3,871, suspect 31, reject 16, missing 30; 16 clipped). Flag file `sha2-256:abaf5bd4…` (csv.gz: the runtime has no pyarrow) and manifest `sha2-256:60aaa01c…` written to the filestore. | PASS |
| 4b | `air.observation_flags` | 6 records: 4 network-months and 2 sensor-months. The sensor-months are idss-beqbdbtz (1 exception) and idss-bpvcuq5w (3 exceptions). Every record has `observed_at` = 2026-12-01T00:00:00Z (the period end), `prov` and `flag_file`. Ids are `ds:airawatdeveloper:air/observation_flags/…`. | PASS |
| 4c | aq-qa re-run | The same file, manifest and sha. 0 written, 6 unchanged, still 6 versions in the registry. | PASS |
| 4d | QA vs G2 `qa_pm25` (10–11 Nov only) | G2: ok 3,857, suspect 52, reject 9, missing 30. Dev: ok 3,871, suspect 31, reject 16, missing 30. The +7 rejects are the clip-hours 1.1.0 change. The suspect difference is probably an edge effect: the dev input has no 9 Nov or 12 Nov context for repeat/after-gap/spike, while G2 had the full 4 months. This is not a like-for-like test; the full-month agreement is in the S1 plan (182,824/182,824). | informational |
| 5a | Writes outside airawatdeveloper | Since 05:16:58Z, 0 records of air.sensor_reading, air.sensor, air.observation_flags or platform.ingestion_run / _gap / _attempt carry an id outside `ds:airawatdeveloper:`. | PASS |
| 5b | kmc counts unchanged by these runs | 0 kmc writes since 05:16:58Z. kmc's last write (04:26, observed 03:00Z) was its own hourly run. | PASS (but see 7) |
| 5c | Each tenant uses its own install | The scheduler run history shows all 8 runs as `tenant: airawatdeveloper` with the certified versions 0.2.5 / 0.2.1 / 0.2.0. kmc's scheduled run at 05:25 used **kmc's own** install (0.2.4) and was refused. It did not fall back to the airawatdeveloper install. | PASS |
| 6 | Measurements | See the table below. | — |
| 7 | kmc live ingestion | **Broken since 05:25 UTC** | **FAIL (owner)** |

### Per run

| Run | Wall time | Records written | Tenant |
|---|---|---|---|
| kanpur-idss probe | 41.8 s | 0 | airawatdeveloper |
| kanpur-idss backfill, run 1 | 158.4 s | 3,948 readings + 1 run record (+ 1 snapshot file) | airawatdeveloper |
| sensor-registry dry run | 0.2 s | 0 | airawatdeveloper |
| sensor-registry | 0.2 s | 123 air.sensor | airawatdeveloper |
| kanpur-idss replay 1 | 158.4 s | 3,948 reading versions (placement note) + 1 run version | airawatdeveloper |
| kanpur-idss replay 2 | 158.2 s | 0 reading versions + 1 run version | airawatdeveloper |
| aq-qa run 1 | 0.7 s | 6 air.observation_flags + 2 files | airawatdeveloper |
| aq-qa run 2 | 0.7 s | 0 (6 unchanged) | airawatdeveloper |

Peak memory is not visible: `docker logs` of the scheduler and runtime manager fail with "invalid character '\x00'".

## Found during validation

1. **kmc's hourly kanpur-idss run fails since the publication of 0.2.5.**
   - At 05:25:02Z the scheduler refused it: "kmc has kanpur-idss 0.2.4 installed, but only 0.2.5 can be fetched —
     reinstall it". The previous run, at 04:25, wrote normally.
   - kmc has no reading after observed hour 03:00Z, and every hourly run fails until kanpur-admin acts. Next attempt:
     06:25Z.
   - Not touched here (kmc is out of bounds). The kanpur-admin can reinstall 0.2.5 in kmc: with every S1 flag off, its
     output is byte-identical to 0.2.4 (review L1).
2. **The Marketplace uninstall does not revoke.**
   - The deployed app-host (`routes/marketplace_routes.py`) posts `{"component": …, "tenant": …}` to the network's
     `/v1/grants/revoke-for`.
   - The network reads `body["component_id"]`, so the call fails and the grants stay. The kernel's install record is
     never removed by an uninstall in any case.
   - Result: the `@airawat` installs and grants of all three components remain. Other places that call this endpoint
     (`app_host.py`, `aos/solution.py`) send `component_id` and work.
3. **Atmos network rule.** sensor-registry left `idss-ac0bfbe34cc7` as network `unknown` with no `network_basis`. The
   S1 plan says every network states its basis. Check whether the rule matches against the original-case id.
4. **Readings stamp `prov.driver_version: "0.2.3"`** (run.py line 246) although 0.2.5 wrote them. This is kept for
   byte-compatibility with 0.2.4, but it is misleading provenance.
5. **The RESULT `assurance` block.** It reports completeness as received/expected (caaqms 1.035, atmos 1.042), and its
   `silent_inferred` (airveda 427, aurassure 186) exceeds `missing`. The stored `platform.ingestion_run` is consistent
   (new/expected, and the parts add up to missing = 468). Only the printed 0.2.4 block is off.
6. **`expected_basis` text on run 1** says "air.sensor not readable" when the registry was merely empty.

## What the owner must do

1. kmc: the kanpur-admin reinstalls kanpur-idss (0.2.5) in kmc, or otherwise restores the 0.2.4 fetch, so that hourly
   ingestion resumes. Then backfill from 04:00Z with ONLY_MISSING.
2. The `airawat` installs: fix the uninstall field name (`component` → `component_id`, a platform change), then
   uninstall again. Until then the `@airawat` installs and grants remain, though unused.
3. Optional, for full S1 coverage: upload the research sheet ("Sensor Metadata" CSV) to airawatdeveloper and re-run
   sensor-registry with `SHEET_FILE`. Then the 5 unlisted sensors get their assumed Aug–Nov locations, and
   `PLACE_FROM_HISTORY` can be shown placing them.
