# Proposed contract: `inspection-priority` (offline component, roadmap item 11)

**Status:** proposal from the Gate 8 research. It is not implemented, not installed, and routes nothing. The component writes a **ranked list with reasons**. Whether anyone acts on it is a separate decision, taken through the platform's existing workflow (service → case → Task Inbox) after P2 and separate approval. It never routes, never creates tasks, and never plans vehicles.

## 1. Identity and versioning

| Item | Value |
|---|---|
| Component | `inspection-priority` (kind: engine), versioned; algorithm behind a config |
| Purposes (one run = one purpose) | `maintenance` (a), `map_verification` (b), `source_investigation` (c), `reference_placement` (d), `intervention_verification` (e, design only) |
| Config | `algorithm`, `weights`, thresholds, `k`, `controls_share`, `seed`; sha256 recorded in the output |
| Provenance on every output | inputs (record ids + versions or dataset sha256), component@version, config sha256, data cut-off (`data_before`), `generated_at` |

## 2. Inputs (governed records only, read-only)

| Input | Record type (existing or proposed) | Purposes |
|---|---|---|
| Hourly readings with QA flags | `air.sensor_reading` + `aq-qa` flags | a, b, c, e |
| Sensor identity, location history, network | `air.sensor` | all |
| Health and eligibility assessments | `air.sensor_assessment` (kinds `health`, `eligibility`) | a, b, c |
| Spatial estimate with interval | `air.quality` (scope cell; M8 + split-conformal) | b, d |
| Covariance parameters (L, sill, nugget) | config, refreshed from a weekly fit | b, d |
| Reference stations | `air.sensor` with `reference_grade` | a (anchor relevance), d |
| Population / exposure | `demographics.population` per H3 cell (**not available yet**; the fallback is the ward-area proxy, labelled as such in every reason) | b, c, d |
| Visit history and outcomes | `air.field_report` (proposed) | a (cooldown, calibration of scores) |
| Travel cost | depot and road distance matrix (**not available**; straight-line km is the placeholder) | a |

## 3. Output: `intelligence.inspection_priority` (proposed record type)

One record per run:

```json
{
  "purpose": "maintenance",
  "data_before": "2026-12-20T00:00:00Z",
  "algorithm": "mcda_ext@1 | rule@1 | learned_p@1 | gp_greedy@1 | matched_filter@1",
  "config_sha256": "…", "component": "inspection-priority@0.1.0",
  "budget": {"k": 5, "controls_share": 0.4, "km_budget_per_day": null},
  "items": [
    {"rank": 1, "subject": "ds:kmc:air/sensor/idss-…" ,
     "role": "case | control",               // hidden from the field role; visible to coordinator/reviewer only
     "score": 0.61, "score_kind": "priority (not a probability)",
     "factors": {"missing": 0.42, "frozen_h": 0, "offset_log": -0.31, "timing": 0.04, "relevance": 0.7},
     "reasons": ["42% of expected hours missing (3 d)", "level vs peers shifted -27% vs own baseline", "calibration anchor"],
     "evidence_strength": "ok | low",
     "remote_check_first": true,
     "uncertainty": {"rank_stability_top10": 0.5, "weight_sensitivity_tau_p05": 0.88},
     "not_established": "a ranking; a fault, source or map error is confirmed only by a field report"}
  ],
  "excluded": [{"subject": "…", "why": "known outage > 7 d: remote ticket queue"}],
  "limitations": ["exposure uses the ward-area proxy", "straight-line km"]
}
```

Rules:

- **Every item carries plain-language reasons** taken from the factors. No unexplained score.
- **Blind design is built in.**
  - The list mixes cases and controls in the share set by `controls_share`; the default 0.4 for maintenance, as in the Gate 6 protocol.
  - Controls are sampled at random from the eligible class.
  - `role` is readable only by the coordinator and reviewer roles. The field role sees an unordered list.
- **Scores are not probabilities,** except `learned_p`, which is labelled as a probability under synthetic training until field outcomes exist.
- **No routing.** The output is a list. Any day plan (k visits, km budget) is a separate, optional `plan` block computed from the same list. Planning a visit never changes the ranking itself.
- **Purposes are never merged.**
  - A sensor can appear in the maintenance list and in the map-verification list for different reasons. The two lists stay separate.
  - A combined work order is a downstream human decision.

## 4. Default algorithm per purpose (from the Gate 8 results; see findings.md)

| Purpose | Default | Alternatives in config | Why |
|---|---|---|---|
| a maintenance | `mcda_ext` (7 health terms; known outages to the remote queue) + 40 % blind controls | `rule`, `mcda_c8`, `learned_p` | Best or tied best on fault-days; robust to weights; explainable. `learned_p` only after field labels exist (and only from blind-mixed visits). |
| b map verification | rank **sites where the map and a sensor have persistently disagreed** (past leave-site-out error), then exposure (proxy) | `gp_sd`, `dist` (diagnostic only) | Geometric uncertainty did not predict where the map is wrong. Past error did. |
| c source investigation | `matched_filter` over cells, with an instrument-health penalty | `mcda` | Fewest teams sent to instrument faults. Low absolute hit rate: a lead, never a finding. |
| d reference placement | `gp_greedy` (uniform or exposure-weighted) reported **with** calibration coverage as a separate column | `coverage`, `mcda` | The objectives conflict. Show the trade-off; do not hide it in a weight. |
| e intervention verification | design checker only: given site, dates and expected effect, report power and MDE from placebo runs | — | No interventions yet |

## 5. Evaluation (Model Lab)

| Purpose | Offline evaluation (now) | Online evaluation (after field reports exist) |
|---|---|---|
| a | the synthetic-fault simulator in `scripts/exp_a_maintenance.py` (fault-days, visits per find, km) | precision of cases vs controls from `air.field_report` (blind); time-to-detection of real faults |
| b | leave-site-out Spearman / top-10 capture | the field co-location result vs the map at visited sites |
| c | synthetic plumes with distractors | share of leads confirmed by a field report (source found / not found / instrument) |
| d | GP cross-evaluation + hidden-sensor check | post-installation leave-reference-out |
| e | placebo power | — |

## 6. Non-goals

- No vehicle routing.
- No task creation.
- No notification.
- No automatic change to eligibility (field evidence enters eligibility only through a dated rule amendment, per Gate 6).
