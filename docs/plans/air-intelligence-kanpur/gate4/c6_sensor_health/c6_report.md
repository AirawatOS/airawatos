# C6: sensor health and fault detection (kept separate from calibration)

**Questions.** (1) Do small, explainable detectors find sensor faults at acceptable false-alarm rates? (2) Can adaptive calibration hide a slowly developing fault?
**Data.** `G2_sensor_hour.parquet`, sha256 `0d3de797…b2f3` (verified). Seed 20261220. Files were only read; faults were injected into in-memory copies.
**Reproduce.** `aq-venv/bin/python -W ignore run_c6.py` (about 2 minutes). Uses `detectors.py` (c6-detectors-1.0.0) and `c6_data.py`.

## Method
- **Residual.** log(sensor+10) − log(consensus+10). The consensus is the median of the sensor's QA-ok peers on the same network at the same hour, with the sensor left out. CPCB is never used in it. Every detector is causal: an alarm at hour t uses only data up to t.
- **Detectors**, by time scale:
  - Hour: gap/completeness, frozen, spike (Hampel test).
  - 6–72 h: delay (lagged correlation), clip (plateau at the window maximum while neighbours move), replay (each day compared with every earlier 24-h stretch of every sensor), bias (24-h median vs the previous 14 days).
  - 3–14+ days:
    - drift: 7-day residual vs a baseline 14–35 days earlier, plus a same-sign slope. Alarms are withheld when consensus concentration changed more than 2×.
    - RH response: residual slope on humidity excess.
    - gain change-point: log-log gain vs consensus, minus the regional median.
    - common-mode: network vs CPCB or CAMS, concentration-adjusted, then labelled transient or persistent.
    - calibration-parameter monitor: calibration gain minus the regional term.
- **Thresholds.** The smallest value giving ≤2% alarmed clean sensor-days in Aug–Sep. FAR below is the Oct–Nov hold-out.
- **Clean sensors.** 38 (30 Airveda, 8 Aurassure): <8% suspect/reject hours, no frozen or out-of-range flags. Evaluation population: 2,643 sensor-days, hash `sha256:f3975464…f710`.
- **Injection.** For each fault type × magnitude: 2 replicates × 10 sensors, random onsets between 22 Aug and 30 Nov.
- **Metrics.**
  - Recall: per event, an alarm from the target detector between onset and end + 24 h.
  - Chance: recall expected from the FAR alone over the same days.
  - Precision: per sensor-day, at 2–10% prevalence.
- **Scores are deviation statistics, not probabilities of fault.**

## Injection results

| Fault | Magnitudes | Recall | Chance | Precision | Median TTD | FAR |
|---|---|---|---|---|---|---|
| missing | 6 h / 48 h / 40% over 72 h | 1.00 / 1.00 / 1.00 | 0.27–0.64 | 0.04–0.09 | 2 h / 2 h / 18 h | 0.225* |
| delay | 2 / 4 / 6 h | 0.68 / 0.90 / 0.74 | 0.01 | 0.38–0.43 | 69–95 h | 0.001 |
| frozen | 6 / 12 / 48 h | 1.00 (all) | ≤0.02 | 0.42–0.66 | 4 h | 0.005 |
| clip | 10 / 25 / 50% of hours | 0.95 / 1.00 / 1.00 | 0.35 | 0.58–0.67 | 71–87 h | 0.029 |
| replay | noise 0 / 3 / 10% | 0.49 / 0.42 / 0.07 | 0.02 | 0.48 / 0.44 / 0.11 | 32 h | 0.007 |
| spike | ×2.5 / ×5 / ×10 | 0.07 / 0.03 / 0.47 | 0.01 | 0.03–0.27 | 0 h | 0.011 |
| bias | ×1.15 / ×1.3 / ×1.6 | 0.11 / 0.10 / 0.72 | 0.17 | 0.05 / 0.03 / 0.30 | 1–3 d | 0.023 |
| drift | 0.5 / 1 / 2 %/day | 0.56 / 1.00 / 1.00 | 0.85 | 0.26 / 0.40 / 0.58 | 22 / 17 / 11 d | 0.059 |
| RH response | +30 / 60 / 120% at RH 100 | 0.06 / 0.32 / 0.89 | 0.47 | 0.02 / 0.14 / 0.57 | 0.7–7 d | 0.029 |
| gain change | ×1.3 / ×1.6 / ×0.6 | 0.32 / 0.71 / 0.29 | 0.02 | 0.12–0.37 | 6–9 d | 0.001 |

\*The missing-data FAR is real gaps: 22% of clean sensor-days have a gap of 3 h or more.

**Other runs.**
- **Same fault in many sensors.** A ×1.6 bias in 10%, 30% and 50% of Airveda sensors at once: bias recall fell 0.25 → 0.18 → 0.06, because the faulty sensors contaminate the consensus.
- **Mixed run.** Ten different faults with one onset: 7/10 found. Replay at 3% noise, spike ×5 and bias ×1.3 were missed.
- **Whole-network faults.** The threshold was 0.6 log, chosen so that ≤10% of real network-days alarm.
  - Recall: 8/24 overall. Persistent ×1.6: 3/6. Transient ×1.5: 3/6. ×1.3: 2/12.
  - Transient/persistent label correct in 6 of 8 detections.
  - The peer-based bias detector flagged only 5–14% of the affected sensors. A consensus-based detector cannot see a common-mode fault.

## Real data
- **Frozen.** 885 of 1,117 QA-frozen hours are also alarmed. `idss-2tukqgkk` dominates (33 sensor-days), and its RH channel is flat-lined on 30 days.
- **PM10 clipping.** The detector finds 36 of the 46 sensors QA marks as capped at 1000 µg/m³. It also flags lower plateaus (median value at alarm 249), so the fixed-value QA rule should stay. The RH version was too noisy to use.
- **Replay.** 21 day-matches with correlation ≥0.97. Every source is another sensor, 4–46 days earlier. This is about the clean alarm rate, so none are confirmed without inspection.
- **Delay.** 7 sensors show a recurring ±1 h best lag. Possibly hour-start vs hour-end labelling; worth checking upstream.
- **Network glitches.** 13 h (Aurassure) and 16 h (Airveda) where the network median jumped while the reference did not. Example: 2026-08-13 23:00, when the whole network dropped about 10× for one hour.
- **2026-11-03 step.**
  - Against CPCB (concentration-adjusted) the common-mode score is +0.37 on 3 Nov and +0.52 to +0.64 on 4–7 Nov. It alarms on 5 Nov with breadth 1.0, labelled **persistent: regime change in network response**, not a transient network anomaly. Against CAMS it alarms on 3 Nov, also persistent.
  - At matched CPCB levels (60–110 µg/m³), Aurassure/CPCB went from 1.92 to 4.30.
  - The single Atmos device (another vendor) rose from 1.11 to 1.82.
  - Sensor RH did not rise (74% → 72%), and CPCB shows no step (76–106 µg/m³ daily on 2–9 Nov).
  - Caveat: CPCB/CAMS fell from 1.00 to 0.65, so some of the shift may sit on the reference side.
  - Likely meaning: optical sensors from more than one vendor changed how they respond, either through a change in aerosol type or a shared ingest/unit change. This analysis cannot tell which.

## Key question: can adaptive calibration hide a developing fault? **Yes.**
Setup: 6 Aurassure sensors within 2.5 km of CPCB. Drift was injected into the raw readings, and calibrated output was compared with a no-fault counterfactual.

| Drift (onset) | Injected | Visible after Kalman | Visible after rolling 7-d | Visible after fixed 14-d | Residual-drift detector | Kalman-gain monitor @2% FAR |
|---|---|---|---|---|---|---|
| +1%/d (21 Oct) | +20.5% | +0.2% | +2.1% | +18.5% | 6/6, 16 d | 1/6 |
| +2%/d (21 Oct) | +41% | +0.3% | +3.8% | +37% | 6/6, 15 d | 1/6 |
| +1%/d (8 Nov) | +11.5% | +0.15% | +2.6% | +10.8% | 2/6, 17 d | 1/6 |
| +2%/d (8 Nov) | +23% | +0.3% | +4.8% | +21% | 6/6, 14 d | 1/6 |
| −1%/d (8 Nov) | −11.5% | −0.2% | −3.3% | −10.8% | 6/6, 14 d | 1/6 |

- **Concealment.** Kalman calibration absorbs more than 98% of the drift; its bias against CPCB moves only 0.1–0.2 µg/m³. Rolling refit absorbs about 85–90%. Error against CPCB therefore cannot reveal the fault.
- **Calibration accuracy without a fault** (4,166 common hours from 28 Oct, reproduced by the Model Lab scorer):

  | Method | MAE (µg/m³) | Bias (µg/m³) |
  |---|---|---|
  | Kalman | 11.6 | +0.4 |
  | Rolling 7-d | 17.8 | +6.2 |
  | Fixed 14-d | 76.2 | +74.3 |
  | Raw | 197.0 | +197.0 |

  Fixed calibration fails because of the 3 Nov regime change.
- **The raw-vs-consensus residual detects the drift.** 26 of 30 scenarios were found within 14–17 days.
- **Gain-trajectory monitoring detects drift only at a cost.** Clean gains roughly halved, unevenly, after 3 Nov:

  | Kalman-gain threshold | Clean sensor-day alarm rate | Drift scenarios detected |
  |---|---|---|
  | 0.76 log | 1.2% | 5/30 |
  | 0.5 log | 3.9% | 12/30 |
  | 0.2 log | 11.5% | 29/30 |

  The rolling-gain monitor behaves similarly. The drift is in the parameter trajectory, but with 6 paired sensors over 7 weeks this monitor cannot work at a 2% false-alarm rate.
- **Separate outputs.** Corrected concentration is in `c6_corrected_concentration.parquet`. Degradation evidence (gain trajectories, residual scores, alarm days) is in `c6_degradation_evidence.json`.

## Findings
1. Frozen, missing, clipping and delay faults are found reliably at ≤3% FAR.
2. Level faults need large magnitudes: bias ×1.6 at daily resolution, spikes about ×10 at hourly resolution. Data labelled clean already contain real excursions of 5× or more.
3. Drift of ≥1%/day is detected, but the hold-out FAR is 5.9% (10.3% without the concentration guard).
4. Adaptive calibration hides drift. Health monitoring must use raw-vs-consensus residuals, separate from calibration.
5. Common-mode faults need external references. With 3 CPCB stations plus CAMS, only network shifts of about 1.6× or more are detectable. The 3 Nov step is classified as a persistent regime change.

## Limitations / NOT established
- The faults are synthetic and their shapes are my choice. There are no labelled real faults.
- Clean sensors contain real anomalies, so FAR mixes true and false alarms.
- Thresholds were tuned on Aug–Sep, which overlaps the injection period.
- Replay is tested only on complete UTC days.
- Calibration results come from 6 Aurassure sensors over 7 weeks that include a regime change. Airveda has no data after 26 Oct.
- Not established: the cause of the 3 Nov step, the ±1 h lags, whether any real replay exists, or any probability of fault.
