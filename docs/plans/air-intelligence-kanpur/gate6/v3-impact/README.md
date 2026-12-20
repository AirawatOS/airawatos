# Impact of the restored Airveda data on the frozen P1 configuration (2026-12-20)

**Question:** iDSS restored Airveda (26 Oct → 20 Dec recovered, 53,780 readings). The recovered November values differ from the research export: r 0.978, only 2.7% identical, median |Δ| 7.5 µg/m³. Do the frozen models and eligibility rules need to change before P1?

**Method:**
- New immutable snapshot `aq-snap-v3-airveda-restored-20261220`: 256,457 sensor-hours (v2 had 182,824), with 47,165 QA-ok Airveda hours from November on. Hashes are in `v3_SHA256SUMS`.
- The **frozen** P1 runner was replayed hour by hour over 15 Oct – 30 Nov, with leave-station-out, and scored on November.
- No parameter changed.

| Model | v2 MAE | v3 MAE | v3 bias |
|---|---|---|---|
| M0 persistence (at station) | 12.0 | 11.9 | −0.1 |
| M1 CPCB interpolation | 30.7 | 30.7 | +5.2 |
| M2c CAMS corrected | 30.7 | 30.6 | −7.8 |
| M5 static calibration | 42.7 | 56.0 | +44.8 |
| M6 adaptive, all anchors | 43.6 | 35.2 | +8.9 |
| **M7 eligibility-aware** | 26.9 | **28.0** | −3.8 |
| **M8 calibrated spatial** | 25.3 | **25.5** | −12.4 |

**Acceptance criteria A1–A6 all still pass.** By station (M7 vs M1): FTI 24.0 vs 29.5; Nehru Nagar 36.4 vs 36.3; NSI better.

| Paired comparison (24 h-block bootstrap) | v2 | v3 |
|---|---|---|
| M7 − M1 | −3.8 [−7.0, −0.1] | **−2.7 [−5.8, +0.7]** (not significant) |
| M8 − M7 | −1.7 [−2.9, −0.6] | **−2.5 [−4.1, −1.1]** (inconclusive against the 2 µg/m³ threshold) |

**Interpretation:**
- **M7 and M8 are stable** under the restored data.
- **M6 improves.** More anchors dilute the faulty anchor, which is consistent with the eligibility findings.
- **M5 degrades,** as expected for one-off calibration across the 3 November regime change.
- The advantage of calibrated sensors over CPCB-only interpolation is **smaller and no longer significant** retrospectively. P1's prospective data is needed to settle it.

**Decision proposed:**
- **No protocol amendment.** Models, eligibility rules (v1.1), weights, thresholds and acceptance criteria are unchanged.
- The protocol cites **v3** as the retrospective reference.
- The API-vs-snapshot divergence for Airveda (from 14–15 Oct) is recorded as a known data property and an open question for iDSS. P1 uses the API values only, which is what is available live.
