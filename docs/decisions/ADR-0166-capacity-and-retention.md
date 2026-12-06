# ADR-0166 — Capacity and retention: bounded by default, governed retention, early warning

**Status:** Proposed (2026-12-06) — owner direction 2026-12-06; for approval.
**Related:** ADR-0164 (layers, specifications, pipelines), ADR-0165 (assurance — performance evidence), ADR-0163
(each organisation keeps its own copy), ADR-0058 (provenance / receipts), the registry (SPEC-0002, bitemporal
versions), `docs/performance/PERFORMANCE-BUDGETS.md`, `verify/` (host baseline nets).

## Context

On 2026-12-06 the staging host's 120 GB disk reached 100 %. Docker could not start containers and Postgres began
failing writes. Investigation found four separate causes, none of them watched:

1. **Unbounded queries fill whatever space is free.** The kernel's "current version" resolution over
   `registry_version` (11.2 M rows, 66 GB) sorts on disk. A count of one organisation's `air.quality` for one hour —
   issued several times in parallel by platform services through `/v1/registry/resolve` — spilled 8 GB of temporary
   files at once. Since its last statistics reset the kernel database had written **1.7 TB** of temporary files. These
   queries fill all free space, fail, release it, and start again — which is why freeing 9.6 GB did not stop the
   errors.
2. **Steady growth with no retention.** `registry_version` grows by ~250–300 k versions a day. In a recent sample,
   66 % were `platform.event`, 11 % `platform.schedule` (the scheduler re-saves each schedule after every run),
   and most of the rest a camera pipeline writing frames, stream health and detections every minute — while two of
   its steps had been failing all day.
3. **Unbounded host logs.** The system journal held 1.8 GB with no cap (fixed on staging: capped at 500 MB).
4. **Nobody was told.** No disk, growth or temporary-file monitoring; the first signal was failed runs.

The same causes will reach production, with real organisations' data at stake.

## Decision

### 1. Bounded by default (host and services)

The installer ships, and `make verify` checks, limits for everything that can grow without being asked to:

| What | Limit (default; per deployment overridable) |
|---|---|
| System journal | `SystemMaxUse=500M`, `SystemKeepFree=2G`, `MaxRetentionSec=1month` |
| Container logs | `json-file`, `max-size 10m`, `max-file 3` (exists — now verified) |
| Postgres per query | `temp_file_limit` (e.g. 2 GB), `statement_timeout` for service roles (e.g. 60 s), `idle_in_transaction_session_timeout` |
| Postgres WAL | `max_wal_size` sized to the volume; archiving off unless configured |
| Runtime containers | memory / CPU / process limits and a size-capped `/tmp` (patch 138, L2) |
| Build caches, dangling images | pruned weekly by the platform's maintenance job |

A query that would exceed its limit **fails fast with a clear error** instead of exhausting the disk for everyone.

### 2. Queries the platform offers must be bounded

- The registry exposes **paged** results; totals (`count`) are **estimates or capped** unless the caller asks for an
  exact count on a filtered, indexed path.
- Filters used by platform services on large types (e.g. `observed_at` on `air.*`, `schema` + organisation)
  are **indexed** (expression indexes on the governed fields that types declare as queryable).
- Platform services that react to events (automation, event relay) **must not issue a whole-type query per event**;
  they batch per run or read by id.
- Performance budgets (ADR-0165) include **temporary bytes** and **rows scanned** per operation.

### 3. Governed retention, per record type

- Each record type may declare a **retention rule**: keep the latest version; keep versions for N days; keep the
  last N; archive after N days to the file store (cold); never delete (audit, legal).
- The **domain owner** sets the minimum (e.g. `platform.audit_event`: never early; legal records per law); each
  **organisation** chooses within it (ADR-0163 — its own copy, its own policy).
- A **platform retention job** applies the rules nightly, the same way for every organisation, recording what it
  removed or archived (counts per type) as a receipt. No per-use-case code.

### 4. Don't version what isn't history

- **Events** (`platform.event`) move to an **append-only event stream with its own expiry**, not the bitemporal
  registry.
- **Operational status** (a schedule's last run, a stream's health) is **latest-wins**, stored without a new version
  per update (or with a short retention rule).
- `registry_version` is **partitioned by time**, so expired history is dropped by partition (seconds, no rewrite,
  no free space needed) rather than deleted row by row.

### 5. Watch, warn, slow down

- The platform measures disk use, temporary-file use, and **growth per record type and per organisation**, and
  computes **days until full**.
- At **70 %** and **85 %**, a task goes to the platform operator's Task Inbox naming the top growers and the
  heaviest queries.
- At **95 %**, the platform **pauses non-essential high-volume schedules** (a setting on the schedule:
  `essential: true|false`) and says so — back-pressure instead of a database crash.
- A schedule that fails repeatedly is **paused automatically** after N consecutive failures and its owner told
  (today two camera steps had failed every minute all day while their pipeline kept writing).

## Consequences

- A full disk becomes a warning days ahead instead of an outage.
- Some current platform queries will fail fast under the new limits until they are fixed (indexed, paged or
  batched) — that is intended; each failure names the query.
- Organisations gain a visible, governed retention choice per record type; domain owners gain the duty to set
  minimums.
- Moving events and status out of the versioned registry is a data-model change to plan (ADR-0164 §2 spec first).

## Migration

1. **Now (staging, done or immediate):** journal capped; Postgres `temp_file_limit` + `statement_timeout` for the
   kernel's role; find and fix the per-event whole-type count; pause the failing camera schedules.
2. **Host baseline in the installer + `make verify`** (layer 1).
3. **Monitoring + warnings + auto-pause** (layer 5) — the first platform maintenance job.
4. **Indexes for declared queryable fields; capped counts** (layer 2).
5. **Retention rules as governed configuration + the nightly job** (layer 3), starting with `platform.schedule`,
   `media.frame`, `device.stream_health`.
6. **Event stream and partitioned registry** (layer 4) — a spec change first (ADR-0164 §2).

## Open questions for the owner

1. Default retention for `platform.event` (proposal: 30 days hot, 1 year archived) and operational status types.
2. Which schedules are **essential** by default (proposal: none — organisations opt in).
3. Whether the 95 % back-pressure may also **refuse new non-essential writes** (stronger) or only pause schedules.
4. Disk alert recipients in production: platform operator only, or also each affected organisation's administrator.

## Alternatives considered

- **Grow the disk and add cron cleanups.** Rejected as the only measure: today's main cause (unbounded queries)
  fills any size of disk; cron scripts drift and are invisible to organisations.
- **Delete old registry versions by hand.** Rejected: history is data; what may be removed is a governed decision
  per type, and row-by-row deletion on a full disk needs space it does not have.
