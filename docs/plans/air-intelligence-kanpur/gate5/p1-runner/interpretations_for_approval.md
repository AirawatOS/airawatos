# Five runner interpretations: for approval before the P1 freeze

The protocol and its amendments leave five points open. The runner implements one reading of each, recorded under `interpretations` in `p1runner/config/p1_runner_config.json`.

Each section gives:
- the choice;
- the alternative;
- the consequence of each;
- a recommendation.

None was chosen from November results. Any change must happen **before** the freeze commit.

## 1. M7 network gain: weighted median, not weighted mean

| | Implemented | Alternative |
|---|---|---|
| Rule | Weighted **median** of the pooled QA-ok (LC_t, CPCB_t+1) log ratios. Each pair carries its anchor's `reliability_weight`. Anchors classed `suspected_faulty` or `restricted` are dropped; anchors with fewer than 12 pairs or weight 0 contribute nothing. | Weighted **mean** of per-anchor median log ratios. This is the arm called "reliability-weighted" in the Gate 5 experiment (c): offline MAE 25.6 on 1,602 rows. |
| Consequence | A low-weight outlier anchor cannot move the gain much. With two anchors the gain sits near the heavier one, so it can step when the weights cross. Replay: M8 MAE 26.0 on the same 1,602 rows. | The gain moves smoothly. Any anchor with weight > 0 pulls the gain in proportion to its weight and its distance from the others. |

**Recommendation:** keep the median. It is what amendment AM-1 states ("reliability-weighted median log-ratio"), and it is the more robust estimator. The two are about 0.4 µg/m³ apart on the offline population. Do not switch because of that gap: switching after seeing it would be tuning.

## 2. Clip rule for Aurassure PM2.5

| | Implemented | Alternative |
|---|---|---|
| Rule | An hour is flagged if it is exactly 700.0, or part of ≥ 3 consecutive hours all ≥ 650 with max/min ≤ 1.02 (flat). Flags are as-of: the first hours of a plateau are flagged once the third hour arrives. | (a) Any ≥ 650 for ≥ 3 h, without the flatness test. (b) The exact value 700.0 only. |
| Consequence | 583 Aurassure hours flagged in November (2.2% of reported low-cost hours). | (a) Raw 650 is about CPCB 240 (Aurassure reads about ×2.7), so genuine winter episodes would be removed exactly when they matter most. (b) Misses the plateau at about 652 seen on `zqqzb912`. |

**Recommendation:** keep the implemented rule, and report the share of flagged hours weekly. Tell the vendor about the ceiling. The 1.02 flatness tolerance is an a priori choice; the plateau is 650–700, and real hourly changes rarely stay within 2% for 3 h.

## 3. Interval residuals come from the held-out station's own past

| | Implemented | Alternative |
|---|---|---|
| Rule | Split-conformal on the instance's own out-of-sample log residuals, i.e. errors at its held-out station over the previous 14 days. Truth must be stored after the prediction and before the refit. Protocol §3 says "residuals of that instance". | Strict leave-station-out: pool the residuals of the **other two** instances. |
| Consequence | Interval *widths* use the held-out station's past truth. Point predictions, gains and eligibility never do. Widths adapt to the site's error level. Replay coverage: M7 0.84, M8 0.84. | No use of the station's truth at all. But error levels differ by site (NSI vs Nehru Nagar), so coverage is likely mis-calibrated per station: too wide at one, too narrow at another. |

**Recommendation:** keep the protocol reading, and state it in the report. The guard and tests enforce leave-station-out for everything except interval width. If strict leave-station-out is wanted for intervals too, amend before the freeze and use the pooled residuals.

## 4. A low-cost outage no longer removes the baselines (changed, AM-3)

| | Before (v1.0.0) | Now (v1.1.0, as the owner directed) |
|---|---|---|
| Rule | A target hour H existed only if low-cost hour H−1 was stored. | Every CPCB label hour H gets M0, M1, M2 and M2c at its first run; they do not need low-cost data. M3–M8 are issued once hour H−1 is stored. If it is still missing 2 h after H, they are issued as null lines with the reason "low-cost hour … not stored at issuance". |
| Consequence | The 57 November low-cost ingestion-gap hours had no prediction from any model, so A6 was 663 of 720. | A6 measures the pipeline (~100%). The low-cost outage appears where it belongs: source availability, conditional model availability, and in E falling back to M1. |

**Recommendation:** adopt the new rule; it is implemented. The target is always the CPCB label hour, recorded as `target_definition` in each line. The 2 h wait (`lc_wait_hours`) lets a late low-cost hour still be used while its truth is not yet stored (truth arrives at about H+1:20).

## 5. Staleness limits

| | Implemented | Alternative |
|---|---|---|
| Rule | M0 and M1 use the last QA-ok CPCB value with label ≤ H−1 and **at most 24 h old**. M2/M2c use CAMS for hour H, or the latest stored value **within 6 h**. E uses M0 only if it is **≤ 3 h** old. | (a) No limit: always the last value. (b) A tight limit (≤ 3 h) for the M0/M1 model lines as well. |
| Consequence | M0 and M1 stay available through short CPCB outages. Their staleness is recorded (`other_station_age_h`, `stations_offline`) and stratified ("a reference offline"). The operational fallback never offers persistence older than 3 h. | (a) After a multi-day station outage M1 would interpolate days-old values. (b) The baselines would drop out more often, so A1 and A5 would be judged on fewer hours, the hours when the reference itself is unhealthy. |

**Recommendation:** keep the implemented limits. Report the "reference offline" stratum weekly, because it shows how much of M1's performance rests on stale values.
