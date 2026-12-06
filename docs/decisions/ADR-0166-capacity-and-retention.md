# ADR-0166 — Capacity and retention: bounded by default, governed retention, early warning, operator status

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
| Container logs | `json-file`, `max-size 10m`, `max-file 5` (exists — now verified) |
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
- The new registry table gets **two real columns** for what nearly every query filters on, computed by Postgres from
  data already in each row (generated, stored), so no writer changes and they can never disagree with the record:
  - `organisation`: the organisation part of the id (`ds:<organisation>:…`);
  - `record_type`: the record's type (today read out of the content, `object #>> '{schema}'`, on every query).

  What they give:
  - **Plain indexes.** "This type, for this organisation" becomes an ordinary equality lookup that also returns rows
    in id order. Today it needs a byte-order index on (type, `id COLLATE "C"`) plus byte-order sorting in the kernel
    (REG-INDEX-006, 2026-12-06), because under the
    database's `en_US` ordering an id prefix cannot bound a scan. Without it, an existence check for an organisation
    with none of a type walked every row of the type: over 100 s on staging.
  - **Organisation isolation enforced by the database as well.** A row-level security policy (`organisation =` the
    session's organisation) becomes a second, independent wall. Today isolation rests only on the kernel adding the
    right id prefix to every query.
  - **Per-organisation retention, reports and offboarding.** §3's retention rules, §5's "top growers", and exporting or
    removing an organisation's data become simple queries on an indexed column.

  They arrive **with the partitioned table**, not before. Adding a stored column to the existing table rewrites all of
  it (66 GB on staging) under an exclusive lock. The migration builds the new table, copies records across in
  batches while the old one keeps serving, then switches over.

### 5. Watch, warn, slow down

- The platform measures disk use, temporary-file use, and **growth per record type and per organisation**, and
  computes **days until full**.
- At **70 %** and **85 %**, a task goes to the platform operator's Task Inbox naming the top growers and the
  heaviest queries.
- At **95 %**, the platform **pauses non-essential high-volume schedules** (a setting on the schedule:
  `essential: true|false`) and says so — back-pressure instead of a database crash.
- A schedule that fails repeatedly is **paused automatically** after N consecutive failures and its owner told
  (today two camera steps had failed every minute all day while their pipeline kept writing).

### 6. An operator status page and operator actions, inside the platform

Operators need to see the platform's state and act on it without a general-purpose Docker console. On staging today
that need is met by **Portainer**: a web UI on the Docker socket, which gives root-equivalent control of the host,
bypasses every Vault scope, database split and network wall, and leaves no platform record of what was done. **A Docker
console is not part of AirawatOS**, and the platform provides what operators use it for.

**Status page (read-only), a platform app for the platform operator's organisation.** One screen, one row per service:
- health and readiness; running version vs the release manifest (image digest); uptime and restarts in the last 24 h;
- the service's Vault token health (the renewer's status, as the healthcheck already reads it);
- **capacity, from §5:** disk use and days until full, temporary-file use, the top growing record types and
  organisations, the heaviest queries;
- **upkeep:** declared indexes built / missing / invalid (`/v1/registry/schemas/declared-indexes`), the age of the
  last good backup, TLS certificate expiry (ADR-0168), schedules paused by §5 and why;
- recent errors per service (count, plus the last few lines on demand).

**Recent logs, per service, operator-only.** The last N lines or minutes, with secrets redacted by the same rules the
services already apply. They are read through the collector below, never by opening a shell.

**Operator actions: a short, closed list.** Each action is a platform verb, not a Docker command:
- restart one AirawatOS service;
- pause or resume a schedule (and mark it `essential`);
- re-run `make verify`'s host checks;
- start an index build or a retention run now;
- acknowledge a §5 warning.

Every action:
- is authorised by the **one decision function** (`services/authz/decide.py`) against a recorded operator grant, never
  a token claim;
- is **recorded** like every decision (allow and deny, with reason and basis) and shows on the status page's history;
- if **disruptive**, needs a **second operator's approval** through the normal service workflow, as a case, in the
  Task Inbox. No separate approval mechanism. Disruptive means restarting the **kernel, network, identity or
  Postgres** (owner, 2026-12-06); every other action needs one operator. The requesting operator can never be the
  approver.

There is deliberately **no** shell, no arbitrary command, no image or environment editing and no file browser. Changes
to what runs go through the installer and a release, as today.

**How it reaches Docker without the socket in a service.** A small **host collector** is the only component that
talks to Docker:
- through a **read-only socket proxy** allowing just the endpoints it needs: list, inspect, stats, logs;
- plus one narrow write: restart of a container that carries the AirawatOS project label;
- on its own internal network, reachable only by the kernel;
- it serves the status page's data and carries out an action only with a decision id the kernel issued for it.

The collector holds no Vault token and no database credential. Its proxy allow-list is checked by conformance, like
the network walls.

**Operators who still want a Docker console** may run one as their own tool, bound to `127.0.0.1` and reached over an
SSH tunnel, never published. The deployment guide says so, and the host baseline script (`deploy/host/baseline.sh`,
airawatos #34) gains a check that warns when one is published.

## Consequences

- A full disk becomes a warning days ahead instead of an outage.
- Some current platform queries will fail fast under the new limits until they are fixed (indexed, paged or
  batched) — that is intended; each failure names the query.
- Organisations gain a visible, governed retention choice per record type; domain owners gain the duty to set
  minimums.
- Moving events and status out of the versioned registry is a data-model change to plan (ADR-0164 §2 spec first).
- The registry migration (layer 4) is a full copy of the table into its new shape. It needs disk space for both copies
  while it runs, so it comes after the disk is grown.
- Operators get one place to see health, capacity and upkeep, and a short list of recorded actions. A Docker console
  stops being necessary, and the platform stops depending on the security group to keep one off the internet.

## Migration

1. **Now (staging, done or immediate):** journal capped; Postgres `temp_file_limit` + `statement_timeout` for the
   kernel's role; find and fix the per-event whole-type count; pause the failing camera schedules.
2. **Host baseline in the installer + `make verify`** (layer 1).
3. **Monitoring + warnings + auto-pause** (layer 5) — the first platform maintenance job.
4. **Indexes for declared queryable fields; capped counts** (layer 2).
5. **Retention rules as governed configuration + the nightly job** (layer 3), starting with `platform.schedule`,
   `media.frame`, `device.stream_health`.
6. **Event stream and partitioned registry** (layer 4) — a spec change first (ADR-0164 §2). The new table carries
   the generated `organisation` and `record_type` columns and their indexes; row-level security by organisation is
   switched on once the kernel sets the session's organisation on every connection it uses for a request.
7. **Operator status page** (§6): first the read-only page and logs through the host collector; then the actions,
   with the decision function and second-operator approval. On staging, once the page covers what Portainer is used
   for, Portainer is bound to `127.0.0.1` or removed.

### Getting to the new registry layout (owner, 2026-12-06)

The layout is the time-partitioned registry with the generated `organisation` and `record_type` columns (§4).
How a deployment gets there depends on where it starts:

**New installs: the new layout from the start.** On an empty database it costs nothing: the migrator
(`tools/db_migrate`) creates the registry in its final shape. Most deployments do not exist yet, so a correct
starting layout means few ever need the conversion below.

**Existing installs: a one-time conversion that an operator starts; never automatic.** The conversion needs room for
two copies of the registry, runs for hours on a large table, and ends with a short write pause. Someone should
choose when that happens.
- **The platform detects and prepares.** The status page (§6) shows "registry in the old layout" and what conversion
  needs, each checked live:
  - free disk at least the table's size plus a margin (staging: about 66 GB more, so after the disk is grown);
  - a good backup newer than a set age;
  - an estimate of the time it will take.
- **Starting it is an operator action.** It is disruptive, so it needs a second operator (§6), and it is recorded like
  every decision.
- **The tool** is a new, resumable mode of the migrator, `db_migrate --convert-registry` (it survives a restart and
  continues where it stopped), run as the migrator role by the same service that builds declared indexes:
  1. creates the new partitioned table beside the old one;
  2. starts **capturing changes** to the old table. Old rows are updated when a record gets a new version (their
     `tx_to` is set), so copying in insertion order (`seq`) is not enough. A trigger records every changed row's key
     in a side table;
  3. copies rows in batches, at a rate that leaves headroom for live traffic;
  4. replays captured changes until the backlog is small;
  5. **verifies:** row counts per partition, and checksums per record type and organisation, old against new;
  6. **switches over** in one short transaction (pause writes, replay the last changes, swap the table names);
  7. **keeps the old table** for rollback until the operator confirms. Dropping it is a separate, recorded action.
- **Rollback** before confirmation swaps the names back. Writes made after the switchover are carried back by the
  same change capture, running in the other direction.

**Ongoing upkeep is automatic.** Creating the coming periods' partitions ahead of time, and dropping or archiving
expired ones under the retention rules (§3), is routine. The kernel's maintenance job does it, recorded and shown on
the status page; no operator decision is needed.

**Specification changes first (ADR-0164 §2):**
- **The key.** In Postgres a partitioned table's unique keys must include the partition column, so the registry's key
  changes from `seq` to (`seq`, partition time). Every unique index changes the same way, including the
  one-live-version-per-id guarantee, which must be re-proved under partitioning.
- **The partition time.** The time a version was recorded (`tx_from`) is the natural choice: it never changes after
  the row is written, so a row never moves between partitions. Retention by a record's own valid time is then a
  filter within partitions, not a partition drop.
- **The kernel never depends on the layout.** It reads and writes the same way on both layouts, so a deployment can
  run the old layout safely until its operator converts.

## Open questions for the owner

1. Default retention for `platform.event` (proposal: 30 days hot, 1 year archived) and operational status types.
2. Which schedules are **essential** by default (proposal: none — organisations opt in).
3. Whether the 95 % back-pressure may also **refuse new non-essential writes** (stronger) or only pause schedules.
4. Disk alert recipients in production: platform operator only, or also each affected organisation's administrator.
5. Whether a deployment with only one operator may waive the second-operator approval (and if so, how the waiver
   is recorded). (Decided 2026-12-06: the disruptive actions are restarting the kernel, network, identity or
   Postgres.)

6. Partitioning: by time only, or by time and then by organisation (hash), so that a very large organisation's data
   is physically separate and an organisation can be exported or removed by partition?
7. Partition period (proposal: monthly), and the backup age and disk margin the conversion must see before it may start
   (proposal: a good backup under 24 hours old; free disk at least 1.2 × the registry's size).

## Alternatives considered

- **Grow the disk and add cron cleanups.** Rejected as the only measure: today's main cause (unbounded queries)
  fills any size of disk; cron scripts drift and are invisible to organisations.
- **Adopt Portainer (or another Docker console) as the operator tool.** Rejected: root-equivalent through the Docker
  socket, outside every scope and wall the platform enforces, and its actions leave no platform record.
- **Delete old registry versions by hand.** Rejected: history is data; what may be removed is a governed decision
  per type, and row-by-row deletion on a full disk needs space it does not have.
