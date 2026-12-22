# Proposed component contract: `air-diagnosis` 0.2 (roadmap item 10)

**Status:** proposal for review. Nothing is filed, registered or deployed.

**What exists already:**
- The record type `air.diagnosis` 0.1.0 is in `platform-spec/.../manifests/air-intelligence-0.2.json`.
- The example records in `experiments/contract_example_records.json` were built from the real E2 labels and **validate against 0.1.0 as it is now** (5 of 5).
- They use the mapping in §4. Proposed schema changes are in §6. They are optional, and filing them is the domain owner's decision.

## 1. Purpose

For a city, sensor or episode window, report which **evidence categories** fit the observed pollution, with what strength, what speaks for and against each, and what data is missing. The component:
- never outputs a source share or a causal attribution;
- keeps "unknown" as a candidate in every record;
- is generic: the categories, thresholds and coefficients are configuration, not Kanpur code (see the memory note on generic platform apps and network mechanisms).

## 2. Inputs

| Input | Record type / source | Use | Availability |
|---|---|---|---|
| Low-cost hourly PM2.5 / PM10, sensor RH, QA flags | `air.sensor_reading` (QA'd, per network) | city level per network; sensor excess; artefact evidence | near-real-time |
| Reference PM2.5 | `air.sensor_reading` with `reference_grade` (CPCB), compared at label *t+1* | network-measurement test; reference city signal | near-real-time |
| Regional PM2.5 | `cell.cams` | regional evidence (adjusted for its own ventilation response) | ~same day |
| Mixing height, T, RH | `cell.boundary_layer` (ERA5) | ventilation | **~5 days late**, so the diagnosis is retrospective until a measured or forecast mixing height exists |
| Wind from / speed | iDSS assigned wind (today); IMD measured (when requested data arrives) | ventilation; wind-sector evidence | near-real-time; **interpolated, not measured** |
| Fire | `signal.fire` (FIRMS ring × lag, upwind index) | fire qualifier | ~3 h |
| Sensor registry | network, location, `location_key`, co-location group | neighbours, twins | static, versioned |
| Sensor-health outputs | C6 / Gate 5 detectors (drift, gain change, frozen, clipping, delay) | **should feed** the artefact evidence (S4 used simple built-in checks only) | daily |
| Frozen configuration | `s4_config.json` params + frozen coefficients (e2 `frozen_coefficients`) + rules version | all rules | versioned with the component |

**Fixed conventions:**
- IST is never re-binned to UTC.
- Atmos is excluded until its timestamp offset is resolved.
- iDSS QA/QC and Event labels are not used as evidence.

## 3. Processing (evidence-rules 0.2-b; `experiments/s4lib.py`)

1. **City level, per hour.** Work in log anomalies against a trailing 14-day same-hour median (causal).
   - **Elevated** when the low-cost city anomaly (mean of the per-network anomalies) is at least 0.25.
   - **Regional:** the CAMS anomaly, adjusted for ventilation, is at least 0.2, and the background (P10) rose.
   - **Accumulation:** the ventilation anomaly is at most −0.3.
   - **Strengths** come from the explained fraction, using the empirical coefficients (central) and the upper responses (ventilation 0.7, CAMS 1.0).
   - **Unexplained:** the residual after the upper responses is at least 0.25, and the rise is broad.
   - **Network measurement:** low-cost vs CPCB, or one vendor vs the other, disagree by at least 0.3, **and** the reference does not confirm the elevation. Otherwise the disagreement is recorded as an amplitude-mismatch qualifier.
2. **Sensor level, per hour.** The excess is the sensor's log residual against its network median, minus its own trailing 14-day median. It is diagnosed when the excess is at least 0.35.
   - **Artefact evidence:**
     - repeated values;
     - co-located twins flat;
     - QA suspect;
     - PM2.5 > PM10;
     - a humidity-response sensor at RH ≥ 90;
     - a step (high duty without added variance);
     - a spike or isolated hour.
   - **Neighbourhood:** at least 2 neighbours within 3 km are elevated (≥ 50% share or ≥ 40% of neighbours). A cross-vendor match makes it strong.
   - **Local:** no neighbour is elevated. A wind-sector CPF ratio of at least 1.5 makes it strong.
   - **Unknown:** otherwise, including when there are fewer than 2 neighbours.
3. **Aggregation to records.**
   - The city subject uses **episode windows** (contiguous elevated hours) and, optionally, the calendar day in IST. A calendar day can hide an episode: the 8 Nov day record is led by the 3 Nov measurement step, while the 19:00–03:00 episode record shows accumulation plus city-scale unexplained.
   - The sensor subject uses sensor-day episodes.
   - The sensor-period subject uses a 14-day window for persistent offsets.
   - A day or episode strength is the strength reached in at least 25% of its elevated or diagnosed hours.
4. **Provenance.** Every record carries the component version, rules version, code hash, input file or record ids with sha256, config id and frozen coefficients.

## 4. Output: `air.diagnosis` record (0.1.0-compatible mapping)

**Top-level fields.** These are fixed by `additionalProperties: false`:

| Field | Value |
|---|---|
| `id` | `ds:<tenant>:air/diagnosis/<subject-kind>-<ref>-<window>` |
| `schema` | `air.diagnosis` |
| `tenant` | the tenant |
| `subject` | `{kind: city\|sensor\|cell\|ward, ref}` |
| `window_start`, `window_end` | UTC ISO times of the IST day or episode |
| `hypotheses` | see the mapping table |
| `method_version` | `evidence-rules 0.2-b` |
| `evidence_class` | `inferred` |
| `observed_at` | when the record was produced |
| `prov` | as in §3 step 4 |

Hypothesis items allow extra properties, so the component adds `scale`, `subcategory` and `qualifier_of` there.

**Category mapping:**

| S4 category | `hypotheses[].category` (0.1.0 enum) | extra fields |
|---|---|---|
| regional transport | `regional_transport` | `scale: regional` |
| accumulation / poor dispersion | `meteorological_accumulation` | `scale: city` |
| fire smoke (qualifier) | `fire` | `qualifier_of: regional_transport` |
| city-scale unexplained | `unknown` | `subcategory: city_scale_unexplained`, `scale: city` |
| network measurement | `sensor_artefact` | `scale: network` |
| sensor measurement | `sensor_artefact` | `scale: instrument` |
| neighbourhood-scale emission | `unknown` | `subcategory: neighbourhood_emission`, `scale: neighbourhood` |
| highly local source | `unknown` | `subcategory: local_source`, `scale: local` |
| unknown | `unknown` | `scale: unresolved` |

- `strength` is one of strong, moderate, weak or not_supported.
- `supporting` and `contradicting` are lists of `{evidence, value, unit}`, for example `cams_anomaly_ventilation_adjusted_max`, `ventilation_anomaly_min`, `hours_not_seen_by_neighbours`, `colocated_siblings_not_elevated`.
- `evidence_gaps` lists the missing data, as strings.
- `traffic`, `industry`, `construction_or_road_dust` and `waste_burning` are **not emitted** while no activity data exist. They appear only in `evidence_gaps` of the `unknown` hypothesis.

## 5. Quality gates (proposed, from E2/E3)

**Strength caps from fresh-seed injection recovery.** The cap depends on the recovery rate:
- below 0.5: the category is shown at most as "moderate", with a "low recall" note;
- below 0.3: shown at most as "weak".

| Category | Fresh-seed recovery | Cap |
|---|---|---|
| Regional (CAMS sees it) | 0.88 | none |
| Accumulation, empirical | 0.72 / 0.52 | none |
| Accumulation, stronger response | 0.72 | none |
| Accumulation, box-model | 0.28 | weak |
| Local plume | 0.68 | none |
| Neighbourhood plume | 0.40 | moderate |
| Gain-step fault | 0.40 (0.60 lenient) | moderate |
| Frozen | 0.78 | none |
| Humidity artefact | 0.56 | none |
| Co-located device fault | 0.80 | none |
| Spikes | 0.12 strict, 0.96 lenient | **must stay "unknown"** |

**Other gates:**
- **Neighbour radius.** The neighbourhood/local split is radius-sensitive (κ 0.33 at 2 km, 0.56 at 4 km). The radius is configuration and is shown in the evidence panel.
- **Hourly city labels shift with ±1 h context alignment** (κ about 0.7). Publish city labels per episode or day (κ 0.80–0.84), not per hour.
- **Regression test.** The E3 injection suite (12 types, fixed seed) runs on every change of rules or config. Recovery must not drop by more than 0.1 on any type without a recorded decision.
- **Expert review set.** Before any prospective use, a stratified sample (60 city-days, 60 sensor-days) is reviewed blind. This is the "expert review set (to build)" in the roadmap.

## 6. Proposed `air.diagnosis` 0.2.0 schema changes (not filed)

1. Add `neighbourhood_emission`, `local_source` and `city_scale_unexplained` to the `category` enum. These are scale-defined categories with the source type unknown, so they no longer have to hide inside `unknown`.
2. Add optional hypothesis fields:
   - `scale`: regional, city, neighbourhood, local, instrument, network or unresolved;
   - `qualifier_of`;
   - `stability`: the share of sensitivity variants that keep the label;
   - `recall_note`: from the injection suite.
3. Add an optional top-level `window_kind`: day, episode or period.
4. Keep the source-type categories in the enum, but document that they need activity evidence (§7 of findings) and are otherwise only listed in `evidence_gaps`.

## 7. UI (evidence panel, phone-ready)

For each record, the panel shows:
- the ranked hypotheses with their strength;
- the for and against values in plain words;
- the evidence gaps;
- the window;
- the rules version;
- a link to the inputs.

It always shows that **wind is interpolated** and that **ERA5 is retrospective**. Approvals or expert reviews go through the existing service workflow, then a case, then the Task Inbox, never a parallel page.
