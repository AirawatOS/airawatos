# S4 research plan: pollution diagnosis for Kanpur (air-diagnosis 0.2)

**Status:** research only. Nothing has been filed, deployed or committed. Everything ran offline on the immutable v3 snapshot. No server was contacted and nothing was downloaded.
**Builds on:** Gate 4 C7 (the evidence framework: for, against, unknown), C6 and the Gate 5 health work (sensor faults), C2 (regional), C5 (spatial), and roadmap item 10 (`air-diagnosis` 0.2, S4).

## 1. Questions

When concentrations are high, which kind of evidence explains it, and how sure can we be? The diagnosis works at two scales.

| # | Category | Scale | The question |
|---|---|---|---|
| 1 | Regional transport | city | Is the whole city high because the air arriving is already polluted? |
| 2 | Accumulation / poor dispersion | city | Is the city high because pollution is trapped (low mixing height, low wind)? This is a condition, not a source. |
| 3 | Neighbourhood-scale emissions | 1–3 km cluster | Are several nearby sensors high together, beyond the city level? |
| 4 | Highly local source | one sensor (< ~0.5 km) | Is one sensor high while its neighbours are not, in a way that looks like real air? |
| 5 | Measurement problem | sensor or network | Is the apparent high value caused by the instrument, the ingest or the processing? |

Plus two outcomes that must always be allowed: **city-scale unexplained** (the whole city is high, but neither regional nor meteorological evidence accounts for it, e.g. Diwali fireworks) and **unknown**.

**Out of scope:** causal source attribution and numerical source contributions. The outputs are evidence categories with strengths.

## 2. Data (local, read-only)

- **Snapshot:** `aq-snap-v3-airveda-restored-20261220`. Hashes are in `SHA256SUMS` and are recorded in every results file.
- **Period:** 1 Aug – 30 Nov 2026 (2,928 h). December has no CAMS, ERA5 or wind in the snapshot.
- **Sensors:** 82 low-cost sensors inside the AOI (49 Airveda, 33 Aurassure), using QA ok + suspect hours. 3 CPCB stations from 7 Oct.
- **Context:** CAMS PM2.5 (one value per hour for the whole city), ERA5 PBLH (mean of 9 points), iDSS-interpolated wind, and FIRMS FRP by ring × lag plus the upwind index.
- **Roads:** the OSM road export used by C7 is local (`tmp/gate4/c7_diagnosis/kmc_osm_feature.jsonl.gz`, 36,063 segments). C7 has already tested it against persistent excess (no clear association), so S4 does not repeat that. No land use, industry, construction or traffic data exist locally.

**Fixed conventions:**
- Low-cost hour *t* is compared with CPCB label *t+1*.
- IST is never re-binned to UTC.
- Atmos is excluded.
- iDSS QA/QC and Event labels are not used.
- Wind is an interpolation, not a measurement.

**Data facts found here that shape the method:**
1. `atm_ventilation_proxy` is identical to PBLH. Ventilation is therefore computed as PBLH × wind speed.
2. CAMS is a single city value, so there are no upwind/downwind CAMS gradients.
3. The per-sensor wind in `qa_readings` is also iDSS-assigned (flag `wind:assigned_not_measured`), including at CPCB stations. **There is no independent measured wind.** The "wind source" sensitivity therefore uses per-sensor assigned wind and perturbed winds.
4. The median nearest-neighbour distance between low-cost sensors is 1.8 km, and there are about 2.5 neighbours within 2.5 km. Below about 2 km, "neighbourhood" and "local" cannot be resolved.

## 3. Methods (simple first)

All quantities are log anomalies against a **trailing 14-day, same-hour-of-day median**. This is causal and removes the diurnal cycle. Vendor gains are handled by working **within each network** (sensor vs its own network median), which is gain-free for multiplicative errors.

### E1: physical diagnostics (`e1_physical_diagnostics.py`)
1. **Regional/local decomposition:**
   - CPCB vs CAMS;
   - background fraction (P10 / median, per network);
   - whether the background or the urban increment tracks CAMS.
2. **Ventilation normalisation:** the elasticity of the city anomaly to the ventilation anomaly (the box-model expectation is −1), with a day-block bootstrap.
3. **Wind-sector conditional probability (CPF)** for the city anomaly and for each sensor's excess. Tested against a null in which whole days of wind are shuffled.
4. **Upwind–downwind pairs** (885 pairs, 2–10 km apart, ±30° wind cone) and the along-wind gradient of residuals per hour.
5. **Fire ring × lag:** partial correlation of the daily city and CAMS anomalies with FRP anomalies, controlling for ventilation.
6. **Diurnal and weekday structure** of the urban increment, of city/CAMS, and of each sensor's excess (rush-hour signature).
7. **Spatial residual persistence:** autocorrelation and week-to-week rank stability.
8. **Vendor / reference consistency** of the city anomaly.

### E2: evidence rules (`s4lib.diagnose`, `e2_classify.py`)

**City-hour rules.** These apply to elevated hours, where the city anomaly is at least 0.25 log.
- **Regional:** the CAMS anomaly, adjusted for CAMS's own ventilation response, is at least 0.2, and the background (P10) also rose.
- **Accumulation:** the ventilation anomaly is at most −0.3.
- **Fire:** this is a qualifier of regional transport (upwind FRP ≥ P75).
- **City-scale unexplained:** the residual after regional and accumulation is at least 0.25, and the rise is broad (≥ 60% of sensors).
- **Network measurement:** the low-cost and CPCB anomalies, or the two vendors, disagree by at least 0.3 **and** the reference does not confirm the elevation.
- **Strengths** come from the share of the anomaly each category can account for.

**Sensor-hour rules.** These apply where a sensor's excess over its network median, minus its own trailing median, is at least 0.35 log.
- **Artefact evidence:**
  - repeated values;
  - co-located twins do not see it;
  - QA suspect;
  - PM2.5 > PM10;
  - a humidity-response sensor at RH ≥ 90%;
  - a step-like excess;
  - a spike or isolated hour.
- **Neighbourhood:** at least 2 neighbours within 3 km are elevated, and a cross-vendor match makes this strong.
- **Local:** no neighbour is elevated. A CPF wind sector makes this strong.
- **Unknown:** everything else, including the cases with no neighbours.

**Sensor-period rules (persistent offsets).** For each sensor with a persistent offset, the evidence is:
- whether the neighbours share it;
- its diurnal amplitude;
- its wind-sector range;
- an additive vs multiplicative signature;
- its humidity response.

**Two rule versions:**
- **v0.2-a** is the rule set as designed.
- **v0.2-b** was revised once after the first injection round (see §4). It uses upper-bound elasticities for "unexplained", a variance-based step test, a spike test, and a count-based neighbourhood rule.
- v0.2-b was re-evaluated on a **fresh injection seed**, and both versions are reported.

### Considered, then deferred
- Bivariate polar regression (GAM): the wind is one interpolated city value, so the extra resolution is not real.
- Positive matrix factorisation (PMF) or receptor models: no speciation data.
- Machine-learning classifiers: there is no truth set.
- Each becomes justified only with the datasets in §6.

## 4. Evaluation (no ground-truth sources needed)

1. **Internal consistency:**
   - Airveda-only vs Aurassure-only city diagnosis;
   - low-cost vs CPCB as the city signal;
   - co-located twins at the 6-device site as a check on single-sensor excesses.
2. **Stability:**
   - day-block bootstrap (500 resamples) of the category shares;
   - thresholds ×0.75 and ×1.25, all together and one at a time;
   - neighbour radius 2 km and 4 km;
   - baseline window 7 days and 28 days;
   - coefficients fitted on Aug–Sep only;
   - wind: per-sensor assigned, rotated +30°, lagged 3 h, none;
   - alignment: CPCB at lag 0 instead of *t+1*, CPCB ±1 h, and all context ±1 h.
   - Agreement is reported as Cohen's κ, hourly and as the daily majority label.
3. **Synthetic injections** (`e3_injections.py`). There are 12 types, with 25 replicates each, in 28-day slices, and the rules use frozen coefficients. The types are:
   - a regional step, with CAMS seeing it or not;
   - PBLH-driven accumulation at the empirical, 0.7 and box-model (1.0) responses, with CAMS responding or fixed;
   - a wind-gated local plume;
   - an evening neighbourhood plume;
   - gain step, spikes, frozen value, humidity artefact, and a gain step on a co-located device.
   - The metrics are: detected share, recovery (the majority label equals the target), a lenient recovery for faults (artefact or unknown), the baseline label rate on the unmodified slice, and Wilson 90% intervals.
4. **Physically expected patterns:**
   - Diwali night (8 Nov, 19:00–03:00 IST);
   - crop-fire periods (upwind FRP quartiles);
   - the known 3 Nov low-cost response step (C6);
   - the monsoon vs post-monsoon elevated rate;
   - accumulation at night vs by day.

## 5. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| CAMS (~40 km) contains Kanpur's own emissions and responds to the same meteorology | "Regional" is overstated, and regional and accumulation are confounded | CAMS anomaly adjusted for its own ventilation response; labels read as "regional-scale" |
| ERA5 PBLH (31 km) and interpolated wind attenuate the ventilation elasticity (−0.24 vs −1) | Accumulation is under-called | v0.2-b upper-bound elasticities, plus sensitivity |
| Interpolated wind | Wind-sector evidence is weak | Treated only as an upgrade of strength; tested by perturbation |
| Sensor spacing of 1.8 km | Neighbourhood vs local depends on the radius | Radius sensitivity; "unknown" when there are fewer than 2 neighbours |
| The 3 Nov common step and the 22–27 Oct low-cost rise | City episodes may be artefacts | CPCB comparison; network-measurement category |
| Persistent offsets | A local source vs a calibration offset cannot be separated without co-location | Labelled "unknown" unless the structural evidence is clear |
| Tuning the rules on injections | Optimistic recovery | v0.2-b evaluated on a fresh seed; v0.2-a kept |

## 6. Datasets that would materially improve diagnosis

See `findings.md` §7. The list is ranked by expected value and marked against the KMC data-request list.

## 7. Timeline (S4, weeks 6–8)

| Week | Work |
|---|---|
| 6 | E1–E3 done (this folder). Review. Fix the rule version (a or b) and the thresholds before any prospective use. |
| 7 | Build `air-diagnosis` 0.2 from the contract (`component-contract.md`): daily city and sensor-day records, plus an evidence panel in the UI. The expert review set is built from the e2 labels: a stratified sample of 60 city-days and 60 sensor-days. |
| 8 | Prospective shadow run alongside P1. Experts review the sample blind. Repeat the injection set on the prospective window. Decide whether to file an `air.diagnosis` 0.2 schema change. |
