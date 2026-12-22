# Gate 5: sensor and network health (Kanpur)

**What this is.** This builds on Gate 4's sensor-health work (C6) and reuses its detectors, copied byte-for-byte. It ran offline on the immutable snapshot (G2 `0d3de797…3c20`) plus the iDSS research workbook, kept as a separate source. Seed 20261220.

**Method notes.**
- Low-cost hour *t* is compared with CPCB hour *t+1*; lag 0 was run as a sensitivity check.
- Every score is a deviation statistic, never a fault probability.
- Reproduce: `h2_drift.py` → `h3_aggregator.py` → `h4_summarise.py` → `h5_outputs.py` (about 3 minutes).
- Outputs: `health_results.json`, three Model Lab `anomaly_detection` configs, and `observation_model.md` (per-level signatures, detectors, data needed, blind spots).

## 1. Slow drift

**Setup.**
- Drift grid: 0.25–4 %/day; multiplicative or additive; linear or accelerating; onset 15 Oct (spans the 3-Nov change) or 8 Nov.
- Prevalence: 1 sensor (each of the 6 Aurassure sensors within 2.5 km of CPCB), 10% of the vendor (5 sensors) or 30% (16 sensors).
- 2,760 drifted-sensor cases, Aurassure only: Airveda leaves the registry on 26 Oct.

**How detection is counted.** On unmodified data the residual detector already alarms on about 8% of sensor-days in Oct–Nov, so raw "detected" counts are inflated. I count only attributable alarms: those the unmodified data did not raise.

### Detection and latency

| Drift %/day | (a) residual vs consensus, all targets | (b) Kalman-gain monitor, paired | (c) reference discrepancy, paired | (d) any, paired |
|---|---|---|---|---|
| 0.25 | 0.26 (23 d) | 0.13 | 0.18 | 0.36 (21 d) |
| 0.5 | 0.40 (21 d) | 0.17 | 0.18 | 0.48 (21 d) |
| 1 | 0.59 (21 d) | 0.26 | 0.23 | 0.61 (20 d) |
| 2 | 0.79 (18 d) | 0.37 | 0.42 | 0.83 (18 d) |
| 4 | 0.90 (17 d) | 0.49 | 0.57 | 0.98 (16 d) |

Attributable detection rate; median days to the first alarm in brackets.

### Alarm rates on unchanged sensor-days

| Detector | Unmodified | 30% of vendor drifting |
|---|---|---|
| (a) residual | 8.2% | 9.8% (0.25 %/day) to 19.8% (4 %/day) |
| (b) Kalman gain | about 2.9% | 3.1% |
| (c) reference discrepancy | about 2.9% | 3.3% |
| (d) combined, paired | 12.9% | 20.0% |

With a single drifting sensor, (a) stays at 8.3–8.6%. At 30%, drifting peers pull the consensus, so healthy sensors get blamed.

### What drives detection
- **Shape and kind:** accelerating and multiplicative drifts are caught most easily. For (a), October onset: 0.88 against 0.55 for additive linear.
- **Onset:** after the November onset the rate falls to 0.36–0.59 (October: 0.55–0.88), mainly because only 23 days follow instead of 47.
- **Prevalence:** at 1 %/day, (a) barely moves (0.63 / 0.64 / 0.57 for 1 sensor / 10% / 30%). The real cost of high prevalence is the false blame above.
- **Alignment:** lag 0 versus *t+1* made no consistent difference at daily resolution (12 cases per cell).

### Calibration hides drift
- **Kalman** hides a median 99.2% of a multiplicative drift. Example: 4 %/day from 15 Oct (+117% raw, +361% in the last week) stays +0.5% visible after Kalman, and its CPCB bias moves by 0.3 µg/m³.
- **Rolling 7-day calibration** hides 84.8% (90% in the last week); the same drift stays +8.8% visible, with a 6 µg/m³ bias change.
- **Additive drift** is hidden just as completely.

**Never judge sensor health from calibrated output or from error against CPCB.**

**Why (b) and (c) are weak.** Only 6 sensors are close to CPCB, and the CPCB comparison wanders by about 0.3 log over a few days. Keeping unchanged-sensor alarms near 2% needed wide thresholds (0.61 and 0.56 log). Their tuning and evaluation share the only CPCB period.

## 2. Vendor, iDSS, reference, or the air?

**Detector.**
- Every pair of streams (Airveda, Aurassure, Atmos, CPCB, CAMS) gets a 3-day median step, measured after a frozen 14-day concentration fit.
- I then test which hypothesis explains the pattern: one vendor; all low-cost; all low-cost plus CPCB; CPCB; or CAMS.
- A physical change that every stream sees predicts no pair step.
- Thresholds were fixed in advance (z > 3, step > 0.15 log).

### Injection results
Registry, 12 weekly onsets. Only the 6 windows where the unmodified data did not alarm by themselves are counted.

| Injected change | Any alarm | Correct label |
|---|---|---|
| Aurassure only ×1.3 / ×1.6 | 6/6, 6/6 | 5/6, 6/6 |
| All low-cost ×1.3 / ×1.6 | 3/6, 5/6 | 1/6, 2/6 (rest "CAMS or aggregator") |
| All iDSS incl. CPCB ×1.6 | 4/6 | 0/6 (always "CAMS or aggregator") |
| Physical (every stream ×1.6) | 3/6 | 3/6 stayed quiet |
| None | 0/6 | – |

**Reading the results.**
- **Vendor-specific changes are easy.** Vendors agree within about 0.05 log over 3 days.
- **Changes common to every vendor are harder.** They must be caught against references that wander by about 0.3 log.
- **A change that also reaches CPCB cannot be attributed.** It is mathematically identical to a CAMS change, because CAMS is the only stream outside iDSS. Before 7 Oct (no CPCB) this applies to any all-vendor change.
- **Real-data alarm rate:** 14 of 97 assessable days.

**Timestamp shift of +1 h** (4 onsets).
- One vendor shifted: attributed as vendor-specific 4/4 times, after 2–5 days.
- All low-cost vendors shifted: attributed correctly once (19 Nov); missed twice; partial once.
- CPCB shifted too: invisible by construction.
- False alarms: CPCB pairs alarm on 3/44 (registry) and 5/38 (workbook) unmodified days, and one no-shift control was labelled aggregator-wide. The CAMS pair (30/110) is unusable.

## 3. Candidate events, August–November

| Date | What | Evidence | Likely level |
|---|---|---|---|
| 1–21 Aug | Registry Aurassure 1 h late vs workbook | Identical at +1 h, then at 0 h after 21 Aug | 5/6 |
| Whole period | Registry Atmos about 6 h late | Identical to workbook at +6 h (74%) | 5/6; IST read as UTC suspected |
| 24–26 Sep | Airveda −0.2 log vs everyone | RH 91–100%, reverts 27 Sep, both paths | 2 |
| 6 Sep, 12–15 Sep, 12–13 Oct, 17 Oct | All vendors step vs CAMS | CPCB absent or not yet usable | ambiguous: CAMS or aggregator |
| 14–15 Oct | Registry ≠ workbook, both vendors | Identical share 0.98 → 0.21 / 0.14 the same day; level and noise unchanged | 5/6 delivery path |
| 26 Oct | Airveda leaves live feed | All channels end 05:00 UTC; workbook keeps 51–53 sensors; ratio continuous | 5/6, not 3/4 |
| 31 Oct | Registry "aggregator −0.42" | Absent in workbook | weak; probably reference |
| 3 Nov | +0.55–0.62 log vs CPCB | Below | 1/2 leaning; 5 possible |
| 5–8 Nov | Airveda +0.22 vs Aurassure | Workbook; during smoke | 2 or 4 |
| 29–30 Nov | Atmos −0.22 | One device | 3 |

### 3 November in detail
- **Not an instrument, vendor or ingestion fault.** Both vendors step equally at about 02–03 UTC (Aurassure +0.61 log, Airveda +0.55). The step is identical in the registry and the workbook. The Airveda/Aurassure ratio does not step.
- **An iDSS change is unlikely.** CPCB/CAMS does not step.
- **Points to the air (smoke):**
  - the rise builds over about 12 h;
  - its size varies by hour (0.28–0.73 log) and by concentration (×1.8–2.1);
  - it coincides with upwind fire radiative power rising from 0–6 to 79–217;
  - CPCB's PM2.5/PM10 ratio fell.
- **Against that:** within November the association with fire is weak (ρ = 0.31, p = 0.11) and absent for Airveda.
- **Not established.**

### Timing
- Most sensors near CPCB peak at +1 h; three peak at +2 h.
- `idss-ehaej1m3` peaks nowhere (all correlations ≤ 0.21). It is also decoupled from its own consensus (0.09, against 0.33–0.67 for its neighbours), and the workbook copy behaves the same.
- Likely an instrument or siting problem, not a clock fault. **Needs field verification.**

## 4. Next steps
1. Ask iDSS for change logs covering 21 Aug, 14–15 Oct, 26 Oct and 3 Nov, and for how live-API and workbook hourly values (low-cost and CPCB) are computed.
2. Check the Atmos timezone and the Aurassure +1 h in our parser against raw payloads.
3. Add one stream that does not pass through iDSS, such as the CPCB portal or a vendor dashboard.
4. Use the raw-vs-consensus residual as the primary drift monitor, and down-weight peers when more than 10% of a vendor alarms together.

## Limitations
- The faults are synthetic.
- "Clean" days contain real anomalies.
- The windows after the November onset are short.
- The CPCB detectors rest on 6 sensors over 8 weeks.
- The workbook alignment is approximate.
- Attributions summarise evidence; they do not confirm causes.
