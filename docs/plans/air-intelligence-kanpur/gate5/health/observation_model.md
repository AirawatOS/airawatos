# Observation model: where an anomaly can enter, and how we would tell

Gate 5, Air Intelligence (Kanpur). Data: G2 registry snapshot (sha256 `0d3de797…3c20`), the iDSS research workbook (`1bf9493d…14e5`), `qa_readings` and `sensors`. All of these are read-only. Numbers come from `health_results.json`.

## The chain

A number we store has passed through eight levels:

**air (1) → environment around the optical cell (2) → instrument (3) → vendor firmware/cloud (4) → iDSS (5) → AirawatOS ingestion (6) → our models (7).**

The CPCB reference (8) has its own instrument. It also reaches us through iDSS.

Three facts shape what we can and cannot observe:
- Both low-cost vendors (Airveda, Aurassure), the single Atmos device and the CPCB stations all reach us through iDSS.
- CAMS is the only stream that does not pass through iDSS. It is a regional model with one value for the whole city.
- iDSS gives us two delivery paths: the live API, which feeds the registry, and the historical research workbook. A difference between the two paths separates level 5/6 from levels 1–4. It cannot separate 5 from 6.

**General rule.** A change at one level appears in every stream below that level and in no stream above it. Comparisons between streams therefore point to the highest level that every affected stream shares.

## The eight levels

### (1) Physical pollution
- **Signature:** every stream moves together, including CPCB and CAMS. Ratios between streams stay stable. Changes are gradual, follow the weather and meteorology, and differ in shape between sites.
- **Detector:** pair-step attribution (`attribute_day`). A physical change predicts no step in any pair, so the label is "none". The level change itself is reported as context (`L1_physical`).
- **Data:** CPCB, CAMS, ERA5 boundary-layer height and humidity, fire radiative power (FRP).
- **Unobservable:** aerosol composition and size distribution. We have no chemistry or particle-sizing data.
- **Caveat:** low-cost sensors respond non-linearly to concentration. In about half of the injected trials, a ×1.6 change seen by every stream still produced a pair step: 3 of 6 windows with no real alarm already present (unconfounded) in the registry.

### (2) Environmental effects on measurement
Humidity growth, aerosol type (for example smoke compared with dust) and temperature can change how an optical sensor responds, while the reference does not change.
- **Signature:**
  - The ratio of low-cost to CPCB moves with humidity or aerosol type.
  - Every unit of a vendor that shares the same optics moves in the same direction. Vendors can move by different amounts.
  - The effect depends on hour and concentration, and reverts when conditions revert.
- **Detectors:**
  - C6 RH-response detector (per sensor).
  - Vendor-vs-vendor pair steps that coincide with saturated humidity.
  - Correlation of the low-cost/CPCB ratio with FRP or with relative humidity.
- **Data:** sensor RH (Airveda RH is capped at 98%), ERA5 RH (available about 5 days late), FRP.
- **Unobservable:** the sensors' internal humidity corrections, particle size, and refractive index.
- **Evidence in this dataset:**
  - 24–26 Sep: Airveda fell 0.19–0.24 log relative to Aurassure, Atmos and CAMS during a saturated spell (RH 91–100%). It reverted by 27 Sep. Both delivery paths show it.
  - 3 Nov: see the separate section below.

### (3) Individual instrument
- **Signature:** one sensor moves away from its leave-self-out network consensus while its neighbours do not. Breadth across the vendor is low.
- **Detectors:** the C6 battery (frozen, clipping, spike, bias, drift, gain change-point, delay), plus (a) the raw-vs-consensus residual drift detector. Where a CPCB station is close, add (b) the Kalman gain-trajectory monitor and (c) the reference-discrepancy monitor.
- **Data:** peers of the same vendor. For (b) and (c), a CPCB station within 2.5 km; only 6 sensors qualify.
- **Unobservable:** the internal state of the device (fan, laser age, flow rate). Drift common to 30% of a vendor contaminates the consensus; see the report.
- **Verification case `idss-ehaej1m3` (Aurassure, 1.75 km from Nehru Nagar):**
  - It has no lag peak against CPCB. Its correlation of hourly changes with CPCB is at most 0.21 at any lag.
  - Against its own consensus, its correlation at lag 0 is 0.09. Other sensors near CPCB score 0.33–0.67.
  - Its level correlation with CPCB (t+1) is 0.33.
  - QA flags 92 out-of-range hours, 383 humidity-at-cap hours and 52 repeat hours.
  - The workbook copy behaves the same way, so ingestion is not the cause.
  - Reading: the sensor looks decoupled from local air (instrument or siting), not offset in time. This is not confirmed: it needs a field check or vendor diagnostics.

### (4) Vendor firmware or processing
- **Signature:** every unit of one vendor steps together, often within the same hour. The step shows against the other vendor, Atmos, CPCB and CAMS, and it persists.
- **Detectors:**
  - Pair-step attribution (`vendor_wide:<v>`).
  - The timing monitor on vendor-vs-vendor pairs (a vendor-specific clock change).
- **Data:** at least two vendors present at the same time. Since 26 Oct only Aurassure and Atmos remain in the registry, so Airveda in November is visible only in the workbook.
- **Unobservable:** vendor release notes and raw device payloads.
- **Injection test:** a ×1.3 Aurassure step was labelled vendor-wide in 5 of 6 unconfounded registry windows. A ×1.6 step was labelled correctly in 6 of 6.

### (5) Shared aggregation through iDSS
- **Signature:** every iDSS stream changes together:
  - in level: all low-cost vendors move against CAMS, and also against CPCB if CPCB is unaffected;
  - in timing: every vendor-vs-CPCB lag shifts while vendor-vs-vendor lags stay the same;
  - or in delivery: one stream disappears from one path but not the other.
- **Detectors:**
  - Pair-step attribution (`aggregator_wide_lowcost` / `aggregator_wide_incl_ref`).
  - The timing monitor.
  - Registry-vs-workbook value identity per vendor per day.
- **Data:** at least two vendors, CPCB, CAMS, and the workbook.
- **Unobservable:**
  - With CAMS as the only stream outside iDSS, "every iDSS stream moved, including CPCB" is mathematically identical to "CAMS moved". The attribution reports this as ambiguous by design.
  - The same holds before 7 Oct (no CPCB) for any change common to all low-cost vendors.
  - Separating these needs an independent path: the CPCB portal directly, or vendor dashboards.
- **Evidence in this dataset:**
  - 14–15 Oct: the registry and the workbook stopped carrying identical values for both vendors on the same day. The share of identical hourly values fell from 0.98 to 0.21 (Aurassure) and from 0.98 to 0.14 (Airveda). Level and noise did not change.
  - 26 Oct: Airveda disappeared from the registry.

### (6) AirawatOS ingestion
- **Signature:** the registry differs from the workbook for the same sensor and hour, with the workbook internally consistent. Typical forms are a constant time offset, a stream that stops, or windowing differences.
- **Detectors:**
  - Registry-vs-workbook identity per vendor per day, at offsets −7…+7 h.
  - Lag profiles against workbook streams.
  - Changes in provenance fields (`obs_window_stated`, `samples`).
- **Data:** the workbook (a separate source, never pooled) and ingestion provenance.
- **Unobservable:** whether a registry-only difference comes from the iDSS live API (level 5) or from our parser (level 6). Telling them apart needs raw API payloads or ingestion logs.
- **Evidence in this dataset:**
  - The registry Atmos series sits about 6 h late. It is identical to the workbook at +6 h (74% of hours equal; change correlation 0.975), while the workbook's Atmos is aligned with its Aurassure. This pattern fits IST being read as UTC; that is not confirmed.
  - Registry Aurassure was 1 h late compared with the workbook until 21 Aug: 100% identical at +1 h, then at 0 h after 21 Aug.
  - The registry Airveda stop on 26 Oct (05:00 UTC), with every channel ending in the same hour.

### (7) Analytical model error
- **Signature:** errors in the output that the inputs do not explain. Examples:
  - adaptive calibration absorbing a real change;
  - the consensus being dragged by faulty peers;
  - the concentration adjustment misreading a non-linear response as a step.
- **Detectors:**
  - Keep health evidence (raw-vs-consensus, raw-vs-reference) separate from the corrected concentration.
  - Measure concealment by comparing with a counterfactual where no fault is injected.
  - Compare models on a common evaluation population.
- **Unobservable:** truth itself. Only synthetic injections give us ground truth.
- **Evidence in this dataset:**
  - Kalman calibration hides 99.2% of a multiplicative drift; the rolling 7-day calibration hides 84.8%.
  - With 30% of a vendor drifting at 4%/day, the share of unchanged sensor-days that alarm rises from 8.1% to 19.8%.

### (8) Reference instrument uncertainty
- **Signature:** CPCB moves against CAMS and against every vendor, while the vendors and CAMS stay quiet among themselves. The spread between the three stations widens. The same reference station gives different values on different paths.
- **Detectors:** `reference_side:cpcb` in the attribution, station spread, and registry-vs-workbook identity for CAAQMS.
- **Data:** the three CAAQMS stations (from 7 Oct only), CAMS, and the workbook.
- **Unobservable:** CPCB calibration and audit logs, and how CPCB data are averaged before reaching iDSS.
- **Evidence in this dataset:**
  - Registry and workbook CPCB hourly values agree exactly in only 16–32% of hours at the same label (change correlation 0.63–0.78). The two paths therefore window the reference differently.
  - In the registry, the low-cost/CPCB lag peaks at +1 h. In the workbook it lies between 0 and +1 h. Part of the "+1 h" is a property of how the registry treats CPCB time, not of the sensors.

## Event: 3 November (common step)

| Level | Evidence | Verdict |
|---|---|---|
| 3 instrument | 44 Aurassure and 43 Airveda sensors show a clear step | ruled out (too broad) |
| 4 vendor | Airveda/Aurassure ratio has no step on 3 Nov (hourly 0.65–1.0; vendor pair quiet); a smaller Airveda-relative rise (+0.22 log) follows on 5–8 Nov (workbook) | ruled out for the step |
| 6 ingestion | Step identical in registry (+0.61 log, 03 UTC) and workbook (+0.62, 03 UTC) | ruled out |
| 8 reference | CPCB/CAMS: no step (variance explained 0.03) | unlikely |
| 5 iDSS processing | Two vendors move together, partly Atmos too (+0.29) | possible |
| 1/2 aerosol/smoke | Upwind FRP 50–150 km rose from 0–6 to 79–217 on 3–5 Nov | leaning |

**The case for 1/2** rests on four observations:
- The ratio climbs over about 12 h; it is not a single-hour switch.
- The step size varies by hour of day (0.28–0.73 log) and by CPCB concentration band (×1.8–2.1).
- The daily ratio tracks FRP over 8 Oct–30 Nov (Spearman 0.79). Within November alone the association is weak (0.31, p = 0.11) and absent for Airveda.
- CPCB's PM2.5/PM10 fell (0.56 → 0.50), while Aurassure's did not (0.55 → 0.54).

**Not established.** Settling this needs an iDSS change log, or data from outside iDSS.

## Event: 26 October (Airveda leaves the live feed)

- **The cut:** at 05:00 UTC the final hour still had 51 Airveda sensors reporting (median 47.5 per hour the day before). Every channel ends at once.
- **The workbook continues:** 51–53 Airveda sensors per day.
- **The instruments were not affected:** in the workbook, the Airveda/Aurassure ratio continues across the cut (−0.32 before, −0.32 after).
- **No wider outage:** Aurassure, Atmos and CPCB hour counts were unchanged.

**Verdict:** a level 5 or 6 delivery event, not a level 3 or 4 fault. Whether the live API or our ingestion dropped the rows cannot be decided offline.
