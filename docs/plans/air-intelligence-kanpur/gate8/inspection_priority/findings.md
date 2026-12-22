# Gate 8 findings: where independent field verification gives the most value (Kanpur)

**Status:**
- Offline and experimental.
- It reads one immutable snapshot (`aq-snap-v3-airveda-restored-20261220`) and contacts no server.
- Nothing here is officer-facing or routed.
- The lists in `results/` are research outputs, not work orders.
- Every evaluation uses **synthetic faults, plumes or interventions placed on real series**, or leave-sensor-out on real weeks. No field outcome exists yet.

**Files:**

| File | Content |
|---|---|
| `research-plan.md` | the plan |
| `config.json` | parameters and seeds |
| `scripts/` | the code |
| `results/` | all numbers |
| `figures/` | four PNGs |
| `inspection-priority-contract.md` | the proposed component |

## The one-paragraph answer

The purposes need **different algorithms**, and the value is uneven.

- **(a) Maintenance** gains the most and most reliably from targeting. A simple, explainable health score cuts the days a fault stays undiscovered by about a third against random visits or round-robin.
- **(b) "Where the map is least trustworthy"**: the kriging uncertainty does **not** point to where the map is actually wrong. The error is mostly a lasting site-level offset. What predicts it is a **persistent map–sensor disagreement at that spot**. A field check settles that disagreement, but adds almost nothing to the map elsewhere.
- **(c) Source investigation** from low-cost data alone is weak. Only 40 % of synthetic 1–2 km plumes come within reach of any sensor. Even then the best method puts the source in its top 3 only 20 % of the time. Its main job is to avoid sending teams after instrument faults.
- **(d) Reference placement** must show the conflict between mapping and calibration objectives explicitly. The sites are robust to L.
- **(e) Verifying interventions**: with the present sensors, a local reduction smaller than about **25–30 %** cannot be confirmed reliably, whatever the duration, because of slow site and instrument drift. A raw before/after comparison is meaningless (season dominates).

## (a) Sensor inspection & maintenance

**Setup:**
- 56-day timelines from 8 Oct with 0.5 new faults per day, injected into the real series.
- Fault types: offline, frozen, gain step, gain drift 1–4 %/day, timing ±1–2 h, extra noise, siting offset.
- k = 5 visits/day, a 14-day cooldown, repair on discovery.
- Known outages (more than 7 days without data at the start) go to a remote-ticket queue for every policy.
- 60 paired replicates (844 faults).
- What a visit can detect is an explicit assumption: physical faults always; multiplicative errors when ≥ 15 %; timing 50 %; noise 60 %.

| Policy | Mean fault-days | Δ vs random (95 % CI) | Found within 56 d | Median days to find | km/day (straight line) |
|---|---|---|---|---|---|
| random | 15.3 | — | 82 % | 11.1 | 83 |
| round-robin | 14.5 | −0.8 (−1.4, −0.2) | 84 % | 11.0 | 83 |
| **rule tiers** | **10.2** | **−5.0 (−5.7, −4.4)** | 89 % | 5.0 | 86 |
| **extended MCDA (7 health terms)** | **10.2** | **−5.0 (−5.6, −4.3)** | 89 % | 5.0 | 86 |
| C8 MCDA (4 terms × relevance) | 11.1 | −4.1 (−4.8, −3.3) | 86 % | 5.0 | 81 |
| learned fault probability (logistic, synthetic labels) | 15.5 | +0.3 (−0.6, +1.1) | 76 % | 8.1 | 80 |
| entropy / expected information gain | 19.2 | +3.8 (+2.6, +5.0) | 67 % | 9.2 | 80 |
| route budget 40 km/day (MCDA) | 14.9 | −0.5 (−1.4, +0.5) | 74 % | 5.5 | 35 |
| route budget 60 / 80 km/day | 12.5 / 12.0 | −2.8 / −3.3 | 83 / 85 % | 6.6 / 6.3 | 42 / 44 |
| **blind mix** (3 cases + 2 random controls) | 13.0 | −2.3 (−3.0, −1.6) | 86 % | 8.6 | 84 |

![policies](figures/a_policies.png)

### What this means

- **Use the explainable health score (rule tiers or the extended MCDA).**
  - It finds frozen, offline, step and siting faults in about 5–6 fault-days instead of 10–13.
  - Slow **gain drift is found no faster by any policy** (about 18 fault-days everywhere). This matches Gate 5: drift needs a reference, not a health score.
  - Timing faults improve only from 21 to 16 fault-days.
- **Targeting matters most when visits are scarce.**

  | Visits/day | MCDA fault-days | Round-robin fault-days |
  |---|---|---|
  | k = 2 | 19.8 | 25.4 |
  | k = 10 | 11.5 | 12.0 |

- **The learned model failed, and why matters.**
  - It ranks fault-days as well as the hand score on paper (held-out AUC 0.67 against 0.68).
  - But real, unlabelled outages in the training background taught it that "no data" means healthy. Offline faults then took 33 fault-days to find, against 6 for the MCDA.
  - Entropy-based "information gain" is worse still. It prefers uncertain sensors over clearly broken ones.
  - Do not use a learned fault probability until field labels exist.
- **Route budgets are a real cost.**
  - Capping straight-line travel at 40 km/day halves the travel but loses most of the gain.
  - 60–80 km keeps about 55–65 % of the gain at half the km.
  - Kanpur's sensors are spread over about 35 × 28 km. A real road-distance matrix and depot are needed before any route claim.
- **The scores agree with one another, but rankings move week to week.**
  - Discrimination on held-out injections: AUC 0.65–0.68 for every score.
  - On weights: under Dirichlet perturbation (40 draws), fault-days stay 11.1–12.1 (5th–95th percentile, on fewer replicates). The real-data ranking keeps Kendall τ ≥ 0.87 and a top-10 overlap of 0.6–0.7.
  - Over time: on the real data, the top-10 overlap between consecutive weeks is only 0.5 (range 0.2–0.7; τ 0.49). Present the list as "this week's evidence", not a standing league table.
- **Feedback bias is real, and the blind controls fix it.** A model refitted weekly on its own field outcomes was compared in two forms (16 replicates):

  | | AUC on all sensor-days (range) | Faults found | Fault-days |
  |---|---|---|---|
  | Greedy (only its own top picks) | **0.49** (0.28–0.66) | 71 % | 16.6 |
  | With 40 % random controls | 0.61 (0.43–0.74) | 88 % | 13.0 |

  - The greedy model collapsed to chance. Its labels come only from sensors it already suspected.
  - Against the pure MCDA, the controls cost about 2.8 fault-days (13.0 against 10.2). In exchange they keep any future learned score calibratable.
  - **Recommendation:** keep the Gate 6 mix of cases and controls in every work order.

**Example (as of 20 Dec, unmodified data; `results/a_example_ranked_list_2026-12-20.csv`):**
- 12 of the top 25 are long outages (10–63 days without data), for the remote-ticket queue.
- The field list includes:
  - `9ogerb2p`: 68 % missing, level +104 % against its own baseline;
  - `1203260143`: 90 % missing, −48 %;
  - `cossst8q`: missing, peak at a shifted hour, decoupled;
  - `uxzo74li`: peer correlation down 0.95, with a timing shift.
- These are leads, not faults.

## (b) Independent pollution measurement: where is the map least trustworthy?

### (b1) What predicts the map's error at a location?

Leave-site-out M8 error at in-AOI eligible sensors, over 11 weeks (5 Oct – 20 Dec) and 601 site-weeks. The median |error| is 0.14 log.

| Predictor (known before the week) | Weekly Spearman with realized error (median) | Top-10 capture (0 = random, 1 = oracle) |
|---|---|---|
| **past map–sensor disagreement at the site** (previous week) | **0.74** | **0.73** |
| exposure proxy (ward density) | 0.29 | 0.23 |
| conformal 80 % width (by distance bin) | 0.11 | 0.00 |
| severity (previous-week level) | 0.05 | 0.04 |
| MCDA (GP SD + severity + exposure) | 0.01 | 0.07 |
| GP predictive SD | −0.09 | −0.06 |
| distance to the nearest eligible sensor | **−0.21** | −0.07 |

![map](figures/b_map_verification.png)

- **The geometric uncertainty is the wrong signal.**
  - Errors are *larger* where sensors are dense. By distance to the nearest sensor, the median |error| is 0.15 within 1 km and 0.10 at 4–8 km.
  - That is because dense sites are in the heterogeneous urban core, with a higher exposure proxy.
  - 83 % of the error is a **persistent site offset**: the median |bias| is 83 % of the median |error|. C8 already showed that low-cost data cannot separate a site's true level from its sensor's gain. A stationary kriging variance cannot see this.
- **The intervals are calibrated on average but carry no location information.**
  - The split-conformal intervals (P1 quantile rule, Mondrian by distance bin) cover 78.5 % against a nominal 80 %.
  - Their width hardly varies with distance (0.68–0.80 log).
  - They say how wrong the map typically is, not where it is worse.
- **Practical rule for (b):** verify where the **map and a sensor have disagreed persistently**, weighted by exposure. A co-located independent measurement (Gate 6 item 8) then decides which of them is wrong. That is also exactly the evidence (a) needs. Unmonitored cells cannot be ranked this way. **For them no score in this study beat random.**

### (b2) Does a temporary measurement improve the map elsewhere?

Setup:
- Hide 40 % of sites and add 3 chosen sites.
- Measure the change of M8 MSE at the other hidden sensors: 150 replicates of 1 week, and 60 of 4 weeks.
- The baseline RMSE is 0.34 log.

| Strategy | 1 week: realized reduction (Δ vs random, 95 % CI) | 4 weeks (Δ vs random) | Within 3 km of an added site (1 week) | GP-predicted |
|---|---|---|---|---|
| random | 0.2 % | 0.3 % | 2.4 % | 0.6 % |
| farthest-from-sensors rule | 0.7 % (+0.5; +0.1 to +1.1) | 0.3 % (−0.0) | 2.8 % | 0.8 % |
| GP greedy, uniform | 0.7 % (+0.5; −0.0 to +1.1) | **0.8 % (+0.5; +0.0 to +1.0)** | 3.3 % | 0.7 % |
| GP greedy, exposure proxy | 0.1 % | −0.4 % (−0.7; −1.5 to −0.0) | −1.4 % | 0.4 % |
| MCDA top-3 | 0.4 % | 0.0 % | 1.8 % | 0.7 % |
| oracle (greedy on realized error, 12-candidate pool) | 3.2 % | 2.5 % | 7.7 % | 0.8 % |

- **The information value for the rest of the map is under 1 %, even with the best choice.**
  - The GP predicted this order of magnitude correctly (0.4–0.8 %).
  - The hourly field decorrelates at about 9 km, and only about 35 % of it is shared.
  - The best realistic choice, spreading the sites (GP uniform or farthest), beats random by about 0.5 points.
- **A temporary campaign is worth doing for its local verification value (b1), not for improving the map.**

## (c) Pollution-source investigation

Setup:
- 300 windows of 14 days. In three of every four, an episodic evening plume is placed at a random AOI cell: radius 1–2 km, +0.3 to +0.6 log, UTC labels 13–17, on 70 % of days.
- Every window also has 3 instrument-fault distractors.

| Method | hit@3, plume within reach of a sensor | hit@3, all plumes | Top-1 is an instrument fault (plume runs / null runs) |
|---|---|---|---|
| largest-excess rule | 0.06 | 0.02 | 0.19 / 0.24 |
| MCDA (excess, persistence, time-of-day structure, health, exposure) | 0.19 | 0.08 | 0.16 / 0.07 |
| **matched filter** (likelihood-ratio map, capped per-sensor z, health penalty) | **0.20** | **0.10** | **0.02 / 0.01** |
| random site | 0.08 | 0.03 | 0.06 / 0.03 |

![c and e](figures/ce_source_intervention.png)

- **Most local sources cannot be found from the network.**
  - Only 40 % of 1–2 km plumes reach any sensor.
  - The best methods place the source within 1–2 km in their top 3 only about 20 % of the time.
- **The "largest excess" rule mostly sends teams to broken sensors:** 19–24 % of its first picks.
- **The matched filter almost never does so (1–2 %).** Use it as the default, and treat its output as a *lead* to combine with complaints, permits and fire data (Gate 5 data request P5).
- **Persistent sources are invisible to all of these methods,** because each compares a sensor with its own 21-day baseline. Finding them needs the co-location that separates a site's true level from its sensor's gain (C8).
- **Real-data leads, 6–19 Dec** (`results/c_source_results.json`): a cluster near 26.364 N, 80.408 E (`1203260151` +43 %, `1203260058` +16 %). This is a hypothesis only; an instrument change is not excluded.

## (d) Reference-instrument placement

This is model-based: the structured-residual GP SD over AOI cells (every third cell), with 6 new references at CPCB-grade error. "Coverage" counts eligible low-cost sensors that today have no CPCB within 2 km (68 of 78) and would gain one.

| Objective (6 sites) | Mean SD, refs only (now 0.260) | Exposure-weighted SD, refs only (now 0.231) | Mean / p90 SD with low-cost too (now 0.199 / 0.262) | New sensors within 2 km (refs only / with low-cost) |
|---|---|---|---|---|
| random (mean of 50) | 0.240 | 0.216 | 0.192 / 0.244 | 4.6 / 4.3 |
| GP greedy, uniform | **0.234** | 0.218 | **0.186 / 0.214** | 4 / 0 |
| GP greedy, exposure proxy | 0.246 | **0.196** | 0.197 / 0.260 | 7 / 2 |
| coverage greedy | 0.241 | 0.219 | 0.197 / 0.261 | **19 / 19** |
| MCDA (variance + coverage + exposure) | 0.240 | 0.208 | 0.197 / 0.261 | **19 / 19** |

![placement](figures/d_placement_map.png)

- **The three objectives choose different places.**
  - Uniform-variance sites go to the unmonitored edges of the AOI (north-east).
  - Exposure-weighted sites go to the dense core.
  - Coverage sites go beside clusters of low-cost sensors.
- **The MCDA reaches full coverage (19) at the price of the mapping gain.** Present the trade-off table rather than one weighted score. This confirms C8.
- **The sites are robust to L.**
  - Weekly fits of L range from 5.9 to 11.1 km (median 8.3).
  - The greedy sites move by at most about 1.5 km.
  - Using the L = 9 km sites under each week's L costs no measurable SD (< 0.0001).
- **Real-data check (hidden-sensor, 4 weeks; table above):** GP-uniform sites beat random by +0.5 points. The exposure-weighted sites were worse than random (−0.7). Placing references where people are is an exposure decision, not a mapping-accuracy one.
- **Numbers differ slightly from C8 §2** (greedy 0.209 there), because of a coarser candidate grid, cells only, and a re-implemented kriging. The conclusions agree.

## (e) Verification of interventions: design only

No interventions exist. The method:
- Pseudo-interventions are placed at random in-AOI sites and dates.
- A 5 % false-positive threshold is calibrated on 300 placebo runs per design (`results/e_power_table.csv`).

| Design (4 weeks before) | Placebo SD (log) | Power for a 20 % reduction (post 1 / 2 / 4 / 8 weeks) | Minimum detectable reduction at 80 % power |
|---|---|---|---|
| raw before/after at the site | 0.45–0.60 | ≈ 0 | not reachable (up to 80 %) |
| residual vs the city median | 0.12–0.18 | 0.30 / 0.45 / 0.32 / 0.25 | 26–31 % |
| difference-in-differences with 5 controls | 0.12–0.18 | 0.35 / 0.36 / 0.36 / 0.41 | 28–29 % |

- **A raw before/after comparison is unusable.** 85–100 % of placebos show a "change" larger than 10 %, because of season, smoke and Diwali.
- **Even with controls, only reductions of about 25–30 % or more are detectable.** Longer post-periods do not help. The limiting noise is slow site and instrument drift, which calibration hides (Gate 5) and only a reference reveals.
- **Design for later:**
  - Every intervention site gets a **co-located reference or a freshly co-located low-cost pair**, before and after (an F1/F2-style rotation).
  - Controls at more than 1 km are matched on pre-period residuals.
  - The pre-period is at least 2 weeks and the post-period at least 2 weeks.
  - The analysis plan is registered before the data are seen.
  - Spill-over to controls is a known bias, towards no effect.

## Which algorithm for which purpose

| Purpose | Use | Not | Confidence |
|---|---|---|---|
| a maintenance | rule tiers or extended MCDA, remote queue for outages, **40 % blind controls**; k as large as affordable | learned probability (until field labels exist), entropy/EIG, tight km caps | **moderate**: synthetic faults and an assumed field-detection model; robust to weights |
| b map verification | sites with **persistent map–sensor disagreement**, then exposure | GP SD or distance as a "least trustworthy" signal | **moderate** for monitored sites (11 real weeks); **none** for unmonitored cells |
| c source investigation | matched filter as a lead generator, with other evidence | largest-excess rule | **low**: synthetic plume shape; 40 % detectable |
| d reference placement | GP greedy, with coverage and exposure shown as separate columns | one blended score | **moderate** for the model; real-data gain small but positive |
| e intervention verification | design checker (placebo power, MDE); reference at the site | raw before/after | **moderate** on noise levels; no real interventions |

## Limitations

- Faults, plumes and interventions are **synthetic**. The fault mix, the arrival rate (0.5/day) and the field-detection model are assumptions.
- Real unlabelled faults exist in the background. They absorb visits and corrupted the learned model.
- The **exposure layer is a proxy** (1 / ward area). It covers only the municipal 29 % of AOI cells and is not population.
- Travel is straight-line from a placeholder depot (the network centroid).
- The eligibility used here is a simplified proxy, not the frozen v1.1.
- The health features use the unmodified network median as consensus (a small approximation).
- One season (Aug–Dec 2026). Covariance parameters come from the C8 Aurassure Oct–Nov fit, with L re-fitted weekly only for (d2).
- (b) truth is low-cost sensors, not a reference. Errors include instrument noise.

## Data needed

1. **Field outcomes** (`air.field_report`) from blind-mixed visits. They are needed to calibrate any score and to estimate real fault rates and detection probabilities.
2. **A population layer** (GHS-POP per H3 cell via the existing `population-ghsl` driver) to replace the proxy.
3. **Road distances and the real depot(s)** of the maintenance contractor.
4. **Vendor feed status** for the remote-ticket queue.
5. **Co-location data (F1/F2)** to separate site level from sensor gain. That is the root cause behind (b), (c) and (e).
6. **Activity data (permits, complaints, fires; Gate 5 P5)** to turn source leads into testable hypotheses.
7. **A planned intervention list with dates,** so that (e) can be registered in advance.
