# Air Intelligence: implementation roadmap (offline build alongside P1)

**Rules:**
- Each capability is a **versioned component** with its algorithm behind a configuration, so the algorithm can be swapped.
- Each one reads governed inputs and writes its own record type, with provenance: inputs, component@version, config sha256, data cut-off.
- Each one has a Model Lab evaluation config and a frozen test population.
- **Nothing routes to officers.** Components run in a development tenant against copies of the data until P2 and separate approval.

**Where the code comes from:** the P1 runner (`gate5/p1-runner`) holds the frozen reference implementations. Components are extracted from it unchanged, so P1's evidence applies to them.

| # | Capability | Component (kind) | Algorithm source | Record written | Model Lab evaluation | Sprint |
|---|---|---|---|---|---|---|
| 1 | Ingestion assurance | SDK `ctx.ingestion_report` + kanpur-idss 0.2.5 | driver 0.2.4 `RESULT.assurance` | `platform.ingestion_run/_gap` | completeness vs research export (B1) | S1 |
| 2 | Observation QA | `aq-qa` engine | `qa-basic 0.1.0` + clip-plateau flag (P1) | quality flags on derived records (raw untouched) | flag precision on C6 injections | S1 |
| 3 | Sensor identity and location history | `air.sensor` registry + kanpur-idss 0.2.5 placement by time | Gate 3 proposal | `air.sensor` | reconciliation of 6 unplaced sensors | S1 |
| 4 | Sensor health | `sensor-health` engine | C6 + Gate 5 detectors (`h_detectors.py`) | `air.sensor_assessment` (scope instrument/vendor/aggregator/reference) | synthetic injections (recall, latency, alarm rate) | S2 |
| 5 | Calibration eligibility and weighting | `calibration-eligibility` engine | eligibility rules 1.0.0 + v1.1 | `air.sensor_assessment` (kind eligibility) | leave-one-anchor-out, contamination | S2 |
| 6 | Adaptive calibration | `sensor-calibration` engine | M6/M7 (rolling 7-day median, reliability weights); Kalman as an alternative config | `air.sensor_profile` | C3/C4 populations; P1 | S2 |
| 7 | Regional estimation | `air-regional-estimate` | M7 regional + fallback hierarchy (E) | `air.quality` (scope regional) | P1 A1–A6 | S3 |
| 8 | Spatial estimation | `air-interpolation` 0.3 | M8 (regional + residual, L = 9 km) | `air.quality` (scope cell; observability, effective resolution) | P1, C5 | S3 |
| 9 | Uncertainty | inside 6–8 | split-conformal, 14-day out-of-sample | interval fields | coverage/width (P1 A2) | S3 |
| 10 | Pollution diagnosis | `air-diagnosis` 0.2 | C7 framework (evidence for and against, unknown) | `air.diagnosis` | expert review set (to build) | S4 |
| 11 | Inspection prioritisation | `inspection-priority` | C8 scoring + budget route | ranked list (maintenance only) | field outcomes (F5) | S4 |
| 12 | Independent field verification | Field Report app (mobile) + `air.field_report` | inspection protocol | `air.field_report` | — | S4 |
| 13 | Intervention effectiveness | `intervention-effect` | before/after with matched controls (design only) | `intelligence.effectiveness` (exists) | simulation first | S5 |

**User interfaces** (offline, development tenant only, phone-ready):
- **Sensor Network board:** health classes, eligibility with reasons, timing and drift evidence, and the inspection list.
- **Air estimate map:** the H3 display grid labelled "display grid, not measurement resolution", with method badges (M8 / M7 / M1 / CAMS / persistence), input freshness and intervals.
- **Evidence panel per estimate or diagnosis:** inputs, anchors and weights, reasons, and the unknown category.
- **Field Report app:** the visit checklist, photos and co-location upload. It is blind by default: the case/control flag is hidden from the field role.

**Sequence:**
- **S1** (in parallel with the P1 dry run): items 1–3, plus SDK changes and record types. Needs the domain owners to file the types.
- **S2** (P1 weeks 1–3): items 4–6.
- **S3** (weeks 4–6): items 7–9 and the map and evidence UI.
- **S4** (weeks 6–8): items 10–12.
- **S5** (after P1): item 13. Then P2: compare the components with the P1 log on the same hours.

**Dependencies:**
- The record types are filed by the domain owners.
- PR #94 and the security patches are deployed before any component runs in more than one tenant.
- The kmc installs of each component are done by kanpur-admin, in the **development** tenant first.
