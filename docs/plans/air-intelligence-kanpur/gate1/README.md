# Air Intelligence for Kanpur: Gate 1 review pack (Stage 0 plan and offline Stage 1)

Status: **for review**. Nothing here has been deployed, approved or executed on staging, with two exceptions:
- the read-only exports;
- the staging disk clean-up you approved on 2026-12-20 (PQ-546/547).

Date: 2026-12-20.

| # | Deliverable | Where |
|---|---|---|
| 1 | Stage 0 execution plan and verified impact | §1 below; exact lists in `stage0/` |
| 2 | Revised component architecture and canonical solution manifest | §2; `air-intelligence.solution.proposed.yaml` |
| 3 | Observation quality screening specification | §3 |
| 4 | Integrated spatiotemporal datasets (offline) | §4; `datasets-manifest.json` |
| 5 | Reconciliation: research dataset vs registry | §5 |
| 6 | Initial regional pollution analysis | §6 |
| 7 | Initial co-location and sensor-response analysis | §7 |
| 8 | Baseline model comparison | §8 |
| 9 | Generic Model Lab enhancements | `09-model-lab-proposal.md` |
| 10 | Measured storage, memory and time; retention and capacity | §9 |
| — | Data requests (drafts, not sent) | `data-requests.md` |

The scripts are in `scripts/`; the tests are in `scripts/test_aq_build.py` (7 tests, all passing); the numeric results are in `analyses-results.json`.

**All results are retrospective research benchmarks on August–November 2026 data that has already informed earlier research.** They are not operational performance.

---

## Headline findings (they change the plan)

1. **The registry is missing about a third of the observations.** Compared with the research dataset (`Kanpur_Research_Data_Aug-Nov_2026.xlsx`), the registry lacks **75,585 sensor-hours** (§5).
   - Most of the gap is **Airveda from late October to November** (the research set has 30,204 Airveda readings in November; the registry has none) and about 30,000 Aurassure readings.
   - The cause is in ingestion (the iDSS API or the driver), not in the sensors.
   - Until it is fixed, **every November result below excludes Airveda.**
2. **What low-cost sensors report in November is mostly sensor response, not air.**
   - Near CPCB stations, Aurassure reads a median **3.0×** CPCB (p10–p90 2.0–3.8) and Airveda **1.5×** (1.1–2.0).
   - In November the low-cost citywide mean is 244 µg/m³, against **CPCB 76** and CAMS 105.
   - At the co-location site, the Aurassure/Airveda ratio rises with **concentration (1.06 → 1.44), humidity (1.11 → 1.46) and cooler temperatures**, and drifts week by week (1.23 → 1.39).

   This is the strongest evidence for your sensor-response model, and for keeping network-consensus outputs out of anything labelled as ambient concentration.
3. **Agreement and accuracy rank models in opposite orders** (§8).
   - Against other low-cost sensors in November, the best model has an MAE of 61.
   - Against CPCB, every model built from low-cost neighbours has an **MAE of 167–206 with bias of +150 to +205**.
   - CAMS calibrated in October scores **38.6** against CPCB in November.

   The two truths must never be pooled, as you specified.
4. **Mixing height explains much of the day-to-day level.** log PM2.5 falls with log mixing height (slope −0.35 overall; −0.87 at night and −0.11 in the afternoon). On a daily basis, meteorology plus trend explains R² 0.79 of the citywide level.
   - **Fire exposure adds +0.01** after meteorology, and +0.002 once CAMS is included. With only one burning season, fire and season can't yet be separated (§6).
5. **One low-cost sensor stands 16 m from the CPCB FTI Kidwai Nagar station:** Airveda `1203260031`, 255 overlapping hours, 7–26 October.
   - It reads 2.4× the station, and the ratio rises with humidity (2.2 → 3.1).
   - A linear response with a humidity-growth term raises R² from 0.56 to 0.74.

   It is a real reference-calibration opportunity, once November data is recovered and the physical siting is confirmed.

---

## 1. Stage 0 execution plan (verified impact; nothing executed)

**Principle:** every removal is reversible, and every record removal is a **retraction**. The kernel's `POST /v1/registry/retract` writes an attributed tombstone. The record leaves current views, but its history stays queryable at earlier knowledge-times (`core/kernel/api/app.py:203-228`). Nothing is hard-deleted. **Each step needs that organisation's administrator,** who signs in to run it.

### 1a. Kanpur retractions (kanpur-admin)

| List | Count | Content | Impact checked |
|---|---|---|---|
| `stage0/kmc-retract-readings.txt` | 7 | `demo-openaq-1..3`, `demo-stn-1..3` (19 Aug), `test-openaq-1` | Not referenced by any recommendation, hotspot or quality record (Kanpur has none). Already excluded from the offline datasets. |
| `stage0/kmc-retract-ward.txt` | 1 | `ds:kmc:geo/ward/test-x` ("Test") | No sensor or ward link points to it. Excluded offline. |
| `stage0/kmc-retract-fires.txt` | 4,294 | NOAA-21 (2,692) and MODIS (1,602) detections for 10–14 Nov, written by my test run (PQ-545) | Nothing reads `signal.fire` yet. NOAA-20 already covers those days. |

**How to run:** `bash tools/kanpur/retract_ids.sh kmc kanpur-admin <list>` (in the ops repo). The password is typed, never stored, and only counts are printed.

**Note:** the data-plane rule that "facts may be retracted only by a certified component" is **not enforced on staging** (`DATAPLANE_ENFORCE` is unset, so it only logs). If it is turned on later, these retractions would need to go through the producing driver.

**Rollback:** read the record as it was before the retraction (`known_as_of`) and write it back. History keeps every version, so the restored record is identical apart from its new transaction time. A small restore script is to be added next to `retract_ids.sh` before execution.

### 1b. Kanpur: old platform-named duplicate components (kanpur-admin)

| Component (installed) | Current replacement in Kanpur | What still points at the old one | Required order |
|---|---|---|---|
| `ds:airawat:engine/decision-router` 0.1.0 | `ds:airawatdeveloper:engine/decision-router` 0.5.1 | **Enabled** subscription `ds:kmc:platform/subscription/recommendation-to-router`. With it, **every recommendation is routed twice** (by the old and the new router, through `subscription/decision-router--governance-recommendation`). | 1. Disable that subscription. 2. Uninstall. |
| `ds:airawat:skill/air-quality-advisory` 0.1.0 | `ds:airawatdeveloper:skill/air-quality-advisory` 0.2.1 | Schedule `ds:kmc:platform/schedule/air-quality-advisory` (off) | Delete the schedule (it is recreated by the solution in Stage 6), then uninstall |
| `ds:airawat:engine/station-interpolation` 0.1.0 | `ds:airawatdeveloper:…` 0.1.0 | Schedule `ds:kmc:schedule/station-interpolation-10_x_x_x_x` (off) | Same |
| `ds:airawat:driver/kanpur-idss` 0.1.0 | `ds:airawatdeveloper:driver/kanpur-idss` 0.2.2 | Schedule `ds:kmc:schedule/kanpur-idss-0_x_x_x_x` (off) | Same |
| `ds:airawat:driver/air-sensors` 0.1.0 | `ds:airawatdeveloper:driver/air-sensors` 0.3.0 | None | Uninstall |
| `ds:airawat:engine/governance-rules` 0.1.0 | Retired by design (its output breaks the recommendation schema; discovery §1.2) | None (and the `airawatdeveloper` 0.1.1 copy is also installed) | Uninstall both |
| `ds:airawat:agent/air-quality-expert` 0.1.0 | `ds:airawatdeveloper:agent/air-quality-expert` 0.1.0 | None | Uninstall |
| Schedule `ds:kmc:schedule/hotspot-detection-20_x_x_x_x` | Points at `ds:airawat:engine/hotspot-detection`, **which is not installed** | — | Delete the schedule |

**Not touched:** `ds:airawat:*` flood, heat, terrain, landcover, doc-acquire, cell-indexer, coverage-qa, the providers and `solution/urban-flood-response` (separate solution, separate owner decision).

**Also found:** an enabled subscription `recommendation-to-framer` runs `welfare-recommendation-advisory` on **every** recommendation, including air ones. It needs a filter by recommendation kind. That is a Stage 5 item, recorded here because it matters once air recommendations exist.

**How:** in the Components app (`/bridge/uninstall`, tenant administrator) and the schedules page (`/bridge/schedule`).

**Rollback:** reinstall the same version from the Marketplace (ADR-0163: per-organisation copies) and re-enable the subscription or schedule. The subscription and schedule records are kept, disabled, until Stage 6, so rollback is a toggle.

### 1c. New Delhi: failing modelling schedules (New Delhi administrator)

| Schedule | State | Last result (2026-12-20) | Proposal |
|---|---|---|---|
| `pm25-nowcast` (pm25-model, hourly) | on | **fail** ("No module named numpy": runs in-process, not in the modelling runtime) | Switch off |
| `pm25-train` (pm25-model, weekly) | on | **fail** (same) | Switch off |
| `pm25-emission-apportion` (hourly) | on | **refused** (source can't be fetched for its certificate check) | Switch off |
| `pm25-features` (hourly) | on | ok, but writes a feature matrix every hour that nothing can use while the model fails. It also has the neighbour-feature bug (discovery §1.2). | Switch off |
| `pm25-apportion`, `pm25-cams`, `pm25-pblh`, `pm25-weather` | off | — | Leave off (the per-cell CAMS/ERA5 live modes filled the disk in November) |

**Impact:** New Delhi's `air.quality`, `air.feature_matrix` and `air.source_apportionment` already stopped updating in mid-October and mid-November. Nothing downstream depends on them: New Delhi has **no** `platform.subscription` records (checked), and only Air Explorer reads these types, showing the last values.

**Rollback:** switch back on.

**Disk:** switching off `pm25-features` stops one filestore blob and one record per hour.

### 1d. Kanpur registry gap: re-backfill (needs your approval, after diagnosis)

The 75,585 missing sensor-hours (§5) should come back through `kanpur-idss`, not by importing the spreadsheet: the platform source stays the system of record.

**Diagnosis first:** today's probe of iDSS (read-only, writes nothing) **timed out** ("iDSS unreachable"), so whether the API now returns Airveda for November is not yet known.

**Then, if it does:** re-run the backfill for 19 October – 30 November. Existing records are rewritten only where a value is missing; the driver writes by id, so present hours get a new identical version, and the driver should skip ids already present (a small 0.2.3 change).

---

## 2. Revised component architecture and canonical manifest

**One canonical definition:** `components/solutions/air-intelligence/solution.yaml` at **0.3.0**, replacing both `meta.yaml` 0.1.0 and `solution.yaml` 0.2.0. The proposal is in `air-intelligence.solution.proposed.yaml`, beside this file. It fixes:
- **Members** pinned only to versions that exist, with ids checked against the monorepo and Marketplace.
- **Both automations declared and contributed:**
  - `air.hotspot → air.recommend`;
  - `governance.recommendation[kind in air.*] → decision.route`.
- **Routing:** shadow recommendations (`status: shadow`) are excluded by the subscription filter **and** by the router (defence in depth).
- **The decider and sensor-maintainer roles** declared and passed to the router through configuration, not code defaults.
- **Record types** listed with their governance status (approved, proposed, retired).

### Component architecture: three models kept apart

```
                 ┌─────────── OBSERVE ───────────┐
 iDSS / CPCB ──▶ air.sensor_reading (authoritative, never modified)
                 └──▶ qa-basic (pre-estimation): flags + include/exclude/weight per reading → Parquet
                                       │
 ERA5 / CAMS / FIRMS / wards ──▶ air-features (enh. pm25-features): G1 context · G2 sensor-hour · G3 cell-hour
                                       │   (Parquet + intelligence.dataset index record; lineage)
            ┌──────────────────────────┼───────────────────────────────┐
   (A) AMBIENT model             (B) NETWORK-CONSISTENCY model    (C) SENSOR-RESPONSE model
   estimand: physical PM2.5     estimand: what the low-cost        estimand: one sensor's/vendor's
   truth: CPCB (+co-located      network would report here          reading given (A), RH, T, health
   reference); CAMS as prior     truth: held-out low-cost sensors   truth: co-located pairs, CPCB pairs
            │                              │                               │
            └───────────── air-sensor-assurance (statistical, post-estimation): drift, spatial, behaviour ─┘
                                       │
   air-diagnosis (hypotheses) · air-recommendation-expert (kinds) · advisory (rule citations)
                                       │ shadow until Gate 6
   decision-router → case/task → Tasks · field-report (air form) → air.field_report · effectiveness
                                       │
   Model Lab (generic experiments; truth sets kept apart) · Visualize/Air Explorer/Ward board/Sensor Network
```

- **Model registry entries** (`intelligence.model`, proposal §9) carry `estimand ∈ {ambient_concentration, network_consensus, sensor_response}` and `truth_set`. A network-consensus model can never be promoted to produce `air.quality` with `evidence_class: modelled_ambient`.
- **Outputs carry `evidence_class`:** observed, modelled ambient, modelled network-consensus, inferred, or verified. Every app shows it.
- **Record types to submit:** `air.sensor`, `air.sensor_assessment`, `air.sensor_profile`, `air.diagnosis`, `air.field_report`, `air.quality` 0.2. The generic `intelligence.dataset`, `intelligence.model` and `intelligence.eval_*` 0.3 replace the planned `air.feature_matrix` 0.2 and `air.model` 0.2: same content, generic for Model Lab. All go through the `air` and `intelligence` domain owners as manifests; none is filed yet.

### Pre-operational fixes (required before Stage 6)

| Fix | Where | Status |
|---|---|---|
| The `air.hotspot → air.recommend` automation | Solution contribution | Declared in the proposed manifest |
| The advisory averages all history | `air-quality-advisory` | Latest hour per AOI |
| Hotspot tiers (24 h breakpoints) applied to single hours | `hotspot-detection` | Configurable averaging window (1/8/24 h); breakpoints applied only to the matching window |
| Router routes everything; empty timestamps | `decision-router` | Filter by kind and status; time from the record or now |
| Shadow recommendations can't reach officers | Subscription and router | Both enforce it |

---

## 3. Observation quality screening specification (`qa-basic 0.1.0`)

**Runs before estimation, on every reading. It never changes the reading;** it adds flags and a per-reading decision that downstream models may use to include, exclude or down-weight.

| Check | Rule (configurable) | Flag | Effect on PM2.5 | Count (Aug–Nov) |
|---|---|---|---|---|
| Physical range | PM2.5 0.5–999; PM10 1–1999; PM1 0.5–999; T −5–50 °C; RH 1–100% | `<field>:out_of_range` | reject (PM2.5) | 260 PM2.5; 38 PM10; 7 T |
| Clipping at a vendor cap | Aurassure PM10 ≥ 1000; Airveda RH ≥ 98; Aurassure RH ≥ 100 | `<field>:at_cap` | — (PM2.5 kept; field marked censored) | 1,253 PM10; 8,886 RH |
| Unusable units, by network | Atmos NO₂, O₃, SO₂, CO, T and pressure (implausible narrow bands) | `<field>:unusable_network_units` | — (field excluded) | 2,590 each |
| Frozen | Identical PM2.5 for ≥ 6 consecutive hours | `pm25:frozen` | reject | 930 |
| Repeat | Identical for 3–5 hours | `pm25:repeat` | suspect (weight 0.5) | 3,697 |
| Single-hour spike | > 3× **and** +150 µg/m³ above both neighbouring hours | `pm25:spike` | suspect | 160 |
| PM2.5 > PM10 | PM2.5 > 1.05 × PM10 (PM10 > 5) | `pm25_gt_pm10` | suspect | 386 |
| After a gap | > 6 h since the sensor's previous reading | `after_gap` | suspect | 2,064 |
| Missing / stale | No PM2.5; staleness computed per hour in G2 (hours since the last reading) | `missing` | weight 0 | 4,209 |
| Wind provenance | Wind present on a low-cost reading | `wind:assigned_not_measured` | — (area wind; never treated as a sensor measurement) | 81,766 |

**Result for PM2.5:**

| Network | OK | Suspect | Reject |
|---|---|---|---|
| All | 142,676 (92.5%) | 6,161 | 1,190 |
| Airveda | 90.5% | | |
| Aurassure | 93.9% | | 1.4% |
| CAAQMS | 96.7% | | |
| Atmos | 99.3% | | |

**Not in basic QA by design (statistical assurance, Stage 4, uses estimates):** calibration drift, spatial inconsistency, behavioural change, environmental-response anomalies, common-mode anomalies, replay detection, under- or over-reporting.

**Versioning:** the screening is versioned (`qa-basic 0.1.0`) and its configuration is stored in every dataset manifest.

---

## 4. Integrated datasets (offline)

Built by `scripts/aq_build.py` (`aq-build 0.1.0`) from the registry exports **only**, with nothing written back. Input SHA-256 hashes, configuration, code hash, exclusions, row counts and timings are in `datasets-manifest.json`.

| Dataset | Grain | Rows | Parquet |
|---|---|---|---|
| `qa_readings` | Reading + QA flags | 154,236 | 2.1 MB |
| `sensors` | Sensor: network, reference grade, co-location group, location key, in-AOI, ward by polygon vs text, nearest CPCB | 115 | <0.1 MB |
| `G1_context` | Sample point × hour (9 × 2,928) | 26,352 | 0.8 MB |
| `G2_sensor_hour` | Sensor × hour | 154,236 | 14.7 MB |
| `G3_cell_hour_res8` | H3 cell × hour (1,256 × 2,752 hours with QA-ok readings) | 3,456,512 | 32.8 MB |

**Feature groups** (column prefixes):

| Prefix | Group | Contents |
|---|---|---|
| `reg_` | Regional pollution | CAMS PM2.5, PM10, NO₂, O₃, SO₂; lags 1/3/6/24 h; 24 h mean; native resolution |
| `atm_` | Atmosphere | ERA5 BLH (lags, 24 h mean), 2 m T and RH; **area wind** from iDSS's shared values (vector mean, *from*-direction, number of sensors). ERA5 wind is **not ingested** and not assumed. |
| `nbr_` | Neighbourhood | City median, IDW, nearest-3 mean, fixed-cohort median, number of peers; each under four leave-out policies |
| `loc_` | Local characteristics | In AOI, ward by polygon, ward text, ward mismatch. Static land use is to be added from existing layers. |
| `emi_` | Emission signals | Fire FRP by distance band (0–50/150/400/900 km) × lag (0–24/24–48/48–72 h); decayed fire index; **upwind-weighted** index; satellite; satellite-switch indicator; observation status |
| `sen_` | Sensor characteristics | Network, reference grade, co-location group, location key, nearest CPCB and distance, sensor T and RH |
| `qa_` | Observation quality | Flags, decision, weight |
| `cal_` | Calendar (IST) | Hour, weekday, Diwali window |
| `y_` | Targets | PM2.5, PM10 (never used as features of themselves) |

**Corrections from the earlier proposal**
- **H3 cell count:** the AOI `kanpur-core` (bbox 80.15–80.48 E, 26.35–26.60 N, 915 km²) has **8,789 cells at res 9**, 1,256 at res 8 and 61,534 at res 10. The ward area alone (277 km²) is 2,664 at res 9. My earlier "about 300" was wrong.
  - A res-9 cell-hour table for four months would have **25.7M rows**. So the G3 resolution is a parameter (`--g3-res`): whole-period tables at res 8, res 9 only for selected hours or evaluation cells.
  - 86 of 115 sensors are inside the AOI.
- **Leave-out medians are exact:** the excluded set is removed and the median recomputed. They are not sum/count subtraction, which is only valid for means. This is tested.
- **Leave-out policies:**
  - leave-sensor-out (`lo_self`);
  - leave-location-out (`lo_location`, ~110 m key);
  - leave-co-location-group-out (`lo_group`);
  - leave-network-out (`lo_network`).

  Each produces its own feature columns, so an experiment selects its policy explicitly. Neighbourhood features use only QA-ok **low-cost** peers. CPCB is kept as truth, never as a feature.
- **Wind convention:** wind direction is where the wind comes **from**. A fire is upwind when the bearing from target to fire ≈ the wind's from-direction; alignment = max(0, cos(bearing − wind_from)). This is tested.
  - The upwind share of the fire index is 0.35 in October and 0.39 in November.
  - Local area wind is a weak proxy for transport over 140–850 km (fire distances p10–p90). The upwind feature is therefore kept **beside** the direction-free index, not instead of it.
- **Fire absence vs unknown:** hours on days (and the day before) with zero detections anywhere in the box are `unknown` (72 hours), with null values, not 0. The satellite switch on 3 November is a feature.
- **Time:** stored and joined in UTC; IST is used for calendar features and display. `available_at` is recorded per source (ERA5 ≈ +5 days; archived CAMS as reanalysis), so operational experiments can exclude what wouldn't have been known yet.

---

## 5. Reconciliation: research dataset vs registry

**Research dataset:** `Kanpur_Research_Data_Aug-Nov_2026.xlsx` (source of the file not recorded here; to be confirmed by you). It has five sheets:
- sensor metadata: 185 sensors listed, 120 with readings;
- 222,985 hourly PM2.5 rows;
- 7 AWS weather stations;
- 33,635 wind rows;
- 328 confirmed event periods.

| Check | Result |
|---|---|
| Time base | Research hours are **IST clock hours** (00:00 IST = 18:30 UTC). Registry hours are **UTC hours**. The two hourly series are offset by **30 minutes**. The best alignment is registry UTC hour h ↔ research IST hour starting at h+30 min: **r 0.988**, 62% identical (±0.05), 87% within 10%, median difference 0.0. The other alignment gives r 0.941. |
| Values | Research values are hourly means of several samples (54% fractional). The registry holds a single sample per hour for Airveda and Aurassure (`prov.samples` = 1). After alignment: Airveda r 0.971 (90% identical), Aurassure r 0.989 (41% identical), CAAQMS r 0.968, Atmos r 0.761. |
| Sensors | All 115 registry sensors are in the research set, with identical coordinates (114 within 1e-4°). The research set has **5 more sensors** (2,123 rows): `1203260082`, `1203260122`, `1204260013`, `5IBEQ5HV`, `ZNHFRNY3`. |
| Coverage | Both: 147,400 sensor-hours. **Research only: 75,585** (Airveda 43,084; Aurassure 30,058; the 5 extra sensors 2,123; Atmos 227; CPCB 93). **Registry only: 6,836** (Aurassure 5,488; Airveda 920; CPCB 401; Atmos 27). |
| Airveda | Research has Airveda **through November** (Aug 23,402; Sep 25,562; Oct 32,892; **Nov 30,204**). The registry has none after 26 October. |
| CPCB | Registry from 7 Oct 11:00 UTC; research from 11 Oct. |
| Empty days | Research: 6–8 August. Registry: 5–10 August plus 1–2 and 15 October and parts of 16–17 November. |
| QA | Research metadata marks 84.1% of readings QA/QC-accepted (method not stated). Basic QA here passes 92.5%. |
| Labels | **4,118 hourly readings flagged "Event Confirmed"** and 328 event periods (median 5 sensors, max 71). These are valuable as labels for assurance and diagnosis, once their definition is known. |
| Wind | 7 AWS stations (IDs 20011–20075). This explains the "assigned" wind in iDSS readings. |

**Actions**
1. Diagnose the registry gap through the driver (§1d). The iDSS probe timed out today.
2. Ask who produced the research file, how "Event Confirmed" and "QA/QC Accepted" are defined, and whether its sub-hourly samples can be obtained through iDSS (data request R3).
3. Until resolved, research that needs November Airveda uses the research file as a **separate, labelled source**. It is not imported into the registry.

---

## 6. Regional pollution (CPCB, CAMS, ERA5, fires)

**Monthly means (µg/m³)**

| Month | CPCB (3) | CAMS | Airveda med. | Aurassure med. | All low-cost | ERA5 BLH (m) | Fire index |
|---|---|---|---|---|---|---|---|
| Aug | — | 29 | 37 | 33 | 35 | 388 | 2 |
| Sep | — | 25 | 34 | 29 | 34 | 488 | 7 |
| Oct | 52 | 52 | 68 | 89 | 80 | 449 | 87 |
| Nov | **76** | 105 | (missing) | **281** | 244 | 362 | 676 |

- **Agreement with CPCB (hourly, Oct–Nov):**
  - CAMS: r 0.54, median ratio 1.25, MAE 32;
  - Airveda (network median): r 0.84, ×1.49;
  - Aurassure: r 0.65, **×2.63**, MAE 129;
  - all low-cost: r 0.56, ×2.23.

  Daily means: CAMS r 0.61; low-cost r 0.62.
- **CAMS vs low-cost:** r 0.81 (hourly), with low-cost at 1.5× CAMS. The shared regional signal is real, but its level depends on the instrument.
- **Mixing height:**
  - log PM falls with log BLH (low-cost −0.35, r −0.43; CPCB −0.25, r −0.54; CAMS −0.29);
  - the effect is strongest at night (−0.87) and in the evening (−0.77), weakest in the afternoon (−0.11), as expected for accumulation under a shallow layer.
- **Fire, after meteorology** (daily, 116 days with known fire status; response = log citywide low-cost median):

  | Model | R² |
  |---|---|
  | Meteorology (log BLH, T, RH, wind) + trend | 0.785 |
  | + fire | 0.794 |
  | + upwind fire | 0.796 |
  | + CAMS (instead of fire) | 0.848 |
  | + CAMS + upwind fire | 0.850 |

  **Fire adds little once meteorology and the regional background are included.** But fire, falling mixing height and season all rise together in one burning season, so this is association with low power, not evidence that fires don't matter. It needs other years or seasons, and lagged transport terms from ERA5 wind.
- **Excluding one network:**
  - removing Aurassure moves the hourly citywide baseline by a median 0% but **p90 64%**;
  - removing Airveda: p90 37%;
  - removing Atmos: 2%.

  The regional baseline is network-dependent at exactly the times it matters (high-pollution hours). The regional term should be anchored to CPCB and CAMS, with each network's offset modelled, not taken from a pooled low-cost median.

---

## 7. Co-location and sensor response

**Co-location site** (6 sensors at 26.51575 N, 80.23409 E; Ward 27; 1.7 km from CPCB NSI Kalyanpur). The coordinates are identical to 5 decimal places. **Physical co-location, mounting and inlet height are unverified** and need a site visit or the installation records (request R5).

| Measure | Airveda (3) | Aurassure (3) |
|---|---|---|
| Hours with all of them reporting | 209 | 890 |
| Precision within the network (median CV across units) | **9.7%** | **22.8%** |
| Pairwise r within the network | 0.979 | 0.997 |

The Aurassure units track each other closely in time but with sizeable level offsets. Calibrating each sensor matters more for Aurassure.

**Between networks (Aurassure/Airveda, 187 hours, r 0.96): median ratio 1.27**, depending on:

| Driver | Bins | Ratio |
|---|---|---|
| Concentration (quartiles) | 32–57 / 57–102 / 102–136 / 136–228 | 1.06 / 1.20 / 1.44 / 1.42 |
| ERA5 RH | ≤60 / 60–75 / 75–90 / >90 % | 1.11 / 1.23 / 1.39 / 1.46 |
| ERA5 T2m | 20–25 / 25–30 / 30–40 °C | 1.42 / 1.22 / 1.11 |
| Week | 18 Oct / 25 Oct / 1 Nov | 1.23 / 1.36 / 1.39 |

Concentration, humidity and temperature are confounded: cooler, more humid nights are also more polluted. Separating them needs the longer November record (registry gap) and the vendors' RH correction details (request R4).

**Reference pair, Airveda `1203260031` with CPCB FTI Kidwai Nagar (16 m apart, 255 hours, 7–26 Oct)**
- Median ratio **2.42**, r 0.745.
- Ratio by RH band: 2.21 / 2.35 / 2.40 / **3.08** (>90%).
- At low concentrations (8–21 µg/m³) the ratio is 3.74, which points to an additive offset as well as a gain.
- Fits:
  - linear: sensor = 25.2 + 1.79 × CPCB (R² 0.56);
  - with a humidity-growth term [1/(1−RH)]: **R² 0.74**.

This is the clearest calibration opportunity. It needs November data, physical confirmation, and a time-split test (fit on one period, test on another) before any correction is used.

**By network, within 3 km of a CPCB station** (sensor-level median ratio to CPCB):

| Network | Sensors | Median ratio | p10–p90 | Median r |
|---|---|---|---|---|
| Airveda | 7 | 1.49 | 1.09–2.02 | 0.75 |
| Aurassure | 9 | **3.01** | 2.02–3.84 | 0.63 |

Over 1–3 km these ratios mix sensor response with real spatial differences. Only the 16 m pair is close to a clean response measurement.

---

## 8. Baseline model comparison (common populations; coverage separate)

The models are configurations, not trained ML models (except m6/m7's single learned ratio or line). Neighbourhood features use **leave-location-out**. Each task has its own periods, because CPCB starts on 7 October and Airveda is missing from November in the registry.

**Models**
- m0: CAMS raw.
- m7: CAMS calibrated linearly to the task's truth over its training period.
- m1: static 3 km neighbourhood mean.
- m2: citywide median.
- m3: fixed-cohort median (sensors present ≥ 60% of hours).
- m4: IDW.
- m5: regional + neighbourhood: cohort median + (IDW − city median).
- m6: each sensor's learnt ratio to the cohort (training period) × cohort.

**T1: agreement with low-cost sensors (network consistency, not accuracy).** Trained August–September, evaluated **November**. 20,528 evaluation rows; **common population 8,790**.

| Model | Coverage | MAE | RMSE | Bias |
|---|---|---|---|---|
| m0 CAMS raw | 1.00 | 174.2 | 218.9 | −167.9 |
| m7 CAMS calibrated | 1.00 | 191.5 | 237.9 | −187.9 |
| m1 static 3 km | 0.54 | 86.9 | 132.4 | +6.6 |
| m2 city median | 0.99 | 74.0 | 110.1 | 0.0 |
| m3 fixed cohort | 0.99 | 74.2 | 110.2 | −4.1 |
| m4 IDW | 0.99 | 79.9 | 117.3 | +3.5 |
| m5 regional + nbr | 0.99 | 79.7 | 117.5 | −0.6 |
| **m6 sensor ratio × cohort** | 0.88 | **60.5** | **89.4** | −10.9 |

The same task evaluated on **October** (Airveda present; common population 26,245): m2 23.4, m6 24.4, m4 25.4, m3 25.4, m1 30.5, CAMS 41.2.

The November errors are three times October's because November pollution is higher, and the November population is Aurassure only (Airveda missing).

**T2: accuracy against CPCB (reference truth).** Calibrated 7–31 October, evaluated November. 1,996 evaluation rows; **common population 1,470**.

| Model | Coverage | MAE | RMSE | Bias |
|---|---|---|---|---|
| m0 CAMS raw | 1.00 | 47.9 | 66.0 | +32.5 |
| **m7 CAMS calibrated** | 1.00 | **38.6** | **55.7** | +19.3 |
| m1 static 3 km | 0.81 | 167.0 | 206.2 | +152.2 |
| m2 city median | 0.97 | 205.8 | 230.5 | +205.1 |
| m3 fixed cohort | 0.75 | 201.5 | 226.3 | +200.8 |
| m4 IDW | 0.97 | 191.0 | 216.2 | +190.4 |
| m5 regional + nbr | 0.75 | 186.7 | 212.0 | +186.1 |
| m6 sensor ratio × cohort | 0.75 | 74.0 | 88.9 | +67.8 |

**Reading the two tables together:**
- Every low-cost-derived model that "agrees" well with the network is **150–205 µg/m³ too high** against reference instruments in November.
- A model that only re-scales to reference (m6) recovers most of that, but the ratio drifts between October and November (bias +68).
- For physical PM2.5, the regional term should come from CPCB and CAMS, with the low-cost network used **for spatial structure after per-sensor response correction**. That is the next experiment (Stage 1b: models 6–9 and ablations).

**Error by regime (T1, MAE, common population):**
- m2 grows from 17 (<60 µg/m³) to 101 (>250).
- m6 grows from 14 to 79.

Errors are roughly proportional to the level, so relative metrics and intervals on a log scale are planned.

---

## 9. Measured resources; storage retention and capacity

**Measured (MacBook, offline, four months)**

| Step | Time | Peak memory |
|---|---|---|
| Load + QA screening (154k readings) | 1.1 s | |
| G1 (context + fire exposure, 24.6k fires, 2,928 hours) | 4.6 s | |
| G2 neighbourhood features (4 policies, exact medians) | 27.7 s | |
| G3 res 8 (3.46M rows) | 3.4 s | |
| **Whole build** | **37 s** | **1.4 GB** |
| Analyses (regional, co-location, 3 baseline tasks) | ~11 s | 1.0 GB |

- **Output:** 50 MB of Parquet for four months, about 150 MB per year.
- **G3 at res 9 for the whole AOI** would be about 7× res 8 (25.7M rows, about 230 MB per four months). Produce it only for selected hours.
- **Export from staging:** an id-range index scan per type. One week of readings took 0.2 s on the database; the full export of all five types completed in one short session (not separately timed). The 7.9 MB of gzip is dominated by network transfer.

**Staging capacity, now:**
- Disk 120 GB, **13 GB free (90%)** after the clean-up (PQ-546/547).
- `registry_version` holds 59 GB of table plus 10 GB of indexes, for about 13 GB of live tuples. **About 45 GB is reusable free space inside the table**, left by the November deletions. Postgres reuses it for new rows, so registry growth fills that space first. The disk only grows once it is used up.
- **Still growing:** Janaagraha's hourly interpolation keeps a live `air.quality` record per cell per hour, now about **4M rows (~3 GB)**. It is the largest single item and continues to grow. To be addressed through the new `air.quality` 0.2 retention policy below, with Janaagraha's approval.

**Proposed retention and compaction policy (for approval; no deletion of history without it)**

| Output | Where | Kept live | History |
|---|---|---|---|
| Source observations (`air.sensor_reading`, `cell.*` series, `signal.fire`) | Registry | All | All (authoritative) |
| Operational grid estimates (`air.quality` 0.2) | Registry, **latest 48 h only** | 48 h | Hourly grids compacted daily into one Parquet per day (filestore) + one index record |
| Feature datasets (G1–G3) | Filestore Parquet + `intelligence.dataset` | Per experiment | Immutable; 12 months, then archived off-server unless referenced by a model |
| Sensor assessments | Registry, only when a detector fires | All | Weekly roll-up file |
| Sensor profiles | Registry, one per sensor | Latest | Monthly snapshot file |
| Experiments, models | Registry (index) + filestore (artefacts) | All champions; challengers 90 days | Reproducible from dataset hashes |
| Diagnoses, recommendations, field reports, effectiveness | Registry | All | All (decision record) |

**Capacity needed before substantial staging deployment (Stage 3):**
- Air Intelligence in Kanpur needs about 1–2 GB per year (blobs plus about 10k registry records a month).
- The platform also needs headroom: compaction needs about 20 GB free, and 25% free is a sensible floor.
- **Recommendation:** add a separate 100 GB volume for the database and filestore (or grow the root volume to 250 GB). Then schedule the registry compaction in a downtime window.
- Both are owner decisions. **Not done.**

---

## What I need from you at this gate

1. **Stage 0 (§1):** approve execution by each administrator:
   - kanpur-admin for retractions and uninstalls;
   - the New Delhi administrator for the four schedules.
2. **Registry gap (§1d):** approve diagnosing it, then re-backfilling 19 October – 30 November through `kanpur-idss`.
3. **Research file:** confirm who produced it and the definitions of "Event Confirmed" and "QA/QC Accepted".
4. **Manifest and record types (§2):** approve the canonical manifest proposal, and submitting the record-type manifests to the domain owners.
5. **Model Lab (`09-model-lab-proposal.md`):** approve its stages S0–S2 as the next build.
6. **Storage (§9):** the retention policy, and adding capacity before Stage 3.
7. **Data requests (`data-requests.md`):** who sends them, and from whom.
