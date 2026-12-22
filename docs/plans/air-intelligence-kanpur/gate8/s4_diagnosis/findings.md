# S4 findings: pollution diagnosis for Kanpur (Aug–Nov 2026)

**In one paragraph.**
- With the data we have, five kinds of explanation can be told apart **sometimes, with known error rates, and never as source percentages**:
  - regional pollution;
  - pollution trapped by poor mixing;
  - a cluster of nearby sensors;
  - a single sensor's surroundings;
  - a measurement problem.
- **City level.** About a third of hours (36%) are "elevated", meaning at least 28% above the recent norm for that hour. Of these:

  | Label | Share | 90% CI |
  |---|---|---|
  | Regional-scale air | 36% | 30–44% |
  | Poor dispersion | 33% | 28–39% |
  | Unexplained, city-wide | 16% | 11–20% |
  | Measurement problem | 9% | 5–13% |
  | Mixed | 6% | 4–7% |

- **Sensor level.** Of the hours when one sensor stands out from its network, 59% cannot be resolved. This is mostly because it has too few neighbours within 3 km. Of the rest: neighbourhood-shared 18%, local 17%, artefact 6%.
- **Injection tests** (planted effects whose answer we know): the rules recover most of them. They are weak on four things:
  - single-sensor calibration steps, which look like a local source;
  - spikes;
  - neighbourhood plumes narrower than the sensor spacing;
  - accumulation stronger than the attenuated ERA5-based estimate.

Everything ran offline on `aq-snap-v3-airveda-restored-20261220` (hashes are in every results file). The method is in `research-plan.md`, the code and outputs are in `experiments/`, and the proposed component is in `component-contract.md`.

## 1. What simple physics shows (E1, `e1_results.json`)

| Diagnostic | Result | What it means |
|---|---|---|
| CPCB vs CAMS (daily, 55 days) | CPCB/CAMS median 0.87 (IQR 0.64–1.02), r(log) 0.79 | Day-to-day city levels are mostly regional-scale. CAMS (~40 km) contains Kanpur's own emissions, so "regional-scale" is not the same as "imported". |
| Does the background (lowest 10% of sensors) track CAMS? | Daily anomaly correlation: background 0.80, city 0.78, urban increment **−0.41** | When CAMS rises, the whole city rises together and the local increment shrinks in relative terms. This is the regional signature. |
| Background fraction (P10/median, gain-free) | Airveda 0.80 (Aug) → 0.58 (Nov); Aurassure 0.71–0.73 | Spatial contrast inside the city grows in November (Airveda). Lower mixing amplifies local differences. |
| Ventilation elasticity | **−0.24** (90% CI −0.30 to −0.17); monthly −0.06 to −0.32 | Far weaker than the box-model −1. This is very likely attenuated by 31 km ERA5 and interpolated wind. The rules therefore also use an upper response of 0.7. |
| Wind sector, city anomaly | P(top quartile): NW 0.34, W 0.27, others 0.08–0.15 | High city days come with NW/W flow (Indo-Gangetic plain, stubble direction), which is also the post-monsoon regime, so it is confounded. |
| Wind sector, each sensor (CPF ratio range) | Median 1.05; day-shuffled null 0.63–0.75; 42/80 sensors have a sector ≥ 1.5 | Real wind-direction structure beyond chance, even with interpolated wind. It cannot locate a source within a few hundred metres. |
| Upwind–downwind pairs (885, 2–10 km) | Downwind − upwind +0.017 log (CI 0.013–0.022); 63% positive; along-wind gradient +0.0022 log/km | A small city plume (~2%). Most of the level arrives with the air mass. |
| Fire ring × lag (daily partial correlation, ventilation controlled) | City: 50–150 km 0–24 h **0.42** (0.25–0.54); 150–400 km 0.34; 0–50 km 0.31; 400–900 km ≈0. CAMS: 50–150 km 0.33, others ≤ 0.19 | A fire association at 50–400 km within a day. The near ring relates more to the city than to CAMS, which points to local burning CAMS misses. Confounded, so association only. |
| Diurnal | Urban increment peak 18:00 IST (0.385 log), low 12:00 (0.245); city/CAMS peaks 06–07 and 18–19 | Morning and evening peaks under a shallow boundary layer: traffic, cooking and burning are plausible, but not identified. |
| Weekday vs Sunday | Increment +0.021 (CI −0.04 to +0.08); city/CAMS −0.01 (CI −0.24 to +0.22) | No detectable weekly cycle (17 Sundays). Traffic cannot be identified this way. |
| Sensor rush-hour signature | Median +0.004; 21% of sensors > 0.05 | Weak and rare (C7's road test also found no clear association). |
| Residual persistence | ACF 0.58 (1 h), 0.26 (24 h), 0.14 (168 h); weekly rank ρ 0.80 (0.59–0.95) | Most spatial contrast is persistent: a local source or a calibration offset, which cannot be separated without co-location. |
| Vendor / reference consistency | Hourly anomaly r: Airveda–Aurassure 0.95, Airveda–CPCB 0.85, Aurassure–CPCB 0.89 | The city signal is consistent across independent networks. |

**Two data facts.**
- `atm_ventilation_proxy` equals PBLH.
- All "per-sensor" winds, including at CPCB stations, are iDSS-assigned. **No measured wind exists in the snapshot.**

## 2. Category evidence tables (E2, rules v0.2-b)

Shares are of elevated city-hours (n = 974) or of diagnosed sensor-hours (n = 11,674; 8.2% of 143,052 sensor-hours with a defined excess). CIs are 90% day-block bootstrap (116 days). "Sensitivity range" is the min–max over 31 variants.

### 2.1 Regional transport (city)

| | |
|---|---|
| **Rule** | City elevated, ventilation-adjusted CAMS anomaly ≥ 0.2, and background anomaly ≥ 0.1. Strength from the explained share (central 0.60, upper 1.0). |
| **Assigned** | **36.4%** (30–44%). Moderate or strong support 49.9%. Sensitivity range 29–47%. |
| **Supporting** | Background–CAMS correlation 0.80. Increment falls when CAMS rises. NW/W high-city CPF. Fire at 50–400 km within a day. |
| **Contradicting** | In 22% of elevated hours CAMS was not raised or the background was flat. High vs low fire: regional support the same (49% vs 48%), background fraction lower (0.66 vs 0.76), the opposite of a uniform smoke blanket, and confounded with November mixing. |
| **Uncertainty** | One 40 km CAMS value that includes Kanpur. Its shared meteorology (elasticity −0.26) is removed only approximately. |
| **Alternatives** | Accumulation that CAMS also feels; CAMS error; a regional plume CAMS misses (→ unexplained). |
| **Injection** | Regional ×1.5 step seen by CAMS: **0.88** (0.74–0.95, fresh seed); v0.2-a 0.56. |

### 2.2 Accumulation / poor dispersion (city; a condition, not a source)

| | |
|---|---|
| **Rule** | Ventilation anomaly ≤ −0.3. Strength from the explained share at elasticity 0.24, or ≥ 60% at the upper elasticity 0.7. |
| **Assigned** | **33.4%** (28–39%). Moderate or strong 49.1%. Sensitivity range 18–35%. Night 37% vs day 25%. |
| **Supporting** | r(city, ventilation anomaly) −0.45; the elasticity CI excludes 0. |
| **Contradicting** | In 32% of elevated hours ventilation was normal or better. |
| **Uncertainty** | Attenuated elasticity. The upper bound is an assumption: 0.5 or 1.0 gives κ 0.89 or 0.91. Without wind speed, κ 0.63. |
| **Alternatives** | Regional transport under stagnation; night-time emissions coinciding with a shallow boundary layer. |
| **Injection** | Empirical response: 0.72 (CAMS fixed) and 0.52 (CAMS responds). Response 0.7: 0.72. Box-model 1.0: **0.28** (reported as unexplained). v0.2-a: 0.04 and 0.00. |

### 2.3 City-scale unexplained

| | |
|---|---|
| **Rule** | The residual after the upper responses is ≥ 0.25, and breadth ≥ 0.6. Mapped to `unknown` / `city_scale_unexplained`. |
| **Assigned** | **15.7%** (11–20%). Range 10–32%; v0.2-a 32%. |
| **Supporting** | Diwali night: CPCB 455 µg/m³ (+1.73); CAMS ≤ +0.2; breadth 0.99. |
| **Contradicting** | Diwali ventilation was −1.5 log. v0.2-b gives accumulation for 19:30–22:30 and unexplained for 23:30–02:30; v0.2-a gave unexplained for 7 of 8 hours. |
| **Uncertainty** | High. It is a residual: it absorbs every error in the other terms. |
| **Alternatives** | City-wide emissions (fireworks, burning, heating); a regional plume CAMS misses; stronger accumulation; a measurement step. |
| **Injection** | CAMS-blind regional step: 0.48 (6 of 25 regional, 4 accumulation). |

### 2.4 Neighbourhood-scale emission (sensor; 1–3 km)

| | |
|---|---|
| **Rule** | Excess ≥ 0.35 log, and ≥ 2 neighbours within 3 km elevated (≥ 50% share or ≥ 40% of neighbours). Strong if the other vendor shares it. |
| **Assigned** | **17.7%** (16–20%); sensor-days 18.0%. Range 2–36%. 74% cross-vendor. |
| **Supporting** | Independent two-vendor agreement. Diwali night 32% neighbourhood vs 10% local. |
| **Contradicting** | Radius-dependent: κ 0.33 at 2 km, 0.56 at 4 km. 53% of unknowns have fewer than 2 neighbours (1.8 km median spacing). |
| **Uncertainty** | High. The scale is set by the network geometry, not by the source. |
| **Alternatives** | A same-vendor ingest artefact (26% are not cross-vendor); a mesoscale gradient. |
| **Injection** | Evening plume σ 1.5 km: **0.40** (0.26–0.56), mostly missed as unknown; v0.2-a 0.28. |

### 2.5 Highly local source (sensor)

| | |
|---|---|
| **Rule** | Excess ≥ 0.35 log, ≥ 2 neighbours with data, none elevated, not a spike or isolated hour. Strong if the current-sector CPF ratio is ≥ 1.5. |
| **Assigned** | **17.2%** (16–19%); sensor-days 13.4%. Range 4–31%; v0.2-a 30%. |
| **Supporting** | CPF ranges above the null. Two co-located Airveda devices show a SW excess. |
| **Contradicting** | Weak and rare rush-hour signatures; no weekday cycle; no road association (C7). |
| **Uncertainty** | High. At the 6-device co-location site, 15% of single-device excess hours were not seen by co-located twins (measurement) and 61% were shared by twins (real air at that spot). |
| **Alternatives** | A gain or humidity artefact; siting; a micro-source. |
| **Injection** | Wind-gated plume at one sensor: **0.68** (0.52–0.81); CPF top sector correct 76%; v0.2-a 0.88. |

### 2.6 Measurement problem (sensor or network)

| | |
|---|---|
| **Rule (sensor)** | Strong: repeated values ≥ 3 h, or co-located twins flat. Moderate: QA suspect, PM2.5 > PM10, humidity-response sensor at RH ≥ 90, or a step (duty ≥ 0.85 over 48 h with no added variance). Spike or isolated hour → unknown. |
| **Rule (network)** | Low-cost vs CPCB (*t+1*) or vendor anomalies differ by ≥ 0.3, and the reference does not confirm the elevation. Otherwise an amplitude-mismatch qualifier. |
| **Assigned** | Sensor 6.0% (5–7%). City 8.9% (5–13%). Amplitude mismatch on 22.7% of elevated hours. |
| **Supporting** | **3 Nov**: low-cost above CPCB by +0.52 log over 3–8 Nov; measurement support in 92% of hours (CPCB also rose, so it is a qualifier). **22–27 Oct**: low-cost +0.4–0.6 with CPCB flat; 51 h labelled network-measurement; coincides with the Airveda feed interruption and API divergence, so send to iDSS with request 1.3. **Diwali**: low-cost rose less than CPCB (+1.13 vs +1.73) and stayed high until about 09:00 while CPCB fell by 03:00. |
| **Persistent offsets** | 10 of 78 sensors ≥ 0.2 log, all unknown. `ehaej1m3` at −1.36 is the known fault from C6/C8. `beqbdbtz` (+0.26, humidity response) and `bpvcuq5w` (+0.24) are unresolved. |
| **Alternatives** | A CPCB-station local event or a CPCB-side change (C6: CPCB/CAMS 1.00 → 0.65 around 3 Nov). |
| **Injection** | Frozen 0.78; co-located device gain 0.80; humidity artefact 0.56; single-sensor gain **0.40** (0.60 lenient; 8 of 25 called local); spikes 0.12 strict, **0.96 lenient**. |

### 2.7 Unknown

Unknown is the primary label for **59%** of diagnosed sensor-hours (57–61%): 53% have fewer than 2 neighbours, 20% are isolated or spike hours, 11% have intermediate sharing. Unknown and mixed is 5.5% of city hours.

## 3. Stability

| Perturbation | City hourly κ | City day κ | Sensor κ |
|---|---|---|---|
| All thresholds ×0.75 / ×1.25 | 0.94 / 0.91 | 0.79 / 0.77 | 0.89 / 0.91 |
| Neighbour radius 2 / 4 km | 1.00 | 1.00 | **0.33 / 0.56** |
| Baseline 7 d / 28 d | **0.57 / 0.71** | 0.69 / 0.70 | 1.00 / 0.92 |
| Coefficients fitted on Aug–Sep only | 0.95 | 0.90 | 1.00 |
| Wind per-sensor assigned / rotated 30° | 1.00 | 1.00 | 0.99 |
| Wind lagged 3 h / no wind | 0.73 / **0.63** | 0.76 / 0.50 | 0.99 |
| CPCB lag 0 or ±1 h | 0.92–0.93 | 0.93–0.95 | 1.00 |
| All context ±1 h | **0.67–0.70** | 0.81–0.84 | 1.00 |
| Rule version a vs b | 0.78 | 0.74 | 0.72 |

Split-network city diagnosis: κ 0.81, elevated-hour Jaccard 0.68. CPCB as the city signal: κ 0.62. Publish city labels per episode or day. The neighbourhood/local split is the least stable part.

## 4. Injections

25 events per type, 28-day slices of real data, frozen coefficients. The table is v0.2-a / v0.2-b fresh seed.

| Planted effect | v0.2-a | v0.2-b fresh |
|---|---|---|
| Regional step, CAMS sees it | 0.56 | 0.88 |
| Regional step, CAMS blind | 0.64 | 0.48 |
| Accumulation, empirical, CAMS fixed | 0.48 | 0.72 |
| Accumulation, empirical, CAMS responds | 0.64 | 0.52 |
| Accumulation, response 0.7 | 0.04 | 0.72 |
| Accumulation, response 1.0 | 0.00 | 0.28 |
| Local plume | 0.88 | 0.68 |
| Neighbourhood plume | 0.28 | 0.40 |
| Gain step (lenient) | 0.12 (0.16) | 0.40 (0.60) |
| Spikes (lenient) | 0.04 (0.72) | 0.12 (0.96) |
| Frozen | 0.67 | 0.78 |
| Humidity artefact | 0.47 | 0.56 |
| Co-located device gain | 0.77 | 0.80 |

- The baseline target-label rate on the same units in unmodified data is 0–17%, so recovery is above chance.
- City injections add 4–30 spurious sensor-hours, out of about 2,900 in the window.
- v0.2-b's seed+2 run is in-sample for the revision; the fresh seed+3 run is the honest estimate.

## 5. Expected patterns

| Expectation | Observed | Verdict |
|---|---|---|
| Diwali night: city-wide, not in CAMS | Unexplained in 4 of 8 hours (b) or 7 of 8 (a), the rest accumulation. Sensor level: 32% neighbourhood, 10% local, 3% artefact. | Consistent (multi-label) |
| Crop-fire periods | Elevated rate 0.49 vs 0.25; fire qualifier 69%; regional support unchanged; background fraction lower | Partly; confounded |
| 3 Nov step | +0.52 log above CPCB, measurement evidence 92% | Consistent |
| Season | Elevated rate Aug 0.27, Sep 0.27, Oct 0.48, Nov 0.41 | Consistent |
| Accumulation more at night | 37% vs 25% | Consistent |
| Known faulty sensor `ehaej1m3` | Largest offset, not called a source | Consistent |

## 6. Limitations

- **No ground truth.** Injections test the rules against effects shaped the way we imagine them.
- **Interpolated wind and ERA5 31 km mixing height** (~5 days late) attenuate the accumulation evidence.
- **CAMS** is one value per hour and includes Kanpur; there are no upwind stations.
- **1.8 km sensor spacing** limits the spatial categories.
- **Persistent offsets** cannot be resolved without co-location.
- **CPCB only from 7 Oct.**
- **The 14-day baseline** absorbs slow build-ups.
- **Hourly city labels** are alignment-sensitive.
- **One season only.**
- **Roads:** the OSM export is local, but C7 found no clear association. No activity data, so no source-type categories.

## 7. Datasets ranked by expected value ("In KMC list?" refers to the Gate 5 data-request list)

| Rank | Dataset | How it would be used | In KMC list? |
|---|---|---|---|
| 1 | Measured IMD hourly wind, RH and rain | Real CPF and bivariate polar plots; true ventilation; washout events | Yes (4.1; add rain) |
| 2 | Ceilometer or radiosonde mixing height | Remove the attenuation of the ventilation elasticity | Yes (4.2) |
| 3 | Upwind CAAQMS (Lucknow, Unnao, Fatehpur, Etawah, Agra) | Upwind-minus-Kanpur test of regional transport, independent of CAMS | **No: add** |
| 4 | Co-location F1/F2 + metadata/firmware + iDSS processing log | Persistent offsets; gain steps; 22–27 Oct and 3 Nov | Yes |
| 5 | Speciation / filters (F3) | Source *types*; PMF later | Yes |
| 6 | Longer CPCB history | Baselines; a second season; reference labels before 7 Oct | Yes (3.2) |
| 7 | Industrial consents + OCEMS stack data | Priors for local and neighbourhood excesses | Consents yes (3.4); **OCEMS no** |
| 8 | Gridded emission inventory (CAAP / IIT-K) | Per-cell priors and activity profiles | **No: add** |
| 9 | Construction permits, road-dust logs, waste-burning complaints | Blind time-and-place matching | Yes (§5) |
| 10 | Traffic counts | Activity-based traffic signatures | Yes (§5) |
| 11 | Land use / morphology + siting | Explain offsets by siting | Siting photos yes (1.4); **land use no** |
| 12 | MAIAC AOD / smoke plumes | Regional plumes CAMS misses | **No** |
| 13 | Brick-kiln inventory | Near-ring burning that CAMS misses | **No: add** |

## 8. Recommendations

1. Adopt evidence-rules 0.2-b, with the strength caps in the contract.
2. Publish episode and day records, not hourly city labels.
3. Treat neighbourhood vs local as a scale qualifier shown with its radius.
4. Feed the C6 / Gate 5 detectors into the artefact evidence.
5. Add data requests 3, 7, 8, 12 and 13, and add rain to IMD 4.1.
6. Send the 22–27 Oct low-cost-only rise to iDSS with request 1.3.
7. Build the expert review set (60 city-days, 60 sensor-days) before prospective use.
