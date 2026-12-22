# Revised Air Intelligence architecture (Gate 5)

**Principles:**
1. Raw observations are authoritative and never overwritten.
2. Each capability is a separate, versioned component with its own inputs, outputs and Model Lab evaluation.
3. Derived outputs are separate records with provenance: inputs, component@version, config hash, data cut-off time.
4. Assurance gates estimation: no sensor feeds calibration or spatial estimation without a current eligibility assessment.
5. Nothing becomes officer-facing without prospective validation and separate approval.

## Observation model (what can go wrong, at which level)

```
 physical pollution ─► environment acts on the instrument ─► instrument ─► vendor firmware/cloud ─► iDSS aggregation ─► AirawatOS ingestion ─► model
        (1)                       (2)                            (3)               (4)                       (5)                 (6)                  (7)
 reference instruments (CPCB) ─────────────────────────────────────────────────────────────────────────────► (5) iDSS ─► (6) ─► truth for (7), itself uncertain (8)
```

Both low-cost vendors **and** CPCB reach AirawatOS through iDSS (5). So a change in iDSS processing can look like a common physical event. Evidence is tracked at each level, as separate records:

| Level | Evidence | Record |
|---|---|---|
| (6) ingestion | expected / received / gaps / errors per run | `platform.ingestion_run`, `platform.ingestion_gap` |
| (5) aggregator | simultaneous change across vendors **and** reference; label and aggregation changes; feeds disappearing (Airveda, 26 Oct) | `air.sensor_assessment` with `scope: aggregator` |
| (4) vendor | a change within one vendor only, matching firmware dates | `air.sensor_assessment` `scope: vendor` |
| (3) instrument | frozen, clipping, drift against peers and reference, timing anomaly | `air.sensor_assessment` `scope: instrument` |
| (2) environment | response to RH and temperature beyond the calibrated range | assessment evidence |
| (8) reference | CPCB versus CPCB, versus CAMS; maintenance logs | `air.sensor_assessment` on the CPCB stations (`scope: reference`) |
| (1) physical | regional, neighbourhood and local estimates with uncertainty | `air.quality` 0.2 |
| (7) model | Model Lab evaluations | `intelligence.eval_run` / `eval_result` |

## Capabilities → components → records

| # | Capability | Component (existing → new) | Writes | Reuses |
|---|---|---|---|---|
| 1 | Ingestion assurance | `kanpur-idss` 0.2.4 (`RESULT.assurance`) → SDK `ctx.ingestion_report` | `platform.ingestion_run` / `_gap` | generic, any driver |
| 2 | Observation QA | `aq-qa` engine (QA spec `qa-basic 0.1.0`: range, frozen, clipping) | flags on derived records; raw untouched | generic thresholds config |
| 3 | Reference assurance | `reference-assurance` engine: CPCB versus CPCB/CAMS consistency, outages, maintenance logs | `air.sensor_assessment` (scope reference) | sensor-health detectors |
| 4 | Sensor health | `sensor-health` engine (C6 detectors + Gate 5 extensions), **independent of calibration** | `air.sensor_assessment` | generic detectors; network thresholds |
| 5 | Calibration eligibility | `calibration-eligibility` engine (frozen rules, daily, per sensor) | `air.sensor_assessment` (kind eligibility; class + reasons + evidence + window) | uses 3 and 4 |
| 6 | Adaptive calibration | `sensor-calibration` engine (Kalman; eligible anchors only; t ↔ t+1 alignment) | `air.sensor_profile` (time-varying gain/offset + uncertainty) | generic sensor-vs-reference |
| 7 | Regional estimation | `air-regional-estimate` (calibrated network median, robust; conformal interval) | `air.quality` scope regional | — |
| 8 | Spatial estimation | `air-interpolation` 0.3 rewrite: regional + neighbourhood residual, observability, effective resolution | `air.quality` scope cell | — |
| 9 | Uncertainty assessment | inside 6–8 (intervals) + a Model Lab coverage check | interval fields + `eval_result` | Model Lab |
| 10 | Pollution diagnosis | `air-diagnosis` 0.2: hypotheses with evidence for and against, unknown always kept | `air.diagnosis` | framework generic |
| 11 | Inspection prioritisation | `inspection-priority` (C8 scoring: evidence, uncertainty, observability loss, cost, information gain) | ranked list record (maintenance only) | generic asset networks |
| 12 | Independent verification | field reports from co-locations and visits | `air.field_report` | generic |
| 13 | Intervention effectiveness | later: before/after with matched controls | `intelligence.effectiveness` (exists) | existing type |

**Model Lab** (generic): `intelligence.dataset`, `intelligence.model`, `eval_run` / `eval_result` 0.3 and `experiment-scorer`. Every capability above has a frozen config and an evaluation population.

**Routing:** `decision-router` 0.4.1 is event-scoped. **Not connected to any air output** until P2 and separate approval.

## Where P1 runs (isolation)

P1 runs capabilities 2–9 **outside the actionable path**:
- Outputs go to an append-only prediction log, not to the registry. No events fire, so no subscription can match.
- It is described in `shadow-pipeline.md`.
- Once the record types are filed and P1 passes, each capability moves into its component above, writing records under a shadow flag first.
