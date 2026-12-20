# Calibration eligibility — specification (rules `eligibility-rules-1.0.0`)

Air Intelligence, Kanpur, Gate 5. Code: `eligibility.py` (the rules) and `run_experiments.py` (the experiments).
The rules were frozen on 2026-10-31 data before any November run.

## Purpose

Each day, decide for every sensor what part it may play in calibration:
- anchoring the network calibration;
- receiving a calibration;
- feeding spatial estimation.

The decision must be explainable and must use only past data. It replaces hand exclusion: in C5 the suspect anchor `ehaej1m3` was removed by hand.

## Unit of assessment

One assessment per **sensor × UTC day D**. Each assessment holds:

| Field | Content |
|---|---|
| `class` | one of the eight classes below |
| `reasons[]` | plain-language reasons for the class |
| `evidence{}` | the numbers behind the class |
| `window_utc` | `[D−168 h, D−1 h]` |
| `rules_version` | the version of these rules |

## Availability (no leakage)

- Everything uses data up to **D−1 23:00 UTC** only.
- No CPCB value labelled on day D is ever used for day D.
- A low-cost/CPCB pair (t, t+1) counts as available at t+1.
- The evidence window is the 7 days before D.
- Detectors are causal. They are reused unchanged from `gate4/c6_sensor_health/detectors.py` (`c6-detectors-1.0.0`).
- Peer consensus is the leave-self-out median of QA-ok **low-cost** peers of the same vendor. CPCB is never used as a peer.
- When a station is held out for evaluation, its CPCB data and every anchor near it are removed before the rules run. The consistency check is recomputed without them.

## Alignment

- **Primary:** low-cost hour t is paired with CPCB hour t+1. Lag correlation peaks at +1 h for 8 of 9 Aurassure sensors and 5 of 8 Airveda sensors.
- **Sensitivity:** lag 0.

## Tuning period

| Rules | Data used to set them |
|---|---|
| Health and peer-ratio rules | 1 Aug – 31 Oct 2026 |
| Reference rules | 7 – 31 Oct 2026 (CPCB starts on 7 Oct) |

- Thresholds were set from physical reasoning and from Aug–Oct distributions. Those distributions are recorded in `eligibility_results.json → threshold_evidence_aug_oct`.
- The local-variation scale comes from C8: about 0.28 log, 1 SD.
- C6 detector defaults are used as they are.
- **No November data and no November metric was looked at while setting a threshold.**
- **The rules were not set blind.** The author knew from C3, C5 and C8 that `ehaej1m3` was suspect. The rules contain no sensor identifiers; which sensors fail is decided by the data.

## Classes and permissions

| Class | May anchor | May receive vendor-pooled calibration | May feed spatial estimation |
|---|---|---|---|
| `reference_anchor` (CPCB, at least 12 QA-ok hours on D−1) | yes (it is the reference) | — | (reference-only interpolation) |
| `anchor_eligible` | **yes** | yes | yes |
| `spatial_eligible` | no | yes | yes |
| `transfer_eligible` | no | yes | no |
| `observation_only` | no | no | no |
| `restricted` | no | no | no |
| `suspected_faulty` | no | no | no |
| `insufficient_evidence` | no | no | no |

What each restrictive class means in practice:
- **`observation_only`:** health is fine, but the vendor has no anchor-eligible sensor today. There is no physical calibration path, so the data is shown as relative or indicative only.
- **`restricted`:** the data is kept but has no calibration role. It is shown with a caveat.
- **`suspected_faulty`:** an inspection case (through the service workflow, case and Task Inbox). **This is not a confirmed fault, and the scores are not fault probabilities.**

## Rules, applied in order (first match wins)

### 0. CPCB
- `reference_anchor` if the station has at least 12 QA-ok hours on D−1.
- Otherwise `insufficient_evidence`.

### 1. `insufficient_evidence`
- Fewer than 72 QA-ok hours in the 7-day window; or
- no vendor peer consensus: fewer than 5 peers, or fewer than 24 residual hours.

### 2. `suspected_faulty`
- |median log(sensor / vendor peers)| > log 3 (beyond ×1/3 to ×3; about 4 local SD); or
- at least 48 h frozen (C6 frozen detector: run of at least 4 h).

### 3. `restricted`, if any of:
- |peer ratio| > log 2;
- at least 12 frozen hours;
- at least 1 clipping-alarm hour;
- more than 25% of reported hours QA suspect or reject;
- more than 10% spike hours (C6 Hampel, k = 6, floor 0.5 log).

### 4. Health OK. Then:

**Level instability** (blocks spatial and anchor use):
- at least 24 h of bias alarm (C6 `detect_bias`); or
- a drift alarm in the window (C6 `detect_drift` with concentration guard); or
- at least 24 h of gain change-point alarm (C6, net of the regional term).

**Timing against peers** (blocks spatial and anchor use):
- at least 6 h of C6 delay alarm.

**Anchor checks.** All must pass:

| Check | Requirement |
|---|---|
| Distance | ≤ 2 km from a CPCB station that is not held out |
| Reference data | the reference has at least 72 QA-ok hours in the window |
| Pairs | at least 72 QA-ok (t, t+1) pairs |
| Peer ratio | ≤ log 1.6 |
| Timing against the reference | the best lag of Δlog(LC_t) against Δlog(CPCB_{t+L}), for L = −3…+3, is 0 or +1 h, with correlation ≥ 0.2 |
| Consistency | the median log(LC_t/CPCB_{t+1}) is within 0.5 log of the median of the other same-vendor candidates that pass health. Leave-one-out, same day, so the 3 Nov network-wide step cancels. If there is no other candidate, this check cannot be verified and the reason says so. |

**Class:**
- All anchor checks pass → `anchor_eligible`.
- Otherwise, no level instability or timing alarm → `spatial_eligible`.
- Otherwise → `transfer_eligible`.

### 5. Vendor without an anchor
- If a vendor has no `anchor_eligible` sensor that day, its `spatial_eligible` and `transfer_eligible` sensors become `observation_only`.

## Network gain (vendor-pooled calibration)

- **Gain:** log gain = median over QA-ok pairs log(LC_t / CPCB_{t+1}) from the anchor set, using pairs available in the 7 days before D.
- **Minimum:** at least 24 pairs.
- **Carry-forward:** if a day has no gain, the last gain is carried forward for up to 3 days.
- **Calibrated value:** LC / gain.
- **Eligibility-gated gain:** the anchor set is the day's `anchor_eligible` sensors.

## Robust alternatives compared (experiment c)

These are computed over all candidate anchors, without gating:
- median of per-anchor medians;
- Huber M-estimate (k = 1.345, MAD scale);
- 20% trimmed mean;
- reliability-weighted mean.

The reliability weight is continuous and does not gate:

> w = ok-fraction × exp(−½(peer/0.28)²) × (1 − frozen/48) × (1 − 5·spike) × (1 if best lag ∈ {0, 1} else 0.5) / (1 + level-alarm-hours/24)

The weights are **not probabilities**.

## Known limitations of the rules

- There are only 3 reference stations and 6 November anchors, 3 of them at one co-location site. The consistency check therefore leans on that site.
- Rules that need a reference can only be checked from 7 Oct.
- Replay detection (C6) is not included, because it is expensive. C6 found no replay among the anchors.
- Thresholds were not optimised. They are a priori and frozen, and have not been validated against confirmed maintenance outcomes, because none exist.
