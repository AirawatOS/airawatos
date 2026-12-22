# Gate 5: calibration eligibility, Kanpur

**What this is:** frozen rules that decide each day which sensors may anchor a calibration, and four experiments that test them.

**Files:** all are in `gate5/eligibility/`.

| File | Content |
|---|---|
| `eligibility_spec.md` | the specification |
| `eligibility.py` | the frozen rules, `eligibility-rules-1.0.0` |
| `run_experiments.py` | the experiments |
| `eligibility_results.json` | all numbers |
| `eligibility_assessments.ndjson` | 13,110 sensor-day assessments (Aug–Nov), each with class, reasons, evidence and window |
| `eligibility_{spatial,robust,loao,contam}_{config,truth,predictions,scored}.json[l]` | the Model Lab files |

The generic scorer reproduced every common-population MAE and population hash exactly.

## Common record (all experiments)

| Item | Value |
|---|---|
| Dataset | `aq-snap-v2-post-recovery-20261220/G2_sensor_hour.parquet`, sha256 `0d3de7973a871ce6e5d1ebb0010550f2d6fc86cbe547d67cec1586cd96a33c20` |
| Sensors file | `sensors.parquet`, sha256 `f9671dc6…caca` |
| Seed | 20261220 (block bootstrap) |
| Truth | **A, physical:** CPCB PM2.5, leave-station-out. The held-out station's CPCB is removed from the rules, the gains and the consistency checks, and so is every anchor near it. Low-cost agreement is never used as truth here. |
| Rule tuning period | Health and peer rules: 1 Aug – 31 Oct. Reference rules: 7 – 31 Oct (CPCB starts on 7 Oct). The thresholds are a priori values, checked against Aug–Oct distributions (`threshold_evidence_aug_oct`). **No November metric was looked at before the rules were frozen.** The rules were **not set blind**: `ehaej1m3` was already known to be suspect from C3, C5 and C8. No sensor identifier appears in the rules. |
| Test period | November 2026. Results for 14–31 Oct are in-sample and reported for reference only. |
| Alignment | Low-cost hour t is paired with CPCB hour t+1 (primary). Lag 0 is a sensitivity. In October the best timing lag was +1 h on 72% of anchor-days, +2 h on 17% and 0 h on 8%. |
| Availability | The rules for day D use data up to D−1 23:00 only. No CPCB value from day D is used. The gain uses QA-ok pairs from the 7 days before D. A missing gain is carried forward for up to 3 days. |
| Estimation models | Taken from C5: `regional_lc_cal` (median of calibrated sensors) and `regional_plus_residual` (adds a neighbourhood residual, the primary model). Baseline: reference-only interpolation (inverse-distance weighting of the other two CPCB stations). |

## What the rules decide

### `idss-ehaej1m3` (verification case, not a confirmed fault)

- **It is never `anchor_eligible` on any day from August to November.**
- Over 115 days it is:
  - `restricted` on 36 days;
  - `suspected_faulty` on 36 days;
  - `insufficient_evidence` on 43 days.
- The decision rests on evidence that uses no CPCB at all. From 22 August, while August–September data was still coming in (before CPCB even existed in the snapshot), it read **×0.35–0.46 of its Aurassure peers**. That is beyond ×½, so it is `restricted`.
- From 17 October it read ×0.32, falling to ×0.15. That is beyond ×⅓, so it is `suspected_faulty`.
- Its ratio to Nehru Nagar is ×0.26–0.72. Other Aurassure anchors read ×1.6–6.1 of their stations.
- The decision was therefore fixed before November and needed no November information.
- **Caveat:** a sensor sited away from the plume could in principle read low. A factor of 3–7 below its peers is far beyond the local variation measured in C8 (about ±32%), but only a site visit or co-location can confirm a fault.

### Other anchors in November

| Anchor | Anchor-eligible days |
|---|---|
| `8udaxf4b` | 24 |
| `u0qnqbmy` | 23 |
| `3c59flib` | 15 |
| `zqqzb912` | 10 |
| `orolhdyz` | 2 |

The main reasons an anchor was not eligible:
- too few QA-ok hours;
- a **PM2.5 clipping ceiling**: `3c59flib` sits at exactly 700.0 on 19 hours, and `zqqzb912` sits at about 652;
- gain change-point and bias alarms;
- a timing best lag of +2 or +3 h.

## (d) Spatial estimation, November

**Question:** does eligibility-aware calibration beat all anchors and the C5 hand exclusion?

**Hypothesis:** gating recovers the hand-exclusion result without hand-picking.

**Primary (lag 1):** common population of 1,434 station-hours (hash `sha256:b9243d22…`). Model: `regional_plus_residual`.

| Arm | MAE (common) | Bias | Coverage | MAE on its own population (n) |
|---|---|---|---|---|
| All anchors, pooled median (C5 method) | 34.9 | +4.5 | 0.95 | 40.2 (1,891) |
| C5 hand exclusion (`ehaej1m3` removed by hand) | **25.7** | −6.6 | 0.95 | **24.3** (1,891) |
| Eligibility-gated gain | 26.7 | −4.6 | 0.80 | 26.8 (1,602) |
| Eligibility-aware (gated gain + spatial gating of inputs) | 28.1 | −2.5 | 0.72 | 28.1 (1,436) |
| Reference-only interpolation | 28.9 | +0.3 | 1.00 | 29.5 (1,989) |

Station-day block bootstrap, 95% CI of the MAE difference for eligibility-aware minus each comparison:

| Eligibility-aware minus | 95% CI |
|---|---|
| All anchors | [−14.4, −1.6] |
| Hand exclusion | [+0.8, +4.5] |
| Reference-only interpolation | [−4.2, +3.0] |

By held-out station (gated gain against all anchors):
- NSI Kalyanpur: 16.3 against 54.7;
- FTI: 24.1 against 30.1;
- Nehru Nagar: no change, because `ehaej1m3` is excluded there anyway.

**Lag-0 sensitivity:** the ranking is the same, and every MAE is about 0.4–0.6 lower. All anchors 34.5, hand exclusion 25.3, gated gain 26.2, eligibility-aware 27.5.

**Findings:**
- The frozen rules **remove most of the damage from the faulty anchor without naming it.** Gated gain is 26.7 against 34.9 for all anchors.
- They **do not beat the hand exclusion.** Gated gain is about 0.9 worse; full eligibility-aware is about 2.4 worse, and that gap is significant. Coverage also falls to 72–80%. The rules also reject *good* anchors: clipping, a +2 h best lag, or change-point alarms around the 3 November step. For held-out NSI that leaves no anchor for days.
- **Gating the spatial inputs makes things worse** (28.1 against 26.7). Removing restricted sensors, which are mostly clipping, from the city median biases it.
- Primary (lag 1) against lag 0: lag 0 is slightly better for these day-pooled gains, so the +1 h alignment does not help a 7-day median gain. Its value is in hour-level models such as the Kalman filter (C3), not here.

## (c) Robust aggregation of the network gain (real network, November, lag 1)

Common population: 1,602 rows.

| Network gain from all candidate anchors (no gate) | MAE | Bias |
|---|---|---|
| Pooled median of pairs (C5) | 41.9 | +13.5 |
| Median of per-anchor medians | 58.2 | +27.7 |
| Huber M-estimate | 58.5 | +30.2 |
| 20% trimmed mean | 56.9 | +28.2 |
| **Reliability-weighted** (continuous weights from health evidence, not probabilities) | **25.6** | −7.6 |
| Gated pooled median | 26.8 | −3.4 |
| Gated median of anchors | 26.8 | −6.1 |

Coverage is 0.95 without gating and 0.80 with it. Against the C5 pooled median, the 95% CIs of the MAE difference are:
- reliability-weighted: [−27.4, −7.5];
- gated: [−26.1, −6.8];
- Huber, median of anchors and trimmed mean: worse by [+7, +26].

**Finding:** the robust estimators *fail*. When NSI is held out only two anchors remain (`zqqzb912` and `ehaej1m3`). With two anchors, a median or a Huber estimate is just their average, and no outlier-robust statistic can outvote a fault. Weighting or gating by health evidence that is **independent of the reference** works. Continuous reliability weighting slightly beats hard gating and keeps full coverage.

## (a) Leave-one-anchor-out (November, lag 1, `regional_plus_residual`)

Common population: 1,252 rows.

| Network | MAE |
|---|---|
| All anchors | 31.9 |
| Gated | 28.8 |

Change in MAE when one anchor is removed:

| Anchor removed | Change, no gate | Change, gated |
|---|---|---|
| `ehaej1m3` | **−4.2** | 0.0 (never eligible) |
| `3c59flib` | +4.0 | −0.6 |
| `8udaxf4b` | +4.1 | +1.4 |
| `u0qnqbmy` | +1.3 | −0.7 |
| `orolhdyz` | +0.4 | +0.4 |
| `zqqzb912` | +0.3 | +0.2 |

**Finding:** without the gate, every good anchor matters because it dilutes `ehaej1m3`. With the gate, no single anchor moves the MAE by more than 1.4.

## (b) Contaminated anchors (synthetic faults, November 5–30)

**Design: a clean-start network.**
- The pool is the five November-active anchors other than `ehaej1m3`. Removing it by design applies **to this experiment only**; it keeps the natural fault from confounding the injected ones.
- Faults are injected into 1 anchor (5 cases) or 2 anchors (10 pairs), for 6 fault types: 90 scenarios.
- Injected values keep their original QA label. This is the worst case, where QA misses the fault.
- Spatial inputs are identical in every arm.
- Common population: 118,212 scenario-station-hours. Coverage is 0.75 with the gate and 0.95 without.

Without any injection, the gate *costs* 1.3 MAE (25.6 against 24.3, on 1,422 rows).

MAE by fault type:

| Fault, number of anchors contaminated | Pooled median, no gate | Huber | Reliability-weighted | Gated pooled median | Reference-only |
|---|---|---|---|---|---|
| gain ×0.4, 1 | 25.7 | 26.5 | 25.1 | 25.5 | 28.8 |
| gain ×0.4, 2 | 30.3 | 31.8 | 26.6 | **26.3** | 29.1 |
| gain ×2, 1 | 26.0 | 26.2 | 25.5 | 26.6 | 28.7 |
| gain ×2, 2 | 29.3 | 29.6 | **27.7** | 29.1 | 29.2 |
| drift to ×0.5 over 14 d, 2 | 25.6 | 26.1 | 25.6 | 26.6 | 28.9 |
| frozen, 2 | 28.8 | 29.0 | **27.8** | 28.9 | 29.4 |
| shift ±1 h, 1 or 2 | 24.5–25.4 | 25.2–26.0 | 24.4–25.3 | 25.4–26.8 | 28.6–29.1 |
| **All, 1 anchor** | 25.2 | 25.8 | **24.9** | 25.8 | 28.7 |
| **All, 2 anchors** | 27.3 | 27.9 | **26.2** | 27.2 | 29.1 |

How quickly the rules reject a contaminated anchor. A rejection counts as caused by the fault only on days the same anchor *is* eligible without injection.

| Fault | Median days to first rejection | Share of eligible anchor-days kept |
|---|---|---|
| Frozen | 1.5 | 6% |
| gain ×0.4 | 2 | 10% |
| gain ×2 | 2 | 23% |
| −1 h shift | 4 | 23% |
| Drift | 10.5 | 30% |
| +1 h shift | 12 | 69% |

**Findings:**
- The gate is clearly worth having only for large gain faults in two anchors (×0.4: 30.3 → 26.3).
- Otherwise it is roughly neutral or slightly worse than the plain median, because of lost coverage and good anchors it rejects.
- Reliability weighting is the best or near-best arm in every fault class.
- Timing shifts of ±1 h hardly move a 7-day median gain. They matter for hourly calibration, not for this gain.

## Overall conclusions

1. **Explainable, causal rules can replace hand exclusion of `ehaej1m3`.** They flag it from August on evidence that uses no reference data, and they make the network insensitive to any single anchor.
2. **Hard gating does not beat the hand exclusion,** and it costs 20–28% coverage. On the real network it is about 0.9 MAE worse than the hand exclusion and far better than no screening (26.7 against 34.9). This is an honest negative result for gating as specified.
3. **Recommended for calibration:**
   - reliability-weighted aggregation, using weights from health evidence;
   - the hard gate used only to *exclude* `suspected_faulty` and `restricted` anchors (rules 2–3);
   - not the stricter anchor checks (timing, change-point and clipping) as hard exclusions.
   Any such v1.1 must be frozen and tested on a later period (December onward), **not** tuned on November.
4. **Do not gate spatial inputs on these rules.** It made the map worse.
5. **Clipping:** Aurassure PM2.5 saturates at about 650–700 µg/m³ (`3c59flib` sits at exactly 700). The QA pipeline should flag clipped hours so they are dropped, rather than restricting the whole sensor.

## Limitations

- Three stations and six November anchors, three of them at one co-location site. For held-out NSI there are only two anchors.
- One month of test data.
- No confirmed maintenance outcomes. Classes and weights are **not fault probabilities**.
- Replay detection is not included.
- The fault-injection experiment assumes QA misses the fault.
- Airveda has no November data in G2, so every November result is about Aurassure only.
