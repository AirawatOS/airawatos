# Gate 8 research plan: where does independent field verification give the most value?

**Status:** offline and experimental. It reads one immutable snapshot and contacts no server. Nothing here is officer-facing and nothing is routed. It builds on C8 §5 (the inspection ranking), C6/Gate 5 health, the Gate 5 eligibility work, the Gate 6 field-inspection protocol (blind design) and campaigns F1–F5. It informs roadmap item 11 (`inspection-priority`).

**Data:** `aq-snap-v3-airveda-restored-20261220`: G2 hourly sensor rows (Aug 1 – Dec 20, with Airveda restored for November), G3 res-8 cells (1,256 AOI cells), sensors. The sha256 of each file is in `manifest.json` and is copied into every results file. KMC ward polygons come from the matching source folder, and are used only for the exposure proxy.

**Conventions:**
- Low-cost hour *t* is paired with CPCB label *t+1*.
- Labels are used as stored (UTC). No IST→UTC re-binning.
- Atmos is excluded. Only Airveda and Aurassure are low-cost inputs.
- iDSS QA/QC/Event labels are unverified and never used as truth.

## 1. Five purposes, five value functions

A field visit is bought for one of five different reasons. Each has its own objective, so a single "priority score" would mix things that should not be traded against each other silently.

| | Purpose | What a visit buys | Value function (what we maximise) | Truth available offline? |
|---|---|---|---|---|
| (a) | Sensor inspection & maintenance | a faulty instrument found and repaired | **fault-days avoided** = Σ over faults of (days from onset to discovery), lower is better; per visit and per km | synthetic faults injected into real series |
| (b) | Independent pollution measurement | a check of the map where it is least trustworthy | (b1) **expected map error at the visited site** (verification value); (b2) **reduction of map error elsewhere** (information value) | leave-sensor-out on real weeks |
| (c) | Pollution-source investigation | a local source found | **probability the top-ranked locations contain the source** × exposure; penalty for sending teams to instrument faults | synthetic plumes + instrument distractors |
| (d) | Reference-instrument placement | a permanent anchor | map variance reduction (uniform or exposure-weighted) **and** calibration coverage; robustness to L | model-based (GP) + 4-week hidden-sensor check |
| (e) | Verification of interventions | an effect measured | **power to detect a given reduction at fixed false-positive rate** (design only) | pseudo-interventions on real series |

## 2. Candidate factors

| Factor | Operationalised as | Used for |
|---|---|---|
| Estimate uncertainty | GP/kriging predictive SD (C8 covariance, L = 9 km); distance to the nearest eligible sensor; split-conformal 80 % width (P1 quantile rule, Mondrian by distance bin) | b, d |
| Abnormal sensor behaviour | causal daily health features: missing share, frozen hours, offset shift vs own baseline, day-to-day instability, timing (peer correlation at a shifted hour), decoupling, noise; eligibility proxy | a, c (distractor penalty) |
| Pollution severity | previous-week neighbour-based level at the site | b, c |
| Population exposure | **No population layer exists locally.** A labelled **proxy** is used instead: 1 / area of the KMC ward containing the point. Wards are delimited for roughly equal population, so smaller wards are denser. It covers only 29 % of AOI cells (the municipal area). **Dataset needed:** `demographics.population` per H3 cell (GHS-POP). The `population-ghsl` driver exists but needs network access, so it was not run. | b, c, d |
| Proximity to reference | calibration anchor (≤ 2 km of CPCB); calibration coverage | a (relevance), d |
| Inspection cost | straight-line closed tour from a placeholder depot (network centroid); a daily km budget | a |
| Expected information gain | (a) Bernoulli entropy of a learned fault probability; (b/d) GP variance reduction | a, b, d |

## 3. Algorithms compared

1. **Simple rule-based ranking.** (a) Tiers: offline/frozen > large offset or missing > timing/decoupling/noise. (b) Farthest from any observation. (c) Largest excess.
2. **Weighted multi-criteria score (MCDA).** (a) The C8 weights; an extended 7-term version; Dirichlet weight sensitivity (concentration 4 × 7). (b) GP SD + severity + exposure. (c) Excess, persistence, time-of-day structure, health and exposure. (d) Variance + coverage + exposure.
3. **Model-based / expected information gain.** (a) A logistic fault probability trained on Aug–Sep injections, used as expected finds (top-p) or as entropy (EIG). (b, d) Greedy GP variance reduction (uniform and exposure-weighted). (c) A matched filter (likelihood-ratio map with a 1.5 km kernel).
4. **Budget-constrained route.** (a) k = 5 visits/day, prize-collecting greedy (score / (1 + added km)) under 40 / 60 / 80 km per day.
5. **Baselines:** random; round-robin; an oracle where one is computable.

## 4. Experiments

- **A (maintenance).**
  - Setup: 56-day timelines from 8 Oct; Poisson fault arrivals at 0.5/day; seven fault types (offline, frozen, gain step, gain drift, timing ±1–2 h, noise, siting offset).
  - Repair on discovery. Field detection follows an explicit assumption table.
  - A 14-day cooldown. Known outages (no data for more than 7 days at the start) go to a remote-ticket queue for every policy.
  - Scale: 60 replicates per policy, with the same faults per seed across policies (paired).
  - Metrics: found share, median time-to-detection, fault-days, visits per find, share of visits on real anomalies, km/day.
  - Extras: k sensitivity (2/5/10); weight sensitivity; real-data weekly rank stability (Kendall τ, top-10 overlap).
  - **Feedback bias:** a model retrained weekly on its own field outcomes, greedy vs blind mix (40 % random controls).
- **B1 (where is the map wrong?).** Over 11 weeks (5 Oct – 20 Dec), each in-AOI eligible sensor gets an M8 leave-site-out error. Each predictor is scored by Spearman with the realized error and by top-10 capture (0 = random, 1 = oracle). The conformal 80 % coverage is checked.
- **B2 / D3 (value of added measurements elsewhere).**
  - Setup: hide 40 % of sites, add k = 3 chosen sites, and measure the change in M8 error at the remaining hidden sensors. Do this for 1 week (temporary campaign, 150 replicates) and 4 weeks (permanent, 60 replicates).
  - Compare the realized change with the GP-predicted change.
- **D1/D2 (reference placement).** Greedy placement under the uniform, exposure, coverage and MCDA objectives, cross-evaluated. L is re-fitted weekly to test the stability of the chosen sites.
- **C (source).**
  - Setup: 300 replicates of 14-day windows, each with an episodic evening plume (radius 1–2 km, +0.3–0.6 log, 70 % of days) at a random AOI cell, plus 3 instrument-fault distractors. One run in four has no plume.
  - Metrics: hit@1 and hit@3 (within max(1 km, radius)); how often a distractor is ranked first.
- **E (interventions, design only).**
  - Setup: 300 placebo site-dates per configuration. Placebo-calibrated two-sided 5 % threshold; power for 10/20/30 % reductions; MDE at 80 % power.
  - Designs: raw pre/post; residual pre/post; difference-in-differences with 5 controls. Pre-periods of 1 or 4 weeks; post-periods of 1/2/4/8 weeks.

## 5. Blind design

Whatever ranks the cases, the work order still mixes cases and controls (Gate 6 protocol). Experiment A quantifies what the controls cost (detection delay) and what they buy (unbiased field labels for later calibration).

## 6. Reproduce

```
PY=/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-venv/bin/python
cd scripts
$PY -B exp_a_maintenance.py      # ~10 min
$PY -B exp_bd_map.py             # ~15 min
$PY -B exp_c_source.py           # ~1 min
$PY -B exp_e_intervention.py     # ~1 min
$PY -B make_figures.py
```

The seed is in `config.json` (20261221; experiments C and E use offsets of +3 and +5). `--fast` runs a smoke version.
