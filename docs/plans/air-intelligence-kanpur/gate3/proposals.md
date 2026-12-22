# Gate 3 proposals: Airveda recovery path, sensor identity, ingestion assurance

## 1. Request to iDSS: access to the "port 4001 historical snapshot" (draft for KMC to issue)

**Background** (verified 2026-12-20 with the read-only `IDSS_DIAG` mode):
- The live iDSS API (port 3001, `/sensors/data`) returns **no Airveda PM readings** for 10 November 2026. `source=airveda` gives 0 rows; `sensorType=airveda` gives only the `aws_wind_interp` wind rows assigned to those sensors.
- The research export created on 18 December 2026, described as a "Five-sheet research export from the user-selected port 4001 historical snapshot", contains **30,204 Airveda readings for November**.
- The Airveda PM series in the live API ends on about 26 October 2026.

**Request**
1. **Access** to the historical snapshot behind port 4001: an API endpoint, a read-only replica, or a database export. Scope: Kanpur district, 2026-08-01 → today.
2. **Raw observations**, not the IST-hour aggregates:
   - fields: sensorId, sensorType, source, original timestamp **with timezone**, and every measured field;
   - plus any per-reading QC flag, and the snapshot's load or version date.
3. **Sensor metadata history:** id, vendor/type, coordinates **with the period each was valid**, active/inactive dates, ward/zone mapping. Six sensor ids have readings but are absent from `/sensors` even with `isActive=false`: `1203260082`, `1203260122`, `1204260013`, `5IBEQ5HV`, `QVIX68VS`, `ZNHFRNY3`.
4. **Why** the live API's Airveda PM series ends around 26 October while the snapshot continues (an integration change? a separate ingestion path?).
5. **Aggregation rules** used by the research export: window, label convention, minimum samples, treatment of 0/999.

**Format:** Parquet or CSV per month; UTC or an explicit offset; a data dictionary.

**Owner:** KMC (issuing), the iDSS operator (responding), the Airawat technical team (specification and validation).

## 2. Fallback: governed import of the research workbook (if 4001 can't be made available)

**Principle:** the workbook is imported as **a separate, labelled source**, never merged into or substituted for live-API observations, and **never converted from IST-hour aggregates into UTC-hour values**.

| Aspect | Design |
|---|---|
| Record type | Reuse `air.sensor_reading` 0.3.0. `source = "idss-research-export"` and `origin = <network>`, so it doesn't collide with `source = "idss"`. Ids: `ds:kmc:air/sensor_reading/idssx-<sensor>-<IST label>` (distinct namespace). |
| Time | `observed_at` = the **start of the IST clock hour as exported**, converted to UTC only as an instant (05:00 IST → 23:30Z the previous day). **No re-binning.** `prov.window_start/window_end` = that IST hour; `prov.window_basis = "ist_clock_hour_as_labelled_by_export"`. |
| Aggregation | `prov.aggregation = "as exported by iDSS (method not stated)"`, `prov.samples = null` until R1.3 is answered. |
| Provenance | `prov.method = "idss-research-export"`, `prov.export = {file: "Kanpur_Research_Data_Aug-Nov_2026.xlsx", sha256, created: "2026-12-18", creator: "iDSS", description: <metadata text>}`, `prov.import_run` id. |
| Labels | "Event Confirmed" and "QA/QC Accepted" are **not** imported as observation fields. If wanted, they go as `air.sensor_assessment` with `detector = "idss-legacy-local-event"`, `verdict = insufficient_evidence` and `evidence_class = inferred`, marked unverified. |
| Scope | Only sensor-hours **absent** from the live-API record, and only where 4001 is unavailable. First Airveda Oct 26 – Nov 30, then on approval any residual gap. |
| Tool | The existing `record-importer` with a mapping template, which is ADR-0178's governed import with an approval task in the Inbox. **No new component.** |
| Analysis | Downstream datasets carry `obs_source_system`. Models choose to include, exclude or treat as a separate stratum; the research analyses report results with and without it. |

## 3. Sensor identity and location history

**Findings:**
- **6 sensor ids are unplaceable from `/sensors`.** Their readings exist and stop in mid-September (or are sparse), and the API no longer lists them.
- **The research workbook's sensor sheet gives coordinates for 5 of them** (not `QVIX68VS`). Ward/zone is present for `5IBEQ5HV` only.
- **One registry sensor shows a position change only in the 4th decimal.**
- **The registry's per-reading coordinates match the research workbook** for all 115 shared sensors (within 1e-4°).

**Proposal: `air.sensor` 0.1.0** (already in the Gate 2 manifest) with a **location history**:

```
location_history: [{lat, lon, valid_from, valid_to, source: "idss:/sensors@<date>" | "idss-research-export:<sha>" | "field-survey:<report>",
                     confidence, verified: bool, note}]
```

- **Rules:**
  - A location is never invented. A reading whose sensor has **no** location record valid at its time is **kept**, with `space` absent and `quality.unplaced = true`, not dropped.
  - A location from the research workbook is recorded with its source and `verified: false` until confirmed by iDSS or a vendor (requests R1.3, R3.1).
  - Readings are joined to locations by **time**, not by the latest location.
- **Driver change (0.2.5, proposed):** for a sensor not in `/sensors`, look up `air.sensor` location history. If a location valid at the reading's time exists, place the reading and record `prov.location_source`. Otherwise write it unplaced (with no H3 or ward). Today such rows are counted and dropped, because `space` is required.
  - **This needs `air.sensor_reading` 0.4.0** with `space` optional, or a placeholder-free alternative such as a separate `air.unplaced_reading`. **Recommendation:** 0.4.0 with `space` optional plus `quality.unplaced`. The schema stays honest and analyses filter on it.

## 4. Continuous ingestion assurance (a generic platform capability)

**What is now in kanpur-idss 0.2.4** (PR #92): per run and per source, `expected / received / new / existing / missing / completeness / rejected values / unplaced rows + ids / gaps`. **What should be generic** across drivers:

| Capability | Generic? | Where |
|---|---|---|
| Run-level counts (expected, received, new, existing, missing, rejected, unplaced, errors) | **Yes** | A record type `platform.ingestion_run` 0.1.0: driver, version, window, counts by stratum (source/network), gaps, unresolved errors, checkpoint. Written by the SDK helper `ctx.ingestion_report(...)`. |
| Gap ledger + targeted recovery | **Yes** | `platform.ingestion_gap` (stratum, window, reason, attempts, status open/recovered/unrecoverable+reason). The scheduler offers "retry gaps" on any driver that declares `gaps_retry_env` in its meta (kanpur-idss: `IDSS_GAPS`). |
| Checkpoints / resume | **Yes** | Generalise the `RESUME`/`resume_from` convention: the driver prints it, the scheduler stores it on the run, and "continue" re-runs from it. `tools/kanpur/idss_recover.py` is the prototype loop. |
| Pacing under the broker limit | **Yes** | The SDK's `ctx.fetch` should **read the broker's per-host limit and pace itself**, honouring `Retry-After` on 429. Today each driver must do this (FIRMS and iDSS both hit it). |
| Completeness monitoring by entity and period | **Partly** | Generic shape: an `expected_entities` list + a time grid. Domain-specific: which entities are expected (sensors, stations, cells). A Data-app view over `platform.ingestion_run`, plus the per-entity matrix for drivers that declare an entity key. |
| Idempotent re-ingestion | **Already generic** | The kernel deduplicates identical rewrites (`put_many` content hash). Drivers add an "only missing" mode where a provenance change would otherwise version every record. |

**Delivery** (each needs approval and governance):
1. Record types `platform.ingestion_run` and `platform.ingestion_gap` (platform domain owner).
2. SDK `ctx.ingestion_report` and self-pacing `ctx.fetch`.
3. Scheduler "continue / retry gaps".
4. Data-app completeness view.
5. kanpur-idss adopts it first, then FIRMS, ERA5, CAMS and OpenAQ.

## 5. Kanpur recommendation routing: root cause and an isolated test plan

**Root cause (read-only investigation, 2026-12-20):**
- `ds:kmc:subscription/decision-router--governance-recommendation`, the current router's subscription (verb `decision.route`), was **retracted on 2026-09-22 by kanpur-admin**. It went retract → restore → retract within ten minutes, which looks like an uninstall and reinstall of the router.
- `flood-advise` was retracted on 2026-08-22.
- From 22 September, the only routing path was the old `ds:airawat:engine/decision-router` 0.1.0. It has **no grants**, so every run ended in HTTP 403.
- Stage 0 then disabled that old path. **Kanpur recommendations have not been routed to anyone since 22 September.**
- The automation service now loads only **2 active subscriptions** (the proposal and recommendation "framers").
- Gate 2's snapshot wrongly showed the retracted subscription as enabled, because it didn't filter tombstones. It has been corrected.

**Isolated test plan** (no test item may reach an operational officer). Executed by kanpur-admin after review:
1. **Isolated decider:** create the organisation role `air.routing-test` (Service Studio "New role…"), with **no members** except a test account the owner names.
2. **Re-declare the router subscription as a new record**, `ds:kmc:platform/subscription/router-test`. It matches `governance.recommendation` **with a `where` filter** that only matches the test marker (`produced_by: "routing-test"`), and its action body sets `DECIDER=role://kmc/air.routing-test`.
3. **Run the Stage 0 routing test**, with a short wait because the subscription now exists. Expect **exactly one** case, task and Inbox item, addressed to `air.routing-test`. Then everything is retracted.
4. **Only after that:** restore the production routing subscription (a new version of the retracted record, or reinstalling decision-router 0.5.2 with the `kind`/`status` filters from Gate 2). **Air kinds stay off** until Stage 6.
