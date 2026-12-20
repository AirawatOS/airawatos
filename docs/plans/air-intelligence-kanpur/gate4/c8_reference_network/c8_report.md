# C8: getting the most from Kanpur's independent physical measurements

**Question:** where to add references, how to use a mobile reference, what a CPCB outage costs, and which sensors to inspect first.
**Hypothesis:** residuals decorrelate within a few km, so spread placements beat random ones; mobile value depends on drift speed.
**Data.** `aq-snap-v2-post-recovery-20261220`: G2 (sha256:0d3de798…), sensors (f9671dc6…), G3 cells (e86c03db…). The research workbook (1bf9493d…) is used only for Airveda inspection evidence in Nov. Seed 20261220. `run_c8.py` reproduces everything in about 25 s; all numbers are in `c8_results.json`.
**Two truths, never mixed:** low-cost agreement (Parts 1, 2, 5) and accuracy against CPCB (Parts 3, 4).

## 1. Spatial structure (measured)

For each QA-ok hour (1 Oct–30 Nov), r = log(sensor) − log(hourly network median), using hours where at least 10 sensors in that network report. Each r is split into a persistent offset (the sensor's median) and an hourly anomaly. The anomalies are correlated for every sensor pair. 90 % bands come from a 300-replicate bootstrap over sensors.

| Distance | Aurassure ρ (90 % band) | Airveda ρ (90 % band) |
|---|---|---|
| co-located (3 pairs) | 0.75 (0.61–0.99) | 0.80 (0.72–0.95) |
| 0–1 km (3 pairs) | 0.30 (0.20–0.39) | — |
| 1–2 km | 0.23 (−0.02–0.41) | 0.21 (0.05–0.36) |
| 3–5 km | 0.20 (0.11–0.27) | 0.24 (0.18–0.32) |
| 5–7.5 km | 0.16 (0.12–0.22) | 0.13 (0.08–0.18) |
| 7.5–10 km | 0.05 (0.00–0.11) | 0.06 (0.02–0.11) |
| 10–25 km | −0.01 to −0.04 | −0.01 to −0.07 |

Aurassure 51 sensors/1,169 pairs/1,384 h; Airveda 50/1,147/494 h (1–26 Oct).

- **Hourly decorrelation length** (fit ρ = a·e^(−h/L) + b): **8.8 km (90 % CI 6.2–13.5)** for Aurassure and **8.0 km (5.6–13.2)** for Airveda.
- **Most of what one sensor sees is not shared.** About 35 % of hourly residual variance is shared with sensors at least 1 km away. About 25 % is instrument noise (co-located disagreement). About 40 % is site-level or sub-km variation, which the data cannot resolve: outside the one co-location site, only 3 pairs are closer than 1 km.
- Daily-anomaly L (20 km, CI 11–72; 13 km, CI 6–46) is not resolved.
- **Persistent offsets show no distance pattern.** Airveda's semivariance is flat at 0.02–0.03 from 1 to 36 km, against 0.011 for co-located pairs. **Low-cost data alone cannot separate a site's lasting pollution level from its sensor's gain.**

**Covariance model used below** (Aurassure, log units): structured sill 0.078, exponential with L = 8.8 km, low-cost instrument nugget 0.045, micro-scale 0.071, CPCB error assumed 10 %.

## 2. Fixed reference placement (model-based; no truth for unmonitored cells)

The metric is the ordinary-kriging predictive SD of the structured hourly residual over all 1,256 H3 res-8 AOI cells. Cells are **unweighted**: the snapshot has no population layer, and sensor density would be a biased proxy. Candidate sites are the cell centres plus the 83 in-AOI low-cost sites. Coverage counts the 112 low-cost sensors within d km of any reference. "Random" is the mean of 200 draws. k = 1..6 is in the JSON.

| Strategy | k | mean SD | p90 SD | cov 1 / 2 / 3 km |
|---|---|---|---|---|
| current 3 CPCB | 0 | 0.277 | 0.324 | 1 / 12 / 18 |
| random | 6 | 0.224 (0.216–0.234) | 0.277 | 2.7 / 18.0 / 29.7 |
| k-means (uniform) | 6 | **0.208** | 0.245 | 2 / 18 / 29 |
| greedy variance | 6 | **0.209** | **0.242** | 5 / 20 / 33 |
| greedy coverage 1 km | 6 | 0.236 | 0.292 | **19** / 26 / 36 |
| greedy coverage 2 km | 6 | 0.231 | 0.290 | 2 / **36** / 45 |
| greedy coverage 3 km | 6 | 0.221 | 0.283 | 5 / 23 / **52** |

SD 0.277 ≈ ±32 % on the local hourly residual; 0.209 ≈ ±23 %.

- **For mapping, spread the instruments.** Six extra references chosen by greedy variance or k-means cut the mean SD by about 25 %. Random placement gets about 75 % of that gain. The chosen sites sit at the edges of the AOI (`c8_placement_map.png`), because the 3 CPCB stations are bunched in the centre, 4.7–11.9 km apart.
- **Calibration and mapping conflict.** Coverage-greedy placement triples 2-km calibration coverage (12 → 36 sensors) but delivers only 60–70 % of the mapping gain.
- **Cheapest single calibration step:** a reference at the existing 6-sensor co-location site, 1.7 km from NSI Kalyanpur. It puts 7 sensors within 1 km.
- **Robust to L:** within 0.001 SD of optimal at L = 6.2 or 13.5 km.

## 3. Mobile reference (parameters measured; network behaviour SIMULATED)

**Measured** on the 6 Aurassure sensors within 2 km of CPCB (246 sensor-days, 7 Oct–30 Nov). The series is the daily median log(low-cost / nearest CPCB) on days with at least 12 paired hours, split into a common part and each sensor's deviation.

| Parameter | Value |
|---|---|
| Common drift per day (random-walk variance) | 0.0099 (≈10 %/√day) |
| Individual drift per day | 0.0003 (≈1.7 %/√day) |
| Daily observation noise, 1–2 km away / co-located (Airveda, 16 m) | SD 14 % / 8 % |
| Step on 3 Nov | common **+0.43 log (≈ +54 %)**; individual SD 0.22 |

**Staleness check.** A calibration that is 1, 3, 7, 14 or 21 days old has a measured RMSE of 0.23, 0.34, 0.37, 0.45 and 0.52. The random-walk model predicts 0.26, 0.30, 0.36, 0.44 and 0.51, so it is adequate. Much "common drift" is the ratio rising with concentration, not ageing.

**Simulated.** 112 real sensor positions, 120 days, 30 replicates, with the step on day 27. The 12 sensors within 2 km of CPCB are observed daily, and a joint Kalman filter tracks the common and individual gains. Scoring is out-of-sample: each day is scored before its observations are used, and the visited sensor is excluded.

| Policy | Mean RMSE, days 30–119 (90 % band) | Day 119 | Travel |
|---|---|---|---|
| fixed CPCB only | 0.288 (0.254–0.332) | 0.306 | 0 km |
| rotation, daily | 0.238 (0.211–0.275) | 0.223 | 778 km |
| rotation, weekly (barely helps) | 0.281 | 0.302 | 149 km |
| targeted by posterior variance, daily | 0.230 | 0.213 | 2,131 km |
| targeted by drift evidence, daily | **0.225** (0.206–0.247) | **0.209** | 2,278 km |
| targeted by drift evidence, weekly | 0.275 | 0.284 | 321 km |

- **The fixed stations track the common gain.** One day after the step, the error is already back to 25–30 %. What they cannot correct is each sensor's own share of the step.
- **A daily mobile reference removes that individual share slowly.** By day 119 the error is about 27 % lower than with the fixed stations alone.
- **Targeting adds about 1.3 points but triples the travel.** Without an individual step the levels would be 0.18 (fixed only), 0.17 (daily rotation) and 0.15 (targeted).

## 4. Losing one CPCB station (measured, leave-one-station-out)

The population is the 1,036 hours when all 3 stations are QA-ok (3,108 rows, hash sha256:2da286ec…), scored by the generic scorer (`c8_loso_scored.json`).

| Dropped | Predict from other two: MAE log / bias / MAE µg | CAMS MAE log | City-mean shift, median / p90 | Calibration-factor shift | Mean SD | Coverage 1 / 2 / 3 km |
|---|---|---|---|---|---|---|
| FTI Kidwai Nagar | 0.34 / +0.25 / 18.6 | 0.56 | 9.9 / 25.8 % | 9.2 % | 0.295 | 0 / 10 / 15 |
| Nehru Nagar | 0.40 / −0.37 / 28.8 | 0.41 | 11.6 / 23.2 % | 14.6 % | 0.288 | 1 / 9 / 14 |
| NSI Kalyanpur | 0.28 / +0.12 / 17.3 | 0.51 | 7.3 / 20.6 % | 6.6 % | 0.309 | 1 / 5 / 8 |

- **The other two stations predict the missing one better than CAMS.** On the common population, MAE is 21.6 µg/m³ for the other two stations, 29.9 for the nearest station and 35.9 for raw CAMS.
- **The errors are mainly persistent station bias.** Nehru Nagar reads about 45 % above the other two.
- Model SD at the dropped station (0.37–0.42) matches the measured MAE in scale.
- **Which outage hurts most:**
  - **Nehru Nagar** shifts the regional calibration factor most (15 %).
  - **NSI Kalyanpur** costs the most coverage (2 km: 12 → 5), because it anchors the co-location site.

## 5. Sensor-maintenance inspection ranking (as of 30 Nov; separate from pollution-source inspections)

**Evidence:** 17–30 Nov against each sensor's own 1–26 Oct baseline. Aurassure and Atmos come from G2; **Airveda comes from the research workbook**, because the registry's Nov gap is upstream, not a sensor fault (never pooled within a sensor). Missing share counts only hours when at least half of that network reported.

**Score.**
- **Severity** = 0.30 missing + 0.25 frozen + 0.25 consensus-offset shift + 0.20 day-to-day instability. Each term runs piecewise-linearly from 0 to 1. A sensor with no usable data has a severity floor of 0.6. Drift that cannot be computed is set to 0.5 and flagged as low evidence.
- **Relevance** = 0.7 × observability-loss percentile (the increase in kriging variance if the sensor fails, or the gain if it is restored) + 0.3 if the sensor is a calibration anchor.
- **Priority** = severity × (0.5 + 0.5 relevance).
- **This is a ranking, not a probability of fault.**

| # | Sensor | Reason |
|---|---|---|
| 1 | 1203260125 (Airveda) | 74 % missing; 209 frozen h; offset −99 % vs Oct |
| 2 | wfmsg5i6 (Aurassure) | 82 % missing; 40 frozen h |
| 3 | ehaej1m3 (Aurassure) | 55 % missing; 41 frozen h; offset −30 %; calibration anchor |
| 4 | ts7v0cbj (Aurassure) | offline 15 d; high observability gain |
| 5 | ddjmybh3 (Aurassure) | 58 % missing; offset +18 %; jumps 23 % |
| 6 | cossst8q (Aurassure) | offline 28 d |
| 7 | 1204260039 (Airveda) | offline 22 d |
| 8 | orolhdyz (Aurassure) | 58 % missing; offset −20 %; calibration anchor |
| 9 | 1203260074 (Airveda) | 68 % missing; jumps 72 % |
| 10 | 1203260123 (Airveda) | offline 11 d |

Full list: `c8_inspection_ranking.csv`. 14 sensors are offline (confirm feeds remotely first); 65 have severity > 0.1.

**Route** (5 sites/day, greedy priority / (1 km + leg) from the network centroid): Day 1: 1203260074, 1203260123, 1203260075, 1203260125, 1204260010 (31.5 km straight-line). Day 2: beqbdbtz, dnyu7sew, 1203260084, ehaej1m3, ac0bfbe34cc7 (19.3 km). Day 3: orolhdyz, 1205260017, ddjmybh3, 1204260039, 1204260056 (48.5 km).

## 6. What is measured, what is assumed, and what is still needed

**Status of each result:**
- **Measured:** the correlogram, L and the offset structure (low-cost agreement); gain drift, the step, staleness and the LOSO errors (against CPCB).
- **Model-based:** kriging SDs. **Simulated:** mobile curves. **Heuristic, uncalibrated:** inspection scores.

**Assumptions:** CPCB error 10 %; isotropic, stationary exponential covariance (Aurassure, Oct–Nov); unweighted cells; 5 % initial calibration error; constant-ratio gain; lognormal individual drift fitted to 6 sensors. The individual step spread (SD 0.22, from 6 sensors) dominates the mobile result. Score weights and thresholds were set by hand.

**Before choosing real placements:** a population or exposure layer; deliberate sensor pairs at 0.2–1 km; the covariance checked in other seasons and against wind; site power and security; a temporary co-location campaign to separate persistent offsets from gain.

**Before setting inspection intervals:** field outcomes for ranked sensors (to calibrate the score), vendor feed status for offline sensors, more than 6 calibration anchors, and Airveda restored in the registry.

**Files:** the configs `c8_config.json` (simulation), `c8_inspection_config.json` (ranking) and `c8_loso_config.json` (regression, with truth, predictions and scored output) all pass `validate_config`.
