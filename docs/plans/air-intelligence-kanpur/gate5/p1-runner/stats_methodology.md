# P1 statistical methodology

**Status:** fixed before P1 starts. It applies to the protocol §4 metrics and A1–A6. `score.py` implements every item below; the report keys are named in brackets. Nothing here is tuned on the November replay.

## 1. Population and pairing

**Scored row**
- A scored row is a (station, CPCB label hour H) in the window.
- The CPCB value must be QA-ok (qa-basic 0.1.0 re-implementation).
- The prediction line must be committed **before** the reference was stored: `committed_at < tx_from`, where `tx_from` is the earliest `stored_at` of that (station, hour).
- Rows whose truth was already stored when the prediction was committed are excluded and counted [`population`].

**Paired comparisons**
- Every A-versus-B comparison uses the rows where **both** A and B have a value: identical populations, paired errors [`paired_comparisons`].
- The acceptance criteria use the common population of M1, M6, M7 and M8 [`acceptance`].
- The all-model common population is reported alongside [`metrics.common_population`].
- Nulls are never imputed. A missing value is a matter of availability (§6), not error.

## 2. Uncertainty: block bootstrap of paired MAE differences

The errors are autocorrelated in time and shared across stations, because one pollution episode affects all three. Resampling therefore works on **hours**, and keeps the three stations of an hour together.

| Item | Value |
|---|---|
| Method | circular moving-block bootstrap over the hourly series of the window |
| Statistic per resample | MAE(A) − MAE(B) = (Σ\|e_A\| − Σ\|e_B\|) / n over the resampled paired rows |
| Block length | **24 h (primary)**; 168 h (weekly blocks), always reported alongside |
| Resamples | 2,000 |
| Seed | 20261220 (fixed) |
| Output | 95% percentile CI and bootstrap SE, per comparison and per held-out station |

**Comparisons** [`paired_comparisons`]:

| Name | Difference |
|---|---|
| H1 | M7 − M1 |
| H2 | M6 − M5 |
| H3 | M7 − M6 |
| H4 | M8 − M7 |
| H6 | M2 − M7 |
| additional | M2c − M7 |
| additional | M8 − M1 |

## 3. M8 against M7: practical threshold (pre-registered)

The pre-registered threshold for a practically meaningful MAE difference is **2 µg/m³**. The decision uses the 24 h-block 95% CI of MAE(M8) − MAE(M7) [`M8_vs_M7`]:

| CI | Conclusion |
|---|---|
| entirely below −2 | M8 is better by a practically meaningful margin |
| entirely above +2 | M8 is worse by a practically meaningful margin |
| entirely within [−2, +2] | no practically meaningful difference (and whether it excludes 0) |
| crosses −2 or +2 | **inconclusive** |

## 4. Strata

The scorer reports MAE, bias, RMSE, R² and median absolute percentage error for each group on the common population [`metrics.models.*.by_group`]:

| Stratum | Groups |
|---|---|
| Held-out station | one per station |
| ISO week | one per week [`by_week_common`] |
| Pollution regime (CPCB) | < 60, 60–90, 90–120, 120–250, > 250 µg/m³ [`by_regime_common`] |
| Calibration network | the networks in M7's gain |
| Gain age | days since the M7 gain was fitted (carry-forward) |
| Fire tertile | upwind fire index tertiles, when `--fire` is given |
| Robustness during outages | number of anchors with weight > 0 in M7's gain (0, 1, 2, 3+); hours since the newest QA-ok anchor pair (≤ 24 h, 24–72 h, > 72 h, none); a reference station offline (at least one of the other two CPCB stations has no QA-ok value in the last 3 h) |

Per-station paired differences with CIs are under `paired_comparisons.*.by_station`.

## 5. High-pollution episodes (defined a priori)

- **Definition:** CPCB ≥ 120 µg/m³ for ≥ 3 consecutive QA-ok hours at a station [`episodes`].
- **Metrics per model:**
  - episode MAE: the mean over episodes of the episode's MAE;
  - peak error: the prediction at the hour of the CPCB peak minus the peak, reported as a mean and as a mean absolute value.

## 6. Intervals, stability and availability

**Intervals** [`intervals`]
- 80% split-conformal intervals for M6–M8.
- Coverage, number of rows with an interval, and mean width: overall, per station and per regime.
- A2 is judged on the rows that have an interval.

**Stability** [`stability`]
- SD of the daily bias.
- Worst-week MAE.

**Availability** [`availability`]

| Kind | Definition |
|---|---|
| (a) Source | Share of window hours with each stream present and fresh at issuance: low-cost hour H−1; CPCB label H−1 per station; CAMS hour H. Also the share within the models' limits (CPCB ≤ 24 h, CAMS ≤ 6 h). |
| (b) Conditional model | Per model, the share of lines with a value among lines whose input streams were present (`inputs_present`). Also the unconditional share of station-hours. |
| (c) End-to-end | Share of station-hours with a usable fallback estimate E, the mix of methods used, and the share issued before truth was stored. |
| Latency | `predicted_at` − end of the target hour (minutes), and input staleness (low-cost, CPCB and CAMS age in hours) as median, p90 and max. |

**A6** is pipeline availability: the share of window hours with committed prediction lines. Baselines are issued even when low-cost data are missing, so a low-cost outage shows up in (a) and (b), not as a missing pipeline hour.

## 7. Fallback estimate E

- E is scored **separately, per method used**: E_method ∈ {M8, M7, M1, M2c, M0}.
- It has its own Model Lab bundle (`<name>_E_*`) [`fallback_E`].
- It is never pooled with the model results or presented as equivalent to M8.

## 8. Power note (approximate)

- From the window's 24 h-block bootstrap SE of the paired difference: SE₈w ≈ SE × √(window hours / (56 × 24)).
- The minimum detectable difference at 80% power and two-sided α = 0.05 is MDD ≈ 2.8 × SE₈w [`power_note`].
- It is given for M7 − M1 and M8 − M7.
- It assumes the 8-week error process resembles the window's. Winter episodes will widen it.

## 9. What is not done

- No multiplicity correction. Six hypotheses are pre-registered, and each is reported with its CI.
- No model selection on P1 results.
- No exclusion of hours by hand.
- There are only three stations, so station-level results are three points and are not generalised to the edge of the area of interest.
