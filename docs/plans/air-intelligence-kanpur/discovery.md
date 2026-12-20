# Air Intelligence for Kanpur: discovery, data audit and proposed architecture

Status: **discovery only**. Nothing has been built, approved or deployed.
Date: 2026-12-20. Organisation: Kanpur (`kmc`).
Sources: the monorepo (`airawat-stack/airawat` at main 3a33a69c) for code; staging (`airos`) for installs, schedules and registry contents.
The audit scripts are in `audit-scripts/` beside this file, and the figures below are reproducible with them.

This document covers the ten initial deliverables:
1. the inventory;
2. the Kanpur data audit;
3. the current architecture;
4. the target architecture;
5. the common data model;
6. the reuse and enhancement matrix;
7. the record-type changes;
8. the research plan;
9. the data backlog;
10. the phased plan.

Every claim about a component was checked against its code. File and line references are to the monorepo.

---

## Summary

- **The declared solution has never run as a whole.** `components/solutions/air-intelligence` has two manifests that disagree. Its pinned members include two that don't exist (`ds:airawatdeveloper:engine/decision-router@0.1.0` and `ds:airawat:app/inbox@0.1.0`). One of its two automations, `air.hotspot → air.recommend`, has no contribution record. Its decider role is never passed to the router, and `air.field_report` was never governed. `PROMOTE.md` targets New Delhi and was never carried out.
- **Kanpur has good raw material.** It holds 154,236 hourly sensor readings from 115 sensors on 4 networks; ERA5 and CAMS hourly at 9 points; 24,615 fire detections; and 115 ward polygons. All of it covers 1 August – 30 November 2026. It also has **one co-location site** with 3 Airveda and 3 Aurassure sensors at the same point, which is rare and valuable.
- **The data has material quality problems, which this audit quantifies:**
  - Low-cost PM2.5 reads **0.4–3.3×** the nearby CPCB stations (r 0.39–0.80).
  - 20 sensors have PM2.5 frozen for ≥24 h.
  - Wind is **shared across sensors, not measured by each sensor**.
  - Atmos gas, temperature and pressure values are implausible.
  - Aurassure PM10 is clipped at 1000.
  - CPCB covers only 7 October – 30 November.
  - Airveda stops on 26 October.
  - The ward text disagrees with the ward polygons.
  - CAMS gives **one** value per hour for the whole city.
- **What exists is mostly scaffolding:**
  - **Recommendation to Inbox works** in Janaagraha.
  - **Modelling (pm25-features → pm25-model) is Delhi-specific**, has two silent bugs, and is currently failing on staging.
  - **Diagnosis** is a stub (`air-diagnosis`) plus two unvalidated apportionment engines that overwrite each other's output.
  - **Effectiveness assessment can't read air data.**
  - **Model Lab evaluates language and vision models, not regression.** The `model-eval` engine it calls is not in the repo.
- **The platform constrains the design:**
  - Staging's disk is **94% full** (8.2 GB free; the registry table is 69 GB, and per-cell drivers filled it in November, PQ-084).
  - The query API's time-range filter loads a whole record type into Python.
  - There are no spatial filters or joins.

  So the integration layer must write **compact, content-addressed feature files referenced by governed records** (the existing `air.feature_matrix` pattern), not millions of registry rows. It must also read source data by **id range**, which is fast because sensor ids end in the hour.
- **Proposal:** six enhanced components, three new engines and five record-type changes, delivered in eight approval-gated stages. Stage 0 (fix what's broken and remove test data) and Stage 1 (integration layer plus baselines, run offline on the August–November data) come first. Nothing officer-facing switches on until Stage 6.

---

## 1. Inventory of the existing solution and its components

### 1.1 The solution definition

| File | What it says | What's true |
|---|---|---|
| `solutions/air-intelligence/meta.yaml` (0.1.0) | 8 members, all `ds:airawat:*` | Old ids. `run.py` only prints the list. |
| `solution.yaml` (0.2.0) | Members pinned at exact versions, plus 2 built inside the solution (`air-recommendation-expert`, `air-field-report`), record type `air.field_report`, role `air.enforcement-officer`, 2 subscriptions, 3 map layers, a decider | `decision-router@0.1.0` and `inbox@0.1.0` don't exist. `air-sensors` is pinned at 0.2.0 (the repo has 0.2.1) and `air-lowcost-sensors` at 0.2.0 (the repo has 0.3.0). The `air.hotspot → air.recommend` subscription has no contribution record (`contributions/subscriptions.json` has only the router one). The decider isn't wired. `effectiveness-engine-aos` has no trigger. |
| `PROMOTE.md` | Runbook to promote to production in New Delhi | Never run. Says `air.field_report` still has to be governed. |
| `solutions/ward-air-quality-alert` | `air-sensors` plus `ward-air-board` | Installed in BMC. `ward-air-board` is a 13-line stub. |

### 1.2 Components: verified behaviour, Kanpur install, reuse verdict

"Kanpur" shows the version installed in `kmc` on staging; "—" means not installed. Duplicate ids under the platform's own name, `ds:airawat:*` 0.1.0, are also installed in Kanpur for air-sensors, kanpur-idss, station-interpolation, governance-rules, decision-router and the advisory skill. They should be removed.

| Stage | Component (repo version) | Kanpur | What the code actually does | Verdict |
|---|---|---|---|---|
| Sense | `driver/kanpur-idss` 0.2.2 | 0.2.2 | iDSS measured sources → hourly `air.sensor_reading` with origin, ward and zone. Backfill and live modes; plausibility screen; 13 tests. | **Keep.** Live schedule is off. |
| Sense | `driver/air-lowcost-sensors` 0.3.0 | — | iDSS, but live mode keeps only the latest reading per sensor, and the date mode writes daily means at 12:00 UTC. The iDSS host IP is hard-coded in its manifest. | Superseded by kanpur-idss for Kanpur. |
| Sense | `driver/air-sensors` 0.2.1 | 0.3.0 (installed version newer than repo) | CPCB via data.gov.in (rolling averages, not hourly values), plus OpenAQ latest. **Bug: `h3` is used before it is imported (`run.py:112` vs `:238`), so no reading can be written.** The same station gets `cpcb-…` and `openaq-…` ids. | Fix before use. Kanpur's CPCB stations already arrive through iDSS. |
| Sense | `driver/openaq-archive` 0.1.1 | — | OpenAQ S3 daily files → hourly rows; one write per row. | Use for long CPCB history (needs an OpenAQ key). Batch the writes. |
| Context | `driver/era5-pblh` 0.3.0 | 0.3.0 | ERA5 BLH, 2 m T and RH series at 9 sample points (backfill). | **Keep.** The live per-cell mode must stay off (PQ-084). |
| Context | `driver/cams-regional` 0.3.0 | 0.3.0 | CAMS series at 9 points. | **Keep** (one CAMS cell covers Kanpur, §2.3). |
| Context | `driver/firms-fire` 0.3.1 | 0.3.1 | FIRMS area CSV in 5-day windows; one record per detection. | **Keep.** Respect the 20 calls/min broker limit. |
| Context | `driver/maiac-aod`, `weather-forecast` | — / old | Satellite AOD; Open-Meteo forecast. | Candidates (§9). |
| Map | `engine/station-interpolation` 0.2.0 | 0.1.0 | IDW over **all** stations, latest reading **with no staleness limit**, power 2, no radius; confidence `1/(1+d/5)`; no validation. Stamps every cell with the newest station time. | Reuse the shell. Replace the method with the estimators in §5. |
| Detect | `engine/hotspot-detection` 0.2.0 | 0.1.1 | Latest `air.quality` per cell, CPCB **24-hour** breakpoints (60/90/120) applied to **hourly** values; union-find clusters → `air.hotspot`. Mixes IDW and model cells. | Reuse. Add an averaging window, an estimate filter and uncertainty. |
| Model | `engine/pm25-features` 0.8.0 | — | 23 features joined on h3 from per-cell facts; lags from the nearest series point. **Bug: the snapshot neighbour features silently equal the cell's own value (`h3` never imported, `:331`).** The label is taken from any hour (`:315-323`). Train mode needs series at the label's own cell, which Kanpur doesn't have. No time, wind, temperature, humidity or fire features. | Enhance into the integration layer (§5). |
| Model | `driver/feature-backfill` 0.2.1 | — | Open-Meteo CAMS and ERA5 per label cell. **Silently stops after about 30.5k readings (`:127`).** One write per row. | Not needed: the 9-point series exist. Retire for Kanpur. |
| Model | `driver/corpus-builder` 0.1.3 | — | Builds a training corpus from the all-India Vonter CPCB parquet (0.5–0.7 GB a year in memory); `TENANT` defaults to `new-delhi`. Two stations in one cell collide; stops after 60.5k rows. Ignores iDSS. | Not reusable for Kanpur as is. Its station-weather idea is reusable. |
| Model | `engine/pm25-model` 0.6.1 | — | Evaluate mode: baselines, Ridge, RF and XGB with leave-station-out GroupKFold; **metrics only printed, never stored**; holdout year fixed at 2025. Persist mode: champion gate on r² (compares values from different corpora). Infer mode: writes `air.quality/{h3}` with no hour (overwrites). Failing on staging in New Delhi ("No module named numpy": the installed copy runs in-process, not in the modelling runtime). | Reuse the XGB path and the `air.model` shape. Add stored evaluation, chronological splits and the modelling runtime. |
| Diagnose | `engine/air-diagnosis` 0.1.0 | — | **A demo stub.** Bands one reading (≤30/60/90; not CPCB's bands). It crashes on its own demo data. Ids are hard-coded to `ds:kmc:` and dates to 2025-05-12. | Rewrite (§6). |
| Diagnose | `engine/pm25-apportion` 0.1.1 | — | TreeSHAP of the XGB model grouped into "sources" by a hard-coded feature map. The base value and unmapped features go to "regional"; negative contributions are clipped. Fire is always 0. Confidence = the model's r². | **Do not use for source shares.** The method is association, not mass. |
| Diagnose | `engine/pm25-emission-apportion` 0.1.2 | — | Activity × "Delhi prior" emission factors; regional = 10th percentile of modelled PM2.5; confidence fixed at 0.5. Declares `cell.cams` but never reads it. | **Do not use for numbers.** Its activity proxies are reusable as evidence. |
| Diagnose | both apportion engines | — | Write the **same ids** (`air/source_apportionment/{h3}`, `air/source_mix/latest`), so each overwrites the other. | Retire in favour of `air.diagnosis` (§7). |
| Decide | `skill/air-quality-advisory` 0.2.0 | 0.2.1 | Deterministic rule cascade on the mean PM2.5 against **approved** `governance.rule` records; the LLM writes 2–3 sentences of text only. Cites the rule, authority and chunk hash. **Bug: averages all history, not the latest hour (`:109-113`).** Kanpur has no approved air rules. | **Keep and fix.** It's the best citation path. |
| Decide | `agent/air-quality-expert` 0.1.0 | 0.1.0 | A bundle marker around the skill. | Keep as the agent's identity. |
| Decide | `engine/governance-rules` 0.1.0 | old + 0.1.1 | The same rule logic without the LLM. **Writes the same recommendation id as the skill, and its output breaks the `governance.recommendation` schema** (evidence, method and produced_by have the wrong types). | Retire in favour of the skill. |
| Decide | `engine/air-recommendation-expert` 0.1.0 (solution-local) | — | Fixed table from severity to action text, no LLM. Evidence is the hotspot id only; the title uses the H3 id; no `created_at`. Called without a body, it makes one recommendation per hotspot ever written. | Complete it as the single air recommender (§6, §9). |
| Route | `engine/decision-router` 0.4.0 (repo) / 0.5.1 (installed) | 0.5.1 | Up to 1,000 recommendations → case, task (approve/reject) and inbox item for the DECIDER. Defaults hard-coded to `kmc`. **Routes every recommendation in the organisation, not just air; leaves timestamps empty when `created_at` is missing.** | **Keep.** Fix the bugs, filter by `kind`, take the decider from configuration. |
| Act | `driver/air-field-report` 0.1.0 (solution-local) | — | Env-only input; writes `air.field_report` (ungoverned); no validation; overwrites same-hour reports; nothing reads its output. | Replace with the generic field-report app and a per-type form (§9). |
| Act | `app/field-report` 0.2.0 | — | Civic incidents to `signal.incident`; offline, signed; phone-ready; no photo, no reading, no hotspot link. | **Reuse** with an `air.field_report` form (configuration, not code). |
| Verify | `engine/effectiveness-engine-aos` 0.1.0 | — | Before vs after, but the target measure is **hard-wired to crowd and flood**; it can't read `air.quality`. The baseline is the all-time peak; no control area. | Generalise the target measure (configuration). Add before/after windows and a control area. |
| Learn | `app/model-lab` 0.1.0 + `engine/model-eval` | — | Evaluates language and vision models (`intelligence.eval_*`). **The `model-eval` source is not in the monorepo.** | Extend with regression scorers (§8), or build `air-experiments` on the same record types. |
| Apps | `app/air-explorer` 0.2.0 | — (New Delhi has 0.2.1) | Map, headline numbers, hotspots, stations, advisory. **No time filter**: it mixes hours and reads the first 5,000 readings in id order. Labels only "xgboost" output as modelled. Phone-ready. | Fix the time scoping; add evidence classes. |
| Apps | `app/air-admin` 0.1.0 | — (Lucknow) | Pipeline readiness, model history, "go live". **Treats asynchronous runs as synchronous**, so every run shows as failed. Not phone-ready. | Rework into the sensor-network admin view. |
| Apps | `app/ward-air-board` | — (BMC) | A stub. | Build the city-admin ward view. |
| Apps | `app/city-scan` (Visualize) 0.4.9 | installed | `viz.layer`-driven H3 map, latest-per-cell reduction, trust report, evidence panel. **Not phone-ready; Ask reads no air types.** | **Reuse** as the map for every group. |
| Apps | `app/inbox` (Tasks) 0.9.5 | installed | Role-scoped tasks; approve/reject; phone-ready. | **Reuse** unchanged. |

### 1.3 Reusable from other organisations (code and settings only, never their data)

- **Janaagraha:** the working loop (air-sensors → interpolation → hotspot → recommendation → Inbox) and its approved air rule (task #80). The rule's *text and authority* can be proposed for Kanpur, re-approved by Kanpur's own steward.
- **New Delhi:** the pm25-features → pm25-model → apportion pipeline structure and the `air.model` champion gate.
- **Janaagraha and Lucknow:** `maiac-aod` and `pm25-features` 0.8.1 installs, which show the AOD driver works in production.
- **Nashik:** `effectiveness-engine` and `decision-assurance`, a pattern for before/after with a decision link.

---

## 2. Kanpur data audit

Method: the five types were exported from staging (`tx_to is null`, id-range scans), then analysed offline with `audit-scripts/`. All times are UTC.

### 2.1 `air.sensor_reading` 0.3.0

| | |
|---|---|
| Records | **154,243**. Of these, 154,236 are iDSS. **7 are demo or test records to exclude:** `demo-openaq-1..3`, `demo-stn-1..3`, `test-openaq-1` (19 August). |
| Time | 2026-08-01 00:00 – 2026-11-30 23:00. All on the hour, all marked `Z`. No sensor has two readings in one hour, and no id repeats. |
| Timestamps really are UTC | The mean temperature peaks at **08 UTC (13:30 IST)** and bottoms out at 23 UTC (04:30 IST). PM2.5 peaks at 14 UTC (19:30 IST, evening build-up) and bottoms out at 07 UTC (12:30 IST, deepest mixing). This is consistent with correct UTC. |
| Coordinates | Latitude 26.12–26.84, longitude 79.97–80.49. `space.centroid` is [lon, lat] for 100% of rows, and `space.point` is {lat, lon}. One sensor's position differs only in the 4th decimal place. |
| Hours with no reading at all | **149**: 5–10 August (iDSS returns nothing), 1–2 October, 15 October, and parts of 16–17 November. |

**Sensors by network**

| Network (`origin`) | Sensors | Kind | Months | Hours covered per sensor (median of 2,928) |
|---|---|---|---|---|
| Airveda | 59 | Low-cost | Aug – 26 Oct (**none after**) | 48% |
| Aurassure | 52 | Low-cost | Aug–Nov (September at about 40%) | 57% |
| CAAQMS (CPCB/UPPCB) | 3: FTI Kidwai Nagar, Nehru Nagar, NSI Kalyanpur | **Reference** | **7 Oct 11:00 – 30 Nov only** | 41% (of the full period) |
| Atmos | 1 | Low-cost, multi-gas | Aug–Nov | 88% |

**Field availability (% of readings) and plausibility**

| Field | Airveda | Aurassure | CAAQMS | Atmos | Finding |
|---|---|---|---|---|---|
| PM2.5 | 96 | 98 | 98 | 100 | Median 42 / 57 / 57 / 35. Max 974 (Airveda) and 904 (Aurassure). |
| PM10 | 97 | 98 | 98 | 100 | **Aurassure is clipped at exactly 1000** (its p99 equals its max). The Airveda median of 187 vs CPCB's 110 suggests a PM10 overestimate. |
| NO₂, O₃, SO₂, CO, NH₃ | 0 | 0 | 98–100 (NH₃ 65) | 100 | **Atmos gases are implausible:** NO₂ 209–240, O₃ 229–269, SO₂ 335–536 and CO 382–3,740, in narrow bands. They look like raw sensor units. CPCB values are plausible (CO in mg/m³). |
| Temperature | 100 | 99 | **0** | 1 | Atmos is frozen at 22.8 °C. |
| Humidity | 96 | 99 | **0** | 100 | **Airveda is capped at 98.** |
| Pressure | 0 | 0 | 0 | 1 | Atmos reads about 898 hPa; Kanpur is near 1,000. **Implausible.** |
| Wind | 60 | 46 | 75 | 66 | **Not measured by each sensor.** About 7 distinct values per hour across about 34 sensors, and 82% of wind readings are identical to another sensor's in the same hour. It is area wind assigned by iDSS, probably from a few stations or its `aws_wind_interp` source. |
| `prov.samples` | 1 | 1 | 2 | 59 | Airveda and Aurassure give **one value per hour**, so an "hourly mean" is a single sample. Atmos averages about 60 a minute. |

**Integrity**
- **Frozen PM2.5:** 42 sensors have ≥6 identical consecutive hours and **20 sensors ≥24 h**; the longest run is **301 h**.
- **Duplicate feeds:** none. Identical readings across different sensors occur only in pairs, for at most 4 hours (coincidences). There is no CPCB double ingestion in this window: the `air-sensors` CPCB path isn't writing in Kanpur.
- **Co-location site:** 6 sensors share one point in Ward 27. Airveda `1204260036`, `1205260005` and `1205260017` overlap there 12–26 October; Aurassure `3c59flib`, `8udaxf4b` and `u0qnqbmy` run 12 October – 30 November. Their values differ (identical in ≤19% of hours), so they are genuine separate instruments. This site gives a direct measure of **precision within a network and bias between networks**.

**Agreement with CPCB (PM2.5, October–November, nearest low-cost sensors within 2.4 km)**

| CPCB station | Sensor (distance) | Hours | r | Median low-cost ÷ CPCB |
|---|---|---|---|---|
| FTI Kidwai Nagar | Airveda (0.0 km) | 262 | 0.75 | **2.43** |
| FTI Kidwai Nagar | Aurassure (1.2 km) | 915 | 0.70 | **3.27** |
| Nehru Nagar | Airveda (1.7 km) | 292 | 0.49 | 0.94 |
| Nehru Nagar | Aurassure (1.7 km) | 782 | 0.39 | **0.41** |
| NSI Kalyanpur | Airveda (1.7 km) | 189 | 0.80 | 1.53 |
| NSI Kalyanpur | Aurassure (1.4 km) | 497 | 0.44 | **2.49** |

Low-cost sensors are **not interchangeable with reference values**. Their bias differs by sensor (×0.4 to ×3.3) and correlation is moderate. Agreement between sensors must never be presented as accuracy.

**Ward fields**
- Ward text is present on 50.5% of readings, as "Ward N" (37 distinct values), with 7 zones.
- 56 of 115 sensors fall inside a ward polygon (the polygons cover 276 km² of core city).
- Of the 45 sensors that have both, the text number matches the polygon's `ward_no` for only **27**.
- So **ward text is unreliable**. Use point-in-polygon and keep the text only as a cross-check.

### 2.2 `cell.boundary_layer` 0.2.0 (ERA5)
- **26,352 records:** 9 points × 2,928 hours. No nulls and no duplicates. Native resolution 31 km.
- **Points** at [80.205/80.315/80.425 E] × [26.392/26.475/26.558 N], 9–11 km apart.
- **Ranges:**
  - mixing height: p1 10 m, median 215 m, p99 1,697 m;
  - 2 m temperature: 14.9–35.0 °C;
  - humidity: 35–100%.
- About 7 distinct mixing-height values across the 9 points per hour, so the points span **2–4 ERA5 cells**.
- **Availability:** reanalysis arrives about 5 days late (ERA5T), so in live use these values are not available in real time.

### 2.3 `cell.cams` 0.1.0
- **26,352 records:** same points and coverage, no nulls. Native resolution 40 km.
- **All 9 points carry the same value every hour** (median 1 distinct PM2.5 value per hour), so Kanpur sits in **one CAMS cell**. This is one regional series, not a spatial field.
- **Ranges:** PM2.5 median 38, max 276; NO₂ median 13; O₃ median 78.
- These are model **estimates**. Archived values are reanalysis; the live equivalent would be a forecast with a different error.

### 2.4 `signal.fire` 0.1.0
- **28,909 records**, of which **24,615 form the analysis set:**
  - Suomi-NPP standard-processed (SP), August–September: 828;
  - Suomi-NPP near-real-time (NRT), 1 October – 2 November: 6,547;
  - NOAA-20 NRT, 3–30 November (10–14 November already loaded): 17,240.
- **4,294 test detections** (NOAA-21 and MODIS, 10–14 November) await retraction by the Kanpur administrator (PQ-545).
- **Satellite switch:** the last Suomi-NPP detection is 2 November 08:34 and the first NOAA-20 is 3 November 06:54. Same instrument class (VIIRS, 375 m), but orbits and detection counts differ. **Any fire feature must carry the satellite and be checked for a step at the switch.**
- **Detections:**
  - confidence: nominal 22,595, low 1,568, high 452;
  - day 22,901, night 1,714;
  - FRP median 3.6 MW, p99 22 MW, max 128 MW.
- **Location:** distance from Kanpur p10 140 km, median 585 km, p90 846 km. 350 are within 50 km and 1,561 within 100 km. **94%** lie between south-west and north (the Punjab, Haryana and western UP burning belt).
- **Absence vs missing:** 6 August days, 1 September day and 1 November day have zero detections. The data can't currently tell "no fires" from "no usable overpass" (clouds or a gap). Fire features must say "unknown" there, not 0, until overpass coverage is ingested (§9).

### 2.5 `geo.ward` 0.1.0
- **116 records:** 115 wards plus a test record `ds:kmc:geo/ward/test-x`, which is **excluded**.
- All have valid geometry, and 110 have `ward_no`.
- The union covers 276 km² (80.20–80.48 E, 26.33–26.53 N). **59 of 115 sensors lie outside it** (peri-urban and rural sensors).

### 2.6 Other Kanpur registries relevant to air
- **None of these exist in Kanpur:** `air.quality`, `air.hotspot`, `air.feature_matrix`, `air.model` or `air.source_*`. Interpolation and hotspots have never run here.
- `governance.recommendation`: 9, all from September (the flood and welfare demonstrations).
- `met.forecast`: 10 synthetic records (18 August).
- `geo.osm_feature` (36,066), `cell.builtup`, `cell.greencover` and `cell.heat`: available as static context.

### 2.7 Access and performance
- **Direct SQL** on the current-version index (record type + id range): one week of Kanpur readings (5,354 rows) in **0.2 s**. All 154k export in seconds.
- **Platform query API** (`/v1/query` and `/v1/registry/query`): a time-range filter on `observed_at` **loads the whole record type's live set into Python** and filters there (`services/registry/query.py`). The SDK's `ctx.facts` pulls the entire scope in pages of 5,000. There are no spatial filters and no joins. `write_many` doesn't split batches over 5,000.
  - **What works quickly:** sensor ids end in `-YYYY-MM-DDTHH`, so an **id-range read per sensor** is a time slice on the fast SQL path.
- **Capacity:** the staging disk is **94% used (8.2 GB free)**, and `registry_version` is 69 GB. The server has 8 CPUs and 30 GB RAM (18 GB available). **Derived data must not be written one registry row per sensor-hour or cell-hour.**

---

## 3. Current architecture and data flow (Kanpur, today)

```
iDSS ──kanpur-idss──▶ air.sensor_reading ─┐
Open-Meteo ERA5 ──era5-pblh──▶ cell.boundary_layer (9-pt series)
Open-Meteo CAMS ──cams-regional──▶ cell.cams (9-pt series)       (all backfilled; live schedules OFF)
NASA FIRMS ──firms-fire──▶ signal.fire
                                          └─▶ (station-interpolation 0.1.0, hotspot 0.1.1,
                                               advisory skill 0.2.1: installed, schedules OFF, never run)
governance.recommendation ──decision-router 0.5.1──▶ platform.case/task/inbox_item ──▶ Tasks (approve/reject)
```

**Not connected:** modelling, diagnosis, field reports, effectiveness, and any feature layer. Janaagraha runs the top line live; New Delhi's modelling line fails every hour.

---

## 4. Proposed target architecture

Principles:
1. Source registries stay authoritative and untouched.
2. Derived data is **files plus governed index records**, not row explosions.
3. Every derived value carries an **evidence class**: observed / modelled / inferred / verified.
4. Every stage is an existing platform mechanism: drivers, engines, verbs, subscriptions, `viz.layer`, cases and tasks, the Inbox, Model Lab.
5. Nothing new runs per cell per hour against the registry.

```
SENSE      kanpur-idss · era5-pblh · cams-regional · firms-fire · (new sources §9)        → source registries (unchanged)
INTEGRATE  air-features (enh. pm25-features)  — reads by id range, joins in memory,
           writes a content-addressed Parquet per grain + air.feature_matrix 0.2 index record
ESTIMATE   air-estimator (new; IDW/neighbourhood/regional models; XGB via pm25-model)
           → research: metrics only (air.model 0.2 + eval records); operational: air.quality 0.2 for the latest hour only
ASSURE     air-sensor-assurance (new) → air.sensor_assessment (per sensor-window, only when a detector fires)
           + air.sensor_profile (one per sensor, versioned daily)
DIAGNOSE   air-diagnosis 0.2 (rewrite) → air.diagnosis (ranked hypotheses + evidence, incl. "unknown")
RECOMMEND  air-recommendation-expert 0.2 (hotspot / episode / sensor-issue / verification kinds)
           + air-quality-advisory (rule citations) → governance.recommendation (existing)
ROUTE/ACT  decision-router (fixed) → case/task/Inbox (existing) → field-report app (air form) → air.field_report
VERIFY     effectiveness-engine-aos (generalised) → intelligence.effectiveness
LEARN      Model Lab (regression scorers) ← air.model / eval_run / field_report outcomes
SEE        Visualize (viz.layer per output), Air Explorer (fixed), Ward Air Board (built), Air Admin → Sensor Network
```

**Why files for the feature layer.** At three grains for four months:
- context × point-hour: about 26k rows;
- sensor-hour: about 154k;
- cell-hour at H3 res 9 over the AOI: about 300 cells × 2,928 h ≈ 0.9M.

As registry rows that would cost several GB of an 8 GB margin. As Parquet blobs it is tens of MB. `pm25-features` and `pm25-model` already use this pattern (filestore blob plus `air.feature_matrix` pointer), so this is reuse, not a new platform service.

---

## 5. Common spatiotemporal data model

### 5.1 Keys and conventions
- **Time:**
  - `hour_utc` (ISO, on the hour) is the join key.
  - `hour_ist` and IST calendar features (hour of day, weekday, holiday flag) are derived for display and features only.
  - Each source row keeps `observed_at` and, where known, `available_at`: ERA5 ≈ +5 days, CAMS reanalysis vs forecast, FIRMS NRT ≈ +3 h, SP ≈ +2–3 months, iDSS ≈ +1 h.
  - **Research runs may use only inputs whose `available_at` ≤ the prediction time.** "Retrospective" vs "operational" is a run parameter.
- **Space:**
  - sensor = point (lat, lon);
  - cell = H3 res 9 (about 0.1 km², 174 m edge);
  - context = sample point plus `native_resolution_km` (31 for ERA5, 40 for CAMS).
  - **Coarse values mapped to fine cells keep their native resolution** in every row, and the CAMS series counts as one regional value.
- **Ward:** point-in-polygon against `geo.ward` (test record excluded). `ward_text` is kept alongside, with a `ward_mismatch` flag.

### 5.2 The three grains (each a Parquet table plus one `air.feature_matrix` 0.2 record)

| Grain | Key | Content |
|---|---|---|
| **G1 Regional context** | `point_h3`, `hour_utc` | ERA5 BLH, T2m and RH2m; CAMS PM2.5, PM10, NO₂, O₃ and SO₂; lags 1/3/6/24 h; 24 h means; native resolution; `available_at`. |
| **G2 Sensor context** | `sensor_id`, `hour_utc` | The reading (target, never a feature of itself); network, reference flag and co-location group; G1 from the nearest point (plus distance); area wind (flagged "assigned, not measured"); neighbourhood features **excluding the sensor itself**; fire exposure; calendar; quality flags from assurance. |
| **G3 Spatial context** | `cell_h3`, `hour_utc` | G1 from the nearest point; neighbourhood features from sensors (distance-weighted); fire exposure; static land use (roads, built-up, green, population, nightlight); estimates and uncertainty (from `air-estimator`). |

### 5.3 Neighbourhood features without leakage
- **Every network-derived feature for sensor *s* at hour *t* is computed from the other sensors only:** the citywide median, cohort medians, IDW, k-nearest and residual-based features.
- **Indirect leakage is closed too:** a citywide median used for *s* is recomputed without *s*, and so is any calibration factor learnt from *s*'s own target window.
- Implemented as leave-one-out aggregates (a sum and count minus self), so the cost stays O(N).

### 5.4 Fire exposure (configurable)
For each target (sensor or cell) and hour *t*:

E = Σ FRP_i × w_conf(c_i) × K_d(d_i) × K_t(t − t_i) × K_wind(θ_i, wind)

where:
- `K_d` is exponential or step distance bands (50/150/400/800 km);
- `K_t` is lags over 0–72 h;
- `K_wind` is the alignment between the fire→target bearing and the **upwind direction from ERA5 or area wind**, never assumed.

Rules:
- Features are reported per band **and** wind-aligned.
- The `satellite` stays a column, and an indicator marks the 2–3 November switch.
- On days without satellite coverage information, `fire_obs_status = unknown` and the value is null, not 0.
- FRP is labelled an intensity proxy; no conversion to emissions.

### 5.5 Provenance carried by every derived row or file
- the source record id ranges and counts;
- the content hash of each input extract;
- the `transform_version` (component@version plus configuration hash);
- `model_version` where relevant;
- `native_resolution_km`;
- `uncertainty` (interval or SD);
- `quality_flags`;
- `evidence_class`.

---

## 6. Reuse and enhancement matrix

Each row says why the change is needed, what is reused, what changes, and how it will be measured.

| # | Change | Why | Reuse | What changes | Measured by |
|---|---|---|---|---|---|
| E1 | **Clean-up (Stage 0)** | Test and demo data and broken or duplicate components distort every result | Retract tool (PQ-545) | Retract 7 demo/test readings, 4,294 test fires and the ward test record; uninstall the `ds:airawat:*` 0.1.0 duplicates; switch off New Delhi's failing modelling schedules | Counts after; no failing schedules |
| E2 | `pm25-features` → **`air-features` 0.9** | Integration layer for G1–G3 | Join code, blob-plus-index pattern, `air.feature_matrix` | Id-range reads; nearest-point join; leave-one-out neighbourhood; fire, wind and calendar; `available_at`; fix the `h3` import; Kanpur-agnostic; tests | Row counts vs source; leakage unit tests; rebuild hash is reproducible |
| E3 | `station-interpolation` → **`air-estimator`** (new engine; interpolation kept as one method) | §5 models and stored evaluation | IDW and AOI cell loop | Model family list (§8); staleness limit; uncertainty; writes `air.quality` 0.2 for **operational hours only** | MAE/RMSE/bias/coverage on identical populations |
| E4 | `pm25-model` 0.7 | Tree model as one family | XGB, `air.model`, champion gate | Chronological splits; metrics stored; gate on the same evaluation population; runs in the modelling runtime | As E3 |
| E5 | **`air-sensor-assurance`** (new) | Phase 7–8 | Nothing comparable exists | Detectors (§8.4); profiles; fault injection | Detection precision and recall on injected faults; false-alarm rate on clean sensors |
| E6 | `air-diagnosis` 0.2 (rewrite) | Hypotheses, not bands | Activity proxies from emission-apportion as **evidence** | Ranked hypotheses with supporting and contradicting evidence, plus "unknown"; no percentages | Expert review of a sample; agreement with field reports over time |
| E7 | `air-recommendation-expert` 0.2 | One recommender for all air kinds | Its rule table; `ctx.recommend` | Kinds: hotspot, episode, local source, sensor fault, calibration, verification. Evidence links; place names; `created_at`; one per new trigger, not per history | Recommendation accepted/rejected ratio; time to decision |
| E8 | `air-quality-advisory` 0.2.2 | Public advisories cite rules | Rule cascade, citations | Latest hour only; AOI-scoped; Kanpur rules approved by Kanpur's steward | Correct rule fired on replayed episodes |
| E9 | `decision-router` 0.5.2 | Correct routing | All | Filter by recommendation `kind` and solution; decider from configuration (`air.enforcement-officer`, `air.sensor-maintainer`); timestamps from the recommendation or now | Every task has a time, decider and kind |
| E10 | `field-report` app + **`air.field_report`** | Close the loop | Offline signed outbox, phone UI | A per-type form (configuration) writing `air.field_report`; photo via the file store; link to the case/task; completes the task | Reports per inspection; time to close |
| E11 | `effectiveness-engine-aos` 0.2 | Verify outcomes | Decision → evidence traversal | The target measure comes from configuration (`air.quality`/`air.sensor_reading`); before/after windows around the decision; a control area | Effect estimate with an interval; field-report concordance |
| E12 | Model Lab + `model-eval` (or `air-experiments`) | Researcher interface | `intelligence.eval_run/result`, the Model Lab UI | Regression scorers; air experiment records; historical replay; fault-injection runs | Reproducible run from a configuration hash |
| E13 | Air Explorer 0.3, Ward Air Board 0.2, Air Admin → **Sensor Network** 0.2 | Four user groups | Visualize (`viz.layer`), Tasks | Time-scoped queries (latest per cell); evidence-class badges; provenance drawer; phone layouts | 390 px test; task completion in usability walk-throughs |
| E14 | Retire `governance-rules`, `pm25-apportion` and `pm25-emission-apportion` for Kanpur; retire `feature-backfill` and `corpus-builder` for Kanpur | Conflicting ids, unvalidated numbers, superseded | — | Not installed in Kanpur | — |
| P1 | *(platform, needs approval)* push the `observed_at` range filter to SQL; `write_many` splits batches | Performance; avoids per-component workarounds | Kernel query module | A small kernel change | Query time for a 1-week range |

**Platform rule observed throughout:** no parallel services. Maps go through `viz.layer` and Visualize; approvals through case → task → Tasks; models through `air.model` and Model Lab; field capture through the field-report app.

---

## 7. Proposed record-type changes (for the domain owner's approval; none filed)

| Type | Change | Why existing types aren't enough |
|---|---|---|
| `air.feature_matrix` 0.2.0 | Add `grain` (context/sensor/cell), `spec` (feature list plus version), `time_range`, `inputs` (record-type id ranges, counts and hashes), `split` labels, `leakage_policy`, `available_at_policy` | 0.1.0 has no grain or input lineage |
| `air.model` 0.2.0 | Add `task` (sensor-estimate/grid), `family`, `evaluation` (population hash, splits, MAE/RMSE/bias/coverage per network, regime and location), `uncertainty_calibration`, `evidence_class: modelled` | 0.1.0 holds only leave-station-out r² |
| `air.quality` 0.2.0 | Add `evidence_class`, `uncertainty` {sd or p10/p90}, `model_ref`, `inputs_ref`, `native_resolution_km`; ids with the hour (no overwrite) | Today modelled and interpolated values are indistinguishable, with no uncertainty |
| **`air.sensor`** 0.1.0 (new entity) | network, reference grade, vendor id, location history, co-location group, installation and calibration metadata (when known) | Sensor identity exists only inside readings |
| **`air.sensor_assessment`** 0.1.0 (new) | sensor, window, detector id and version, indicator, severity, confidence, evidence (reading ids and ranges), verdict (suspected fault / local pollution / insufficient evidence) | No assurance type exists |
| **`air.sensor_profile`** 0.1.0 (new) | per sensor: availability, spatial, temporal and environmental consistency, calibration stability, integrity, reference agreement, evidence completeness, fingerprint parameters, valid_from | Same |
| **`air.diagnosis`** 0.1.0 (new) | target (cell, ward or city), window, ranked hypotheses {category incl. `unknown`, support, contra, strength (ordinal), evidence refs}, method version; **no source percentages** | `air.source_apportionment` implies mass shares |
| **`air.field_report`** 0.1.0 (new, as declared) | case/task ref, location, time, inspector role, findings (fixed list plus text), photos (file refs), independent measurement {instrument, value, duration}, corrective action, follow-up observations | Declared, never governed |
| `governance.recommendation` | No schema change. Use the existing fields with `kind` values for the six air kinds | Fits as it is |

Ownership: the `air` domain owner (default `airawatstandards`). Each is filed as a manifest in `tenant-bootstrap/manifests/` for the owner to approve.

---

## 8. Research and model-evaluation plan

### 8.1 Splits and populations
- **Chronological:**
  - Train: August–September.
  - Calibrate: October.
  - Evaluate: November.

  Constraints from the audit:
  - CPCB exists only from 7 October, so **reference-grade evaluation is possible only on 7–31 October (calibration) and November (evaluation)**.
  - Airveda is absent in November, so the November population differs from the training population. Results are reported per network, and the Airveda results come from October.
- **Identical populations:** every model is scored on the same (sensor, hour) set. Coverage, the share of that set a model can predict, is reported separately and never folded into the error.
- **Two truths:** (a) agreement with other low-cost sensors (leave-one-sensor-out), and (b) agreement with **CPCB reference stations**. These are reported in separate columns, never pooled.
- **Retrospective label:** this period informed earlier work, so all results are marked *retrospective benchmark*. A prospective test on December–January data is planned before anything goes live.

### 8.2 Models (Phase 5), each a configuration of `air-estimator` or `pm25-model`
1. Static 3 km neighbourhood mean (leave self out).
2. Citywide median (leave self out).
3. Fixed-cohort citywide median (sensors present in ≥80% of hours in training).
4. Continuous distance-weighted (IDW with power and radius tuned on October).
5. Regional plus neighbourhood: CAMS or cohort-median regional term plus an IDW residual.
6. Plus historical sensor relationships: each sensor's learnt ratio and offset to the regional term (from the training window only).
7. Plus ERA5 (BLH, T, RH; lags).
8. Plus CAMS.
9. Plus fire exposure.

Then an **ablation table**: model 5 plus each block alone, and all blocks minus each one.

### 8.3 Metrics
- MAE, RMSE, bias and coverage.
- Prediction intervals: empirical coverage of p10–p90 from October residuals (conformal).
- Broken down by:
  - pollution regime (CPCB 24-hour bands applied to the regional term);
  - network;
  - location (inside the polygons vs outside);
  - time of day (IST);
  - fire episode vs not;
  - before vs after the satellite switch.

### 8.4 Assurance detectors (Phase 7), evaluated by **synthetic fault injection**
- **Injection never touches source records.** Faults are applied to the G2 table in memory, from a seeded fault specification, stored as an experiment.
- **Fault types:**
  - spikes and drops;
  - offset and gain drift;
  - freeze;
  - clipping;
  - replay of an earlier period;
  - delay and missing data;
  - humidity-dependent error;
  - **simultaneous faults across several sensors and a whole network.**
- **Detectors run at different windows:**
  - hourly: plausibility, spikes;
  - 6–24 h: freeze, spatial residual;
  - 3–14 days: drift, change against the sensor's conditional fingerprint (its residual against the regional term given humidity, temperature and hour);
  - network-wide: common-mode.
- **Scores:** precision and recall per fault type and size, time to detection, and the false-alarm rate on sensors believed clean (co-location site, CPCB).
- **Real faults in the data serve as checks:** the 20 sensors frozen for ≥24 h, Aurassure PM10 clipping, the Airveda humidity cap, and Atmos gases.
- An unexplained deviation is classed **insufficient evidence**, not a fault, unless the detectors agree and the neighbourhood doesn't show the same event.

### 8.5 Infrastructure
- Experiments are records (configuration hash, input feature-matrix hashes, code version, seed, results), compatible with Model Lab's `intelligence.eval_run/result`.
- Runs execute as components in the **modelling runtime** (numpy, xgboost, pyarrow), the fix for New Delhi's in-process failure.
- First runs are on the Mac or in an isolated sandbox, on an export, before any run on staging.

---

## 9. Additional data backlog (prioritised by how much uncertainty each resolves)

Access details marked *verify* are from general knowledge and not yet confirmed.

| P | Source | Holder | Access | Resolution | Value | Ingestion |
|---|---|---|---|---|---|---|
| 1 | **CPCB CAAQMS history** for the 3 Kanpur stations (from 2018), with T, RH and wind from the stations | CPCB / UPPCB | CPCB CCR portal download; OpenAQ (needs a key) *verify* | Station, 15 min–1 h | Reference truth outside October–November; seasonal calibration | `openaq-archive` (batch the writes) |
| 2 | **Sensor metadata:** make, model, firmware, install date, height, calibration and maintenance logs, co-location records | KMC / KSCL, vendors (Airveda, Aurassure), iDSS operator | Request through KMC | Per sensor | Turns assurance from inference into evidence | `air.sensor` via the Data Import app |
| 3 | **Co-located reference campaigns:** low-cost next to CPCB for 2–4 weeks per network | KMC with UPPCB; IIT Kanpur *verify* | Field campaign | Hourly | Calibration ground truth | Existing readings plus `air.field_report` |
| 4 | **IMD / AWS weather** (measured wind, T, RH) | IMD; iDSS `imd` (currently HTTP 500) | Fix the iDSS feed; IMD data services *verify* | Station, hourly | Replaces assigned wind | `kanpur-idss` (imd source) |
| 5 | **FIRMS overpass/coverage + NOAA-21 VIIRS** | NASA | FIRMS API (key in place) | 375 m, per overpass | Absence vs missing; satellite-switch control | `firms-fire` (adds sources) |
| 6 | **Satellite AOD (MAIAC) and TROPOMI NO₂** | NASA / ESA Copernicus | GEE / Copernicus (free) *verify* | 1 km / 5.5 km, daily | Spatial PM proxy; traffic/industry NO₂ evidence | `maiac-aod` (exists); new TROPOMI driver |
| 7 | **Roads, land use, built-up** | OSM, Dynamic World, GHSL | Open | Vector / 10 m | Static covariates; dust and traffic evidence | `osm-roads`, `landcover-dw`, `population-ghsl` (exist) |
| 8 | **Industrial units and consents** (red/orange category, stacks) | UPPCB consent registry; CPCB 17-category list *verify* | Request / RTI | Point | Industrial hypotheses | Data Import + a new `ref.industry` type |
| 9 | **Construction permits / C&D sites** | Kanpur Development Authority, KMC | Request | Point, dated | Dust hypotheses | Data Import |
| 10 | **Traffic / mobility** | Kanpur Smart City (ICCC/ATCS), commercial speed data *licence* | Request / licence | Link, 15 min | Traffic hypotheses | New driver (generic mobility) |
| 11 | **Waste-burning and fire complaints** | KMC grievance / IGRS, CPCB Sameer app *verify* | Request / export | Point, dated | Local burning evidence; verification | `record-importer` → `signal.incident` |
| 12 | **Emission inventory** (Kanpur source-apportionment study, EDGAR/CAMS-GLOB-ANT) | IIT Kanpur, JRC, ECMWF *verify* | Publications / open grids | 0.1° | Priors for hypotheses (not shares) | `ref.emission_factor` (needs a record type) |

---

## 10. Phased implementation and deployment plan

Each stage ends at a gate: what must be true, and who approves. Nothing reaches officers before Stage 6.

| Stage | Content | Gate (approver) |
|---|---|---|
| **0. Clean-up** (days) | E1: retract test and demo data (Kanpur admin); uninstall duplicates; switch off New Delhi's failing modelling schedules or move them to the modelling runtime | Counts verified; no failing air schedules (owner) |
| **1. Integrate + baselines, offline** | E2 `air-features` on an export; G1–G3 tables; leakage tests; models 1–5; first audit-backed results | Reproducible tables and baseline table reviewed (owner) |
| **2. Record types** | File `air.feature_matrix` 0.2, `air.model` 0.2, `air.quality` 0.2, `air.sensor`, `air.sensor_assessment`, `air.sensor_profile`, `air.diagnosis`, `air.field_report` | **Domain owner approves** each |
| **3. Estimation + evaluation** | E3, E4, E12; models 6–9 and the ablation; Model Lab regression view; publish to the Marketplace; install in Kanpur; runs on staging in the modelling runtime (blobs, not rows) | Results reviewed; disk impact measured (owner) |
| **4. Assurance** | E5 with fault injection; profiles for 115 sensors; Sensor Network app | Detector scores accepted (owner + sensor network admin) |
| **5. Diagnosis + recommendations, shadow mode** | E6–E9; Kanpur air rules proposed from approved instruments (NCAP/GRAP/UPPCB) and approved by Kanpur's steward; replay August–November; recommendations written to a **shadow** kind not routed to people | Shadow review: precision of recommendations on replay (owner + KMC officer) |
| **6. Act + verify** | E10, E11; `air.field_report` form; decider roles mapped in Kanpur; route a small set of kinds to Tasks | **Owner approves switching on officer-facing automation** |
| **7. Live** | Live schedules (kanpur-idss hourly; ERA5/CAMS series daily, **never the per-cell live mode**; FIRMS every 3 h within the rate limit); prospective evaluation December–January | Prospective results vs retrospective (owner) |

**Cross-cutting plans**
- **Migration:** new record-type versions are added, never edited in place. Existing records are unchanged; `air.quality` 0.2 uses new ids.
- **Testing:** unit tests for leakage, joins and detectors. Fault-injection suites. Historical replay. A 390 px phone test for every app.
- **Backfill:** blobs per month, from source registries only.
- **Rollback:** each component version is installed per organisation (ADR-0163), so a rollback reinstalls the prior version. Derived records carry `transform_version` and can be retracted by range.
- **Observability:** each run writes a RESULT with counts and durations. Feature-matrix hashes are kept. An assurance summary runs daily.
- **Resources:** the integration and feature runs are estimated at under 2 GB RAM and under 5 minutes per month of data (to be measured in Stage 1). Registry growth is held to about 10k records per month (index records, assessments that fire, profiles and diagnoses), with the bulk in blobs. **Staging disk headroom (8.2 GB) needs attention before Stage 3:** filestore blobs share the same disk.

## Open decisions for the owner
1. Approve Stage 0, which includes retractions run by the Kanpur administrator and switching off New Delhi's failing schedules.
2. Choose between (a) extending Model Lab and recovering or writing `model-eval` for regression, and (b) a dedicated `air-experiments` engine using the same records. The recommendation is (a).
3. Disk: whether to free staging space (old registry versions, images) or add volume before Stage 3.
4. The data requests in §9 rows 1–4 need KMC to ask sensor vendors, UPPCB and IMD.
