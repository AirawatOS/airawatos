# Gate 4 research: regional, calibration, reference frequency, spatial, diagnosis

All experiments are offline. They ran on the immutable post-recovery snapshot `aq-snap-v2-post-recovery-20261220` (G2 sha256 `0d3de798…`; full hashes are in each `*_config.json`). Each folder has its script, results JSON and Model Lab config. C2 and C5 were re-scored with the generic `experiment-scorer`, which reproduced every number exactly (`c2_scored.json`, `c5_scored_excl.json`).

Rules applied throughout:
- **Two truths are never pooled.** CPCB is the physical truth; agreement with low-cost sensors is reported separately.
- **No leakage.** Predictions use only past data, and a reference value updates a model only after it has been scored.
- **Common evaluation population.** Models are compared on the same rows, and coverage is reported separately.

C6 (sensor health) and C8 (reference network and inspection) have their own reports: `c6_sensor_health/c6_report.md` and `c8_reference_network/c8_report.md`.

---

## C2. Regional pollution estimation (`c2_regional/`)

**Question:** which inputs best estimate reference-grade PM2.5 at a CPCB station-hour, and which of them are actually available in real time?

**Set-up:**
- Truth: the 3 CPCB stations, QA ok.
- Training: 7–31 October. Test: November.
- Also run leave-station-out, where the held-out station's nearby calibration pairs are removed too.
- All models are ridge regressions on log PM, except where marked GBM.
- 80% intervals are split-conformal.

**Chronological test** (1,655 common station-hours; MAE in µg/m³):

| Model | Available when | MAE | Bias | R² | 80% interval coverage |
|---|---|---|---|---|---|
| Station's own last hours + calibrated network + sensor met | at the station only | **11.5** | −4.0 | 0.82 | 0.94 |
| Persistence (last hour) | at the station only | 12.0 | −0.1 | 0.80 | — |
| **Calibrated low-cost network median** | **real time, anywhere** | **23.9** | −12.1 | 0.34 | 0.87 |
| Hybrid: CAMS + ERA5 + fire + calibrated network + met (GBM) | retrospective | 24.4 | −13.3 | 0.27 | 0.53 |
| Calibrated network + met + fire | real time | 25.5 | −15.1 | 0.28 | 0.95 |
| CAMS + ERA5 (Gate 3's best) | retrospective (ERA5 ~5 days late) | 27.8 | −10.8 | 0.21 | 0.61 |
| CAMS calibrated | retrospective | 33.6 | +5.8 | 0.07 | 0.86 |
| Climatology (hour of day) | always | 35.9 | −23.5 | −0.22 | — |
| Raw CAMS | real time | 47.1 | +29.6 | −0.53 | — |
| Raw low-cost median | real time | 207 | +207 | −19 | — |

**Leave-station-out** (no pairs near the held-out station; MAE):

| Held out | CAMS + ERA5 | Calibrated network only | Climatology | Raw CAMS |
|---|---|---|---|---|
| FTI Kidwai Nagar | 24.0 | **22.5** | 31.9 | 49.4 |
| Nehru Nagar | 36.6 | **33.5** | 50.4 | 41.0 |
| NSI Kalyanpur | 26.0 | **25.0** | 27.8 | 51.2 |

**Ablation** (adding to, or removing from, the operational base of calendar + calibrated network):
- Each extra group changes the MAE by less than 1.5 µg/m³: met, fire, CAMS or ERA5.
- Removing the calibrated network from the full model costs the most (+3.4).
- Raw low-cost data in place of calibrated makes it worse (+2.1).

**Findings:**
1. **There is now an operational alternative to the retrospective CAMS + ERA5 model.** The calibrated low-cost network median is available in real time. It is as good or better at every station, both chronologically and with the station held out.
2. **The station's own recent readings dominate short-range nowcasting** (MAE 11.5). That only helps at the station itself, so it is not a spatial method.
3. **Mixing height, temperature, humidity, wind and fire add little once the calibrated network is in the model.** Their effect is already visible in the sensors.
4. **Every model underestimates the high-pollution regime.** Above 250 µg/m³ the MAE exceeds 100 for all of them. Above 120, the best non-station model still has an MAE of about 64.

**Limitations:**
- One season: 25 days of training, 30 of test.
- Only 3 stations.
- The calibration still includes the suspect anchor `ehaej1m3` (see C5); a re-run without it is the next step.
- These are retrospective nowcasts: no forecast horizon was tested.

---

## C3. Dynamic sensor calibration (`c3c4_calibration/`)

**Set-up:**
- 13 sensors within 2.5 km of a CPCB station, in 23 sensor-and-source pairs:
  - G = the registry;
  - R = the research export, kept separate and never pooled.
- 15 methods, all out-of-sample.
- Each pair is scored on its own common population. The median is then taken across pairs.

| Method | Median MAE across pairs | Pooled MAE | Pairs won | Median 80% coverage | Daily bias SD (median) | Worst week |
|---|---|---|---|---|---|---|
| **Kalman, log space** | **12.9** | 14.1 | 7 | **0.79** | — | — |
| **Kalman, linear** | 13.2 | **13.7** | **16** | 0.64 | **6.6** | **17.3** |
| Change-point refit (CUSUM) | 14.9 | 18.6 | 0 | — | 15.3 | 27.6 |
| Exponentially weighted, half-life 3 days | 15.9 | 19.1 | 0 | 0.65 | — | — |
| Rolling 7 days, linear | 16.4 | 19.6 | 0 | 0.70 | — | — |
| Rolling 14 days, linear | 18.0 | 21.7 | 0 | 0.69 | 15.2 | 28.0 |
| Rolling 14 days + humidity, temperature, both, or power law | 18.3–19.3 | 21.0–21.4 | 0 | 0.67–0.73 | — | — |
| Static linear (first 7 days only) | 48.2 | 53.3 | 0 | 0.18 | 32.2 | 75.6 |
| Static gain only | 62.7 | 62.5 | 0 | 0.21 | — | — |
| Raw | 145 | — | — | — | — | — |

**Findings:**
1. **A state-space (Kalman) model is the most accurate and the most stable,** with the least day-to-day bias. It won 23 of the 23 pairs between its two forms.
2. **Humidity, temperature or power-law terms add nothing on top of a frequently refitted model.** Drift dominates them.
3. **Static calibration fails within weeks.**
4. **Intervals are too narrow.** Kalman-linear covers 64% for a nominal 80%. Kalman in log space is better calibrated, at 79%.
5. **The six-sensor co-location site and the FTI Airveda** (16 m from the station) behave like the rest:
   - Kalman MAE is 8–10 at the co-location site;
   - for the FTI Airveda, the research source covers November.
6. **Sensor `ehaej1m3`, 1.75 km from Nehru Nagar, reads 0.36× the station** where its peers read 2–4×. It is the worst pair under every method (Kalman MAE 28–30). The C8 inspection ranking also places it high. **It should not be used as a calibration anchor** (C5 shows why).

### The 3 November step: what explains it

Measured over the 10 days before and after, on every pair that spans the date:

| Candidate explanation | Evidence | Verdict |
|---|---|---|
| Nonlinear concentration response | The ratio rose **at the same reference concentrations** (inter-quartile band): Aurassure 2.26 → 3.86, Airveda 1.32 → 2.86. A power law fitted before the step leaves a residual shift of −0.25 to −0.74 log after it. | **Not sufficient on its own** |
| Temperature and humidity | Sensor RH fell 4–7 points and T fell about 1.5 °C. Fitted before the step, an RH + T + level model still leaves a −0.15 to −0.6 log shift. Across the season, T and RH explain 74% of the daily ratio, but they are confounded with the date. | **Partly; confounded with season** |
| A change in one sensor | The step is simultaneous in **both vendors and at all three reference sites**, within hours (2 Nov 22:00 to 3 Nov 09:30 UTC). | **Ruled out** for individual sensors |
| Vendor processing | Two independent vendors stepped together. **Both reach us through iDSS**, though, so a processing change at the iDSS level is not ruled out. | **Open** (asked in the iDSS request) |
| Aerosol composition (smoke) | Upwind fire exposure jumped from ~25–150 to 270–600 on 2–3 November, with westerly flow. CPCB PM2.5/PM10 fell at two stations (0.60 → 0.46, 0.43 → 0.38). Within November, though, fire does **not** explain the day-to-day ratio (r = −0.27). | **Plausible; not established** |
| A change at the reference | CPCB/CAMS fell at all three stations (1.04 → 0.76, 0.82 → 0.71, 1.23 → 0.93) while low-cost/CAMS rose 2.1 → 2.7. Part of the step may therefore sit on the reference side. | **Open** (needs CPCB maintenance and calibration logs) |
| Spatial differences | All three sites show it. | Ruled out as the main cause |

**Overall:**
- After controlling for every measured covariate (level, RH, T, fire, wind, PM2.5/PM10), a step of about +0.5 log (+65%) remains.
- The most likely explanation is a change in aerosol composition or size distribution with the arrival of smoke, together with seasonal cooling. Both act on the optical sensors' response.
- Reference-side and iDSS-processing changes are not excluded.
- **This is not established.**
- Telling these apart needs:
  - the CPCB station logs;
  - iDSS's processing history;
  - a second season, or a filter-based (gravimetric) co-location.

---

## C4. Reference availability, calibration frequency and transferability (`c3c4_calibration/`)

**Set-up:**
- The same pairs as C3.
- Each scenario limits which reference hours the model may learn from.
- Every scenario is scored on **the same hours**: those no sparse scenario calibrated on.

| Reference available | Reference hours used (median) | Kalman MAE | Last-block refit MAE | 80% coverage |
|---|---|---|---|---|
| Hourly (continuous co-location) | 991 | **12.6** | 19.9 | 0.73 |
| One hourly value per day | 66 | 23.8 | 22.5 | 0.67 |
| 24 h block every 7 days | 160 | 29.1 | 37.8 | 0.62 |
| 24 h block every 14 days | 83 | 21.9 | 29.5 | 0.90 |
| 24 h block every 30 days | 48 | 20.5 | 21.9 | 0.78 |
| Intermittent (random 20% of days) | 193 | 22.8 | 31.2 | 0.78 |
| A 21-day outage across the step | 578 | 39.4 | 39.8 | 0.79 |
| Initial 7 days only | 116 | 46.3 | 43.2 | 0.83 |

**Error against days since the last reference value** (Kalman, pooled across scenarios):
- under 1 day: MAE 12–22, median relative error 13–20%;
- 3–7 days: 18–43;
- 7–14 days: 26–52;
- 14–30 days: 46–63, median relative error about 50–70%.

**Transferability** (calibration learned elsewhere, applied to a sensor with no co-location of its own; median MAE / bias):

| Calibration source | MAE | Bias |
|---|---|---|
| Own co-location, rolling 14 days (reference-assisted) | **18.0** | +9.5 |
| Other sensors, same vendor | 27.4 | +13.1 |
| Same vendor, other reference sites | 28.4 | +13.7 |
| Other vendor | 29.6 | +14.8 |

**Findings:**
1. **Continuous reference access is worth about half the error.** Any sparse cadence roughly doubles the MAE, and "initial calibration only" roughly quadruples it. **A sensor calibrated once at installation is not usable for physical concentrations within 2–3 weeks.**
2. **Weekly, fortnightly and monthly co-location cannot be reliably ordered with this data.** Seven weeks of overlap and one large regime step mean the result depends on where the blocks fall relative to the step. What is robust is the error growth with days since the last reference, shown above.
3. **Calibration transfers, but at a cost.** A remote sensor calibrated from other sensors of its vendor has about 50% more error than one with its own reference. Vendor matters less than having a reference at all.
4. **This is evidence for two designs.** Continuous reference-assisted calibration for sensors near a reference. Vendor-pooled, network-level calibration for sensors away from one, with the uncertainty stated.

**Before recommending physical calibration intervals:**
- a second season;
- planned co-locations (move a sensor to a CPCB site for 1–2 weeks and back);
- C8's mobile-reference simulation tested in the field;
- the step's cause resolved, because an abrupt regime change, not slow drift, dominates the error here.

---

## C5. Calibrated spatial pollution estimation (`c5_spatial/`)

**Question:** do calibrated low-cost sensors improve the estimate at a place beyond the regional estimate and reference-only interpolation?

**Set-up:**
- **Truth A (physical):** CPCB, leave-station-out, November (1,891 common station-hours). The held-out station's calibration pairs are excluded.
- **Truth B (agreement only, not physical):** held-out low-cost sensors.

**Result:** run twice, the second time without the suspect anchor `ehaej1m3`. Excluding it is a sensitivity analysis: the decision uses evidence that is independent of CPCB, from C3, C6 and C8, but it was made after seeing these results.

| Model | MAE, all anchors | MAE, anchor `ehaej1m3` excluded | Bias (excluded) |
|---|---|---|---|
| Regional + neighbourhood residual | 41.6 | **24.3** | −2.9 |
| Station-specific ratio learned in October (needs station history) | 30.6 | 24.9 | +0.2 |
| Regional (calibrated network median) | 43.7 | 26.2 | −0.5 |
| Calibrated sensors, inverse-distance | 44.3 | 26.4 | −4.8 |
| **Reference-only interpolation (the other 2 CPCB)** | **29.5** | 29.5 | +5.4 |
| GBM (trained on the other stations) | 36.2 | 31.8 | −15.0 |
| Raw CAMS | 46.6 | 46.6 | +29.1 |
| Raw low-cost, inverse-distance (all / QA-screened) | 195 / 197 | 195 / 197 | +194 |

**Truth B: how well neighbours predict a sensor's local deviation** (log MAE, by distance to the nearest neighbour):
- 0–1 km: city median only 0.27; residual model 0.28; nearest neighbour 0.46.
- 2–5 km: 0.22–0.24 for the city median and the residual model alike.
- **Neighbours do not predict a sensor's local deviation better than the city median at the current density.** This matches C8: about 65% of a sensor's hourly variation is local or noise.

**Maps:** `c5_maps_2026-11-07*.png` shows six H3 res-8 panels: raw, QA-screened, calibrated, regional + residual, uncertainty, and distance to the nearest sensor.
- **Raw and screened maps read 400–500 µg/m³; calibrated maps read 150–190.**
- Uncertainty is about ±27–31% (1 SD) everywhere, because local variation dominates.
- 48% of cells are more than 3 km from any QA-ok sensor.
- The H3 grid is a display grid. The **effective resolution is the sensor spacing** (about 2–4 km in the centre), not 0.7 km cells.

**Findings:**
1. **Calibrated low-cost sensors beat reference-only interpolation by about 18%** (24.3 vs 29.5), but only when the calibration anchors are sound.
2. **One faulty anchor is enough to make calibrated estimates worse than reference-only interpolation** (41.6 vs 29.5). **Anchor screening is a precondition for any calibrated map.** C6's detectors and C8's ranking should gate which sensors may anchor a calibration.
3. **Most of the benefit is regional.** The neighbourhood residual adds about 2 µg/m³. At this density, the map tells you the city level well and local differences poorly.
4. **Raw low-cost maps must not be shown as concentrations.** They overstate by a factor of 2–3.

---

## C7. Preliminary pollution diagnosis (`c7_diagnosis/`)

**Framework:**
- Evidence leads to **ranked hypotheses**, each with supporting and contradicting evidence and an uncertainty.
- An **unknown** category is always kept.
- No numerical source shares are given.
- **Conditions** (accumulation, meaning a low mixing height or calm wind) are kept apart from **sources** (transported regional pollution, fire smoke, traffic, other local sources) and from **sensor artefacts**.

**A. City level** (53 days; the daily calibrated median city PM2.5, log):
- **Regional CAMS alone explains 61% of the day-to-day variation**, mixing height and wind 22%, upwind fire 20%, and westerly flow 12%. All four together explain 63%.
- Dropping CAMS from the full model loses 0.19 of R². Dropping any other group loses less than 0.02.
- So most variation in this season is regional. Fire and accumulation overlap heavily with the regional signal, because fire season coincides with westerly flow and low mixing heights.
- These are associations, not source shares.

**B. Sensor level:**

| Test | Aurassure | Airveda |
|---|---|---|
| Lasting local excess vs major-road length within 500 m | r = 0.16 (90% CI −0.02 to 0.43) | r = −0.21 (−0.54 to 0.37) |
| Rush-hour signature vs major-road length within 500 m | **r = 0.41 (0.24 to 0.57)** | −0.19 (−0.57 to 0.15) |

- **A traffic signature is detectable for Aurassure.** Sensors near more major roads show a larger morning and evening excess.
- Airveda covers only 1–26 October and shows nothing.
- **Lasting excess cannot be separated from sensor gain error** without co-location (C8).

**C. Event diagnosis, 7 November** (`c7_results.json`):
- **City:** fire smoke upwind ranks first (fire index 378, high, westerly), then accumulation (mixing height 324 m, low; wind 1.5 m/s). Regional transport is typical (CAMS 94). Unknown sources stay on the list.
- **Top six local-excess sensors:** for most of them, "sensor artefact or calibration error" and "traffic" tie on evidence, with "unknown" retained.
  - Only one sensor shows a wind-direction dependence pointing to a local source in one direction.
  - None shows a today-specific event.

**What the framework cannot do yet:**
- Kanpur has **roads only**. There is no land use, industry, construction, traffic counts, waste burning or emission inventory.
- Industrial, construction and waste-burning hypotheses therefore always fall to "unknown".
- The data requests (gate 2, R6.x) and the existing `landcover-dw` and `population-ghsl` drivers would close part of this.

---

## Effect of the data recovery (B3)

- **Gate 3's `compare_v1_v2.json` measured the effect on regional estimates and calibration.**
  - Model rankings are unchanged; MAE moved by 3 µg/m³ or less.
  - Calibrated low-cost data became competitive.
- **At Gate 4, recovery mainly widened Aurassure's coverage** (September ingestion completeness 0.40 → 1.0). That raised:
  - C8's correlogram and C6's detector sample, from 51 to 120 days for Aurassure;
  - city-map sufficiency in September (≥30 QA-ok sensors) to 98% of hours.
- **Neighbourhood relationships were not re-measured on the pre-recovery snapshot.** C8 ran on post-recovery data only.
