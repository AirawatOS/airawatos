# ADR-0191 — Air Intelligence decision levels: where, why, what next, what to do, and did it work

**Status:** Proposed. The owner approved this direction on 2027-01-02 ("lets use this to evolve Air Intelligence"). Level 3 (the first forecast engine) is being built now in the development organisation. Levels 4 and 5 wait for the owner decisions at the end.
**Date:** 2027-01-02
**Related:**
- ADR-0029: the decision spine. AI recommends, a person decides.
- ADR-0070: uncertainty and the publishability gate.
- ADR-0071 and ADR-0072: from recommendation to funded project; programme funding.
- ADR-0073: the PM2.5 model on the H3 baseline.
- ADR-0157: the city loop.
- ADR-0163: each organisation keeps its own copy.
- ADR-0164 §6: every domain has an owner.
- ADR-0178: self-service data onboarding (the Data Import app).
- Monorepo plan `docs/plans/air-intelligence-s4-s5-chain.md`: the S4 → S5 chain from evidence to verified action, development tenant only.

## Why

Air Intelligence has grown one engine at a time: calibrated sensors, maps, hotspots, diagnosis and likely sources. An officer's question is simpler: *where is it bad, why, what happens next, what should we do, and did it work?* This ADR names those five questions as **levels**. It maps what exists against them and proposes the few record types still missing.

Every example uses Kanpur, with the data the development organisation `airawatdeveloper` already holds (the `kanpur-dev` / `kanpur-idss` settings used by the other air engines). Nothing in the design is specific to one city: areas, agencies, roles, sensors and funding programmes are data and configuration.

## The five levels

| Level | Question | What it means here |
|---|---|---|
| 1 Descriptive | Where and when is it bad? | Calibrated readings, hourly observed maps and persistent hotspots, each with its uncertainty. |
| 2 Diagnostic | Which sources are likely? | **Attribution**: evidence categories (regional, accumulation, fire, local) and ranked candidate sources near a hotspot, from wind, time of day, size, neighbours and mapped features. Never a confirmed source, never a share. |
| 3 Predictive | What happens in the next 24–72 h? | A forecast per sensor and per map cell, corrected for local bias, with an uncertainty band. It is scored against simple baselines before anyone relies on it. |
| 4 Prescriptive | What should we do, and what did it buy? | A register of interventions with cost. A weather-normalised before/after effect measured against control sensors. The result is **improvement per rupee**, shown with its confidence. |
| 5 Operational | Who does it, by when, and was it done? | Confirmed hotspot → case → the responsible agency's role in the Task Inbox, with a due date → evidence → effect measured. A fund tracker shows received, allocated and spent per intervention. |

### Level 2 is attribution, not chemical source apportionment

Regulatory **source apportionment** is a different method. It uses receptor models (PMF, CMB), chemical speciation of filter samples, supersites and emission inventories. For Kanpur this work is done by institutions such as IIT Kanpur and the ARAI / IIT Delhi / TERI / IITM consortium. It answers "what share of PM2.5 comes from each sector, city-wide".

We do **not** do that, and we never show source shares. Level 2 is low-cost, continuous and local. It says which *nearby* candidates fit the evidence, so that someone can inspect them. The two approaches complement each other:
- An apportionment study can set which source kinds a city configures.
- Our attribution can point field teams at specific places between studies.

## What exists and what does not

| Level | Exists (development organisation unless stated) | In flight (other work; not touched here) | Missing |
|---|---|---|---|
| 1 | `calibration-eligibility` and `sensor-calibration` (frozen P1 rules) · `cams-regional` (CAMS regional background) · `era5-pblh` (boundary-layer height) · `air-interpolation` → `air.quality` (hourly observed maps) · `air-persistent-hotspots` → `air.persistent_hotspot` | — | — |
| 2 | `air-diagnosis` → `air.diagnosis` (evidence categories, shadow) · `air-likely-sources` → `air.source_candidates` (uses `geo.osm_feature` from `osm-features`) | `air-wind-source` (wind-direction attribution) | — |
| 3 | ADR-0073 designed a PM2.5 nowcast/forecast, but no forecast is stored today. `cams-regional` 0.3.0 keeps **observed/analysis hours only**: its series skips future hours, and its latest-hour fetch keeps one hour. So CAMS forecast lead times are not stored. | `air-forecast` 0.1.0 (this ADR's first build, monorepo PR) | `air.forecast` record type; a CAMS forecast driver |
| 4 | `intervention-effect`: generic matched-control difference-in-differences, with a plan registered before approval and a minimum detectable effect. It writes `intelligence.effectiveness`. Experimental, not installed. · The `air.intervention` **case workflow** (propose → approve → implemented → assessed). | S5 chain (#141); field verification (#195, #196) | An **intervention register** with cost, agency and area. Weather normalisation in the effect. Improvement per rupee. |
| 5 | Service workflow → case → Task Inbox (lifecycle-engine). `decision-router` holds back drafts. `air-intervention-recommender` writes draft `governance.recommendation`s. `fund-flow-engine` / `finance.fund_flow` track stages over the double-entry ledger. | Sealed documents (#142) | Due dates per responsible-agency role. Fund tracker records per intervention (received / allocated / spent). |

## Decision

### 1. Level 3 — forecasts

- **`air-forecast` engine.** A generic engine forecasts per sensor and per map cell for lead times up to 72 h.
- **Method 0.1.0 (explainable first).**
  - The sensor's own calibrated history gives an hour-of-day profile.
  - The current anomaly decays with lead time.
  - The band comes from empirical quantiles of past errors at each lead time and hour of day, learned over a rolling window.
  - When CAMS forecasts are present, they are added as a predictor and corrected for local bias in the same lead- and hour-aware way. Otherwise the engine uses ERA5-based features only.
  - Two bias corrections are offered: the rolling linear/quantile correction and a Kalman-filter correction (see "Sensor fusion"). The default is whichever scores better in the backtest.
- **Honest evaluation.** Every method version is scored against two baselines:
  - persistence ("tomorrow = today");
  - raw CAMS, where available.
  
  Scores are per lead time, through the Model Lab / `model-eval` interface where it fits. A method is only called "skilful" at the lead times where it beats both baselines.
- **CAMS forecast lead times.** These need a **separate generic driver**, proposed name `cams-forecast`. It writes each issued CAMS forecast with its issue time and lead times (`cell.cams_forecast`). We do not release a new `cams-regional` version, because P1 freezes `cams-regional`, `kanpur-idss` and `firms-fire` for anything that affects kmc.
- **Where it shows.** Forecasts appear only in the development organisation, labelled experimental (Air Explorer "Next 3 days"), until the owner decides otherwise.

### 2. Level 4 — interventions and their effect

- **`air.intervention`: the register.** One record per intervention. It is linked to its `air.intervention` case, which stays the approval path. It holds what, where, who, when and cost.
- **Effect: reuse `intelligence.effectiveness`, do not duplicate it.** Extend it (0.2 → 0.3) with:
  - weather normalisation: the meteorology-adjusted series, the method, and the variables used;
  - the control sensors;
  - cost and improvement per rupee, as a band.
  
  The work stays in the generic `intervention-effect` engine. A separate `air.intervention_effect` record type is the fallback if the owner prefers an air-specific type (decision 3).
- **Never overstate a result.** A reduction smaller than the minimum detectable effect is reported as "not detectable with these sensors". It is never reported as "no effect" or "worked". With the present Kanpur network, only reductions of about 25–30 % can be detected (Gate 8 (e)).

### 3. Level 5 — operations and funds

- **Routing.** A confirmed hotspot (after field verification) opens a case. The case routes to the **responsible agency's role**, not to a named person. Which agency owns which source kind in which area is configuration. Example: road dust on a ward's roads goes to the public-works role; waste burning goes to the sanitation role.
- **Due date.** The service workflow's step configuration sets the due date. The Task Inbox shows it, and overdue steps escalate through the existing workflow. No new app and no per-city code.
- **Fund tracker.** `finance.programme_allocation` records state, per programme, instalment and intervention, what was **received, allocated and spent**.
  - They are **imported via the Data Import app** from the organisation's own sheets or statements.
  - Nothing is scraped from any portal.
  - They are linked to `air.intervention`, so improvement per rupee uses recorded spend.
  - `finance.fund_flow` remains the ledger-bound stage tracker. The allocation record is the light, importable view for organisations without a full ledger.

### Sensor fusion

How model output and sensors are combined, in order of readiness:

- **Level 3, now: Kalman-filter forecast correction.** Classic adaptive Kalman-filter post-processing of model forecasts.
  - The state is the bias (optionally bias + slope) per sensor or cell and per lead-time group.
  - It is updated daily from the error between the forecast and the calibrated observation.
  - Process and observation noise are settings.
  - The filter's variance feeds the uncertainty band.
  - `air-forecast` 0.1.0 compares it against persistence, raw CAMS and the rolling linear/quantile correction, and picks its default by backtest skill. The numbers are in the airawat-stack PR.
- **Dynamic sensor calibration: shadow only during P1.** A Kalman-tracked drift model for sensor calibration. Calibration is frozen for P1, so it runs beside the frozen calibration and changes nothing. Switching to it is a decision after P1, by the owner.
- **Later: model-plus-sensor data assimilation for maps.** Optimal interpolation or an ensemble Kalman filter. This is a later step.
- **Research only, not planned work:** EKF/UKF, particle filters (source localisation), factor graphs and learned estimators. These are Model Lab benchmarks.

### 4. Generic platform rules (unchanged)

- Approvals go through service workflow → case → Task Inbox. There is never a parallel approval page.
- Each organisation installs its own copies and upgrades itself (ADR-0163). Development builds stay in the development organisation.
- Record types belong to their domain owner (ADR-0164 §6): `air.*` to the air domain owner, `finance.*` to the finance domain owner, `cell.*` to the cell-layer owner.
- Nothing is officer-facing in Kanpur (kmc) without a separate owner approval.

## Proposed record types (levels 3–5)

| Record type | Owner domain | Key fields | Written by |
|---|---|---|---|
| `air.forecast` 0.1.0 | air | `subject` (sensor or map cell; area from config) · `pollutant` · `issued_at` · `inputs_cut` (the as-of of every input) · `steps[]` {`lead_h`, `valid_at`, `value`, `lower`, `upper`, `band` (e.g. 10–90 %)} · `method`, `method_version` · `skill_ref` (latest evaluation) · `status` (shadow / experimental) · `valid_for_operations` (false) | `air-forecast` |
| `cell.cams_forecast` 0.1.0 | cell layers | `cell` · `issued_at` · `source` (CAMS global via Open-Meteo) · `native_resolution_km` · `steps[]` {`lead_h`, `valid_at`, `pm2_5`, `pm10`, …} | proposed `cams-forecast` driver |
| `air.intervention` 0.1.0 | air | `kind` (from configured kinds, e.g. road-dust suppression, waste-burning control, construction enforcement) · `area` (wards, cells or a geometry) · `responsible_role` · `agency` · `start`, `end` · `cost_planned`, `cost_actual` (currency) · `case_ref` · `recommendation_ref` · `target_sensors`, `control_sensors` · `status` | the case's "implemented" step (lifecycle-engine) |
| `intelligence.effectiveness` 0.3.0 (extends 0.2) — or, if the owner prefers, `air.intervention_effect` 0.1.0 | intelligence (or air) | adds `weather_normalisation` {method, variables} · `controls[]` · `effect` {value, lower, upper} · `mde` · `verdict` (reduced / not detectable / increased / inconclusive) · `cost_ref` · `improvement_per_rupee` {value, lower, upper} | `intervention-effect` |
| `finance.programme_allocation` 0.1.0 | finance | `programme` · `instalment` / `period` · `intervention_ref` · `received`, `allocated`, `spent` (currency) · `as_of` · `source_file_ref` (the Data Import upload) | Data Import app |

The manifests go under `operator/legacy-staging/tenant-bootstrap/manifests/`, in the same shape as the other air types. Each domain owner files its own.

## Consequences

- **Officers get one story.** The five levels become the outline of the Air Intelligence solution and of Air Explorer. Each view says which level it answers, and how sure it is.
- **Level 3 can be judged on numbers.** It is built and scored first. Forecasts stay experimental until they beat persistence and raw CAMS at the lead times shown.
- **Levels 4–5 reuse existing parts.** They reuse the existing S5 case workflows, `intervention-effect` and Data Import. The new work is three record types and configuration, not new apps.
- **Attribution and apportionment stay separate.** Each remains what it is, and Air Intelligence never presents attribution as apportionment.

## Owner decisions

1. **Accept the five levels** as the frame for Air Intelligence and Air Explorer.
2. **File `air.forecast` 0.1.0** (air domain) so `air-forecast` can write in the development organisation. Also: is a CAMS forecast driver `cams-forecast` with `cell.cams_forecast` approved as a separate generic driver? It would be development organisation only, with no change to `cams-regional` during P1.
3. **Effect record:** extend `intelligence.effectiveness` to 0.3 (recommended), or add a separate `air.intervention_effect`.
4. **File `air.intervention` 0.1.0** (air domain) as the intervention register linked to the `air.intervention` case. Which intervention kinds and cost fields are required?
5. **File `finance.programme_allocation` 0.1.0** (finance domain owner) as an import-only fund tracker, alongside `finance.fund_flow`.
6. **Routing configuration:** which source kinds map to which responsible-agency roles in Kanpur, and the default due dates per step. This is configuration for the development organisation first.
7. **Skill bar:** the threshold a forecast must meet against persistence and raw CAMS before the "experimental" label can be dropped. Nothing goes to kmc officers without a further, separate approval.
8. **Kalman-tracked drift calibration:** approve running it as a shadow beside the frozen P1 calibration, with any switch decided only after P1.
