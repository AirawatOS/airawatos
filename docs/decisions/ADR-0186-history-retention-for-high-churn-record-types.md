# ADR-0186 — History retention for high-churn record types: governed per type, trimmed in small steps, honest as-of reads

**Status:** Proposed (2026-12-31). Asked for by the owner: write the ADR on history retention for high-churn types.
Nothing in this ADR has been built or run. The counts below were measured read-only on staging.
**Date:** 2026-12-31
**Related:**
- SPEC-0002: the registry is bitemporal. A change is a new version; nothing is overwritten.
- ADR-0166 (Proposed, PR #33): capacity and retention. Its §3 says *each record type may declare a retention rule,
  the domain owner sets the minimum, each organisation chooses within it, a platform job applies it and records a
  receipt*. This ADR is the detailed design of that §3 for **superseded versions**, plus what §3 left open: how
  as-of reads behave once history is gone, how the trim runs safely on a full disk, and which type goes first.
  ADR-0166 §4 (event stream, time-partitioned registry) is the long-term home; this ADR works on today's table and
  carries over unchanged when partitions arrive.
- ADR-0184 (Proposed, PR #76): record types without the operator. A retention setting on a record type is
  vocabulary, so it goes through the same owner request in the Task Inbox.
- ADR-0164 §6: the platform is a domain owned by `airawatstandards`; every domain has an owner.
- ADR-0163: each organisation keeps its own installed copy and its own settings.
- ADR-0058: provenance and receipts. Engine runs record what they read (`known_as_of`, ingestion runs, cuts).
- PLAT-0003 §4/§5: record types already carry provider hints (`x-indexes`, `x-timeseries`), stored in
  `registry_schema_meta`. Retention is one more hint of the same kind.
- Plan "Slow current-state registry reads: a live-only window index" (platform-spec,
  `operator/legacy-staging/plans/2027-01-db-current-state-index.md`, 2026-12-31). Its option (d) is this ADR.
- P1 (frozen protocol, airawatos #74): the prospective study reads current `air.sensor_reading` rows and the
  `cell.cams` series ids of kmc. Nothing here may run while P1 is collecting.

## The problem

The registry keeps every version of every record. That is right for most types: a record changes a few times, and
its history is the audit trail. A few types change **every hour or every minute**, and for them the history has
become most of the table.

What we see on staging (2026-12-31, full figures in *Evidence*):

1. **The table is large and the disk is nearly full.** `registry_version` is 59 GB of rows and 12 GB of indexes
   (23.2 M versions, 10.4 M of them current). It lives on the host's `/`, which has **8.9 GB free (93 % used)**.
2. **A handful of types hold most of the history.** `cell.cams` has 7.63 M versions for 155 k current records,
   49 per record. `platform.schedule` has 670 k versions for **71** current records. `city.cell_profile` has 43
   versions per record.
3. **Two writers create almost all of it.**
   - The CAMS driver writes one "latest" record per cell (`cell/cams/<cell>`) and replaces it every hour. Each version
     holds one hour's values (`observed_at` moves forward), so every version is genuinely different. For kmc
     (8,789 cells) and airawatdeveloper (24,277 cells) that is about **0.8 M new versions a day**. The registry as
     a whole received about 0.86 M new versions in the last 24 hours.
   - The scheduler saves each schedule again after every run. Three nashik schedules that run every minute have
     about 161,500 versions each since 2026-09-08. Consecutive versions differ only in `last_run` and `next_run`.
4. **Reads that need history time out.** An as-of read ("as known at time T", which engines use so a run can be
   repeated exactly) has to walk the version history. On `cell.cams` it walks millions of versions and hits the
   kernel's 60 s statement timeout (sensor-health on 2026-12-31 11:33; the regional engine's as-of path). The
   planned live-only window index fixes current-state reads. It cannot fix as-of reads, because they read the
   history by definition. Even a bounded count of kmc's `cell.cams` versions hits the 60 s limit.
5. **The only removal tool is dangerous.** The kernel's `POST /v1/registry/archive` with `mode: trim_history`
   (patch K2) deletes **every** superseded version of a type in **one DELETE** with the statement timeout switched
   off:
   - it has no age limit, so the history a run needs to be repeated goes too;
   - it runs inline in the HTTP request when no archive is asked for, and a tenant administrator can start it;
   - it would also delete the re-issue history of P1's series ids;
   - one DELETE of millions of rows writes a burst of WAL on a disk with 8.9 GB free;
   - its cold archive keeps only each version's content (`object`), not its times (`tx_from`, `tx_to`,
     `valid_from`, `valid_to`), version number or hash. A restore could not put the history back as it was.
6. **Nothing says when history is missing.** After a trim, an as-of read for a time before the trim does not fail.
   It quietly returns no record for those ids, which looks like "the record did not exist then".

The platform rules stay as they are. Records are never overwritten. Current versions are the truth and are never
touched. A run must stay reproducible for as long as we promise it is. Vocabulary belongs to the domain owner.
Mechanisms are generic and driven by governed configuration, never by a list of types in the code.

## Decision

### D1. Retention is a governed setting on the record type

A record type may declare how long its **superseded** versions are kept. Current versions are never in scope.

The setting is an `x-retention` hint in the record type's definition, next to `x-indexes` and `x-timeseries`:

```json
"x-retention": {
  "full_history_days": 7,
  "then": "archive",            // "archive" | "daily_snapshot" | "keep" | "drop"
  "archive_days": 365,          // how long the cold copy is kept (when then = archive)
  "org_may_extend": true,       // an organisation may keep more, never less
  "reason": "hourly per-cell value; the hourly series is kept in the archive"
}
```

- `full_history_days` (**N**): every version superseded less than N days ago is kept. "Superseded" means its
  `tx_to` is set; the age is measured from `tx_to`, not from when the version was written. This choice matters:
  an as-of read at time T needs exactly the versions that were current at T, which are the versions with
  `tx_to > T`. So **every as-of read at a time within the last N days returns exactly what it returned before the
  trim.** N is the promise: "runs of this type can be repeated exactly for N days".
- `then` says what happens to versions older than that:
  - `archive`: they are copied to the cold store (D3), recorded, then deleted from the registry;
  - `daily_snapshot`: for each record and each UTC day, the version that was current at the end of the day is kept,
    and the others are deleted (optionally archived first). This suits types where a day's last state is what
    matters, such as `city.cell_profile`. It does not suit types where every version carries a different hour of
    data, such as `cell.cams`;
  - `keep`: nothing older is removed. This is the same as having no setting;
  - `drop`: deleted without a cold copy. Allowed only for operational status that has no value as history (a
    schedule's `last_run`), and only when the owner says so in `reason`.
- **No setting means keep everything.** That is the safe default and today's behaviour. Retention is opt-in, per
  type.
- **Never trimmed, whatever the setting.** Types marked for audit (`x-retention: {"then": "keep", "audit": true}`:
  today `platform.audit_event` and `platform.component_installation`, which K2 already refuses) and person-owned
  records (p597) cannot be trimmed by any administrator. The list comes from the type definitions, not from the
  code. K2's hard-coded pair becomes the `audit` flag on those two types.
- **Holds.** A recorded `platform.retention_hold` on (type, organisation, optional id prefix, until) stops trims in
  its scope. It is for a study period (P1), an audit or a legal request. The trim job checks holds before every
  batch. A hold is generic. There is no "skip P1" in the code.

### D2. Who decides, and where it is recorded

- **The domain owner of the record type sets `x-retention`.** It is a change to the type definition, so it goes
  through ADR-0184's vocabulary request: the developer or the organisation asks, and the owner's people decide in
  the Task Inbox, with a reason. The request shows the evidence the owner needs: versions per current record,
  growth per day, the engines that read the type as-of and their look-back, and the expected reduction.
- **The network sets a floor for every type.** The platform domain (`airawatstandards`, ADR-0164 §6) publishes a
  `platform.retention_floor` record: the smallest N any type may have (proposed: **7 days**) and the types that are
  audit types. A type's setting below the floor is refused at validation, like any other schema error. The floor is
  there for audit and incident review: whatever the owner chooses, a week of complete history is always available.
- **An organisation may keep more, never less.** Under ADR-0163 each organisation runs its own copy. It may set a
  longer N or a longer archive time for itself (a `platform.retention_policy` record in its own tenant, changed
  through its own service workflow → case → Task Inbox), when the type says `org_may_extend`. It cannot go below the
  owner's setting or the floor.
- **The effective policy** for a (type, organisation) is the strictest-to-keep of the three: the floor, the owner's
  setting and the organisation's choice. Each trim run records which policy versions it applied (D3), so "why was
  this deleted?" always has an answer.

### D3. The trim job: small batches, resumable, recorded, and guarded

The retention job is the platform maintenance job of ADR-0166 §3. It runs in the kernel, the same way for every
organisation, and it replaces K2's one-shot delete.

**Unit of work.** One run handles one (type, organisation). The horizon is fixed when the run starts:
`H = start − N days`. The run removes only versions with `tx_to IS NOT NULL AND tx_to < H` (and, for
`daily_snapshot`, not the day-end versions). Versions written or superseded during the run are left for the next
run.

**Batches.** Each batch takes up to `batch_rows` versions in `seq` order (default 5,000) and does the following:
1. if the policy archives: write the batch to the cold store as one gzipped JSON-lines shard. Each line is the
   **whole version row**: `seq`, `id`, `kind`, `version`, `object`, `valid_from`, `valid_to`, `tx_from`, `tx_to`,
   `content_hash`, `retracted`, `agent`, `schema_version`. Then check that the shard is stored and its row count
   and digest match;
2. delete exactly those rows: `DELETE … WHERE seq = ANY(<batch>) AND tx_to IS NOT NULL AND tx_to < H`. The
   condition is repeated in the DELETE itself, so a current version can never be removed, even by a bug in the
   selection;
3. commit, update the run record (cursor = last `seq`, rows archived, rows deleted, shard ids), and wait before the
   next batch.

Each batch runs with the normal 60 s statement timeout. The timeout is never switched off.

**Rate and timing.**
- A rate limit (default 50,000 rows a minute) and a pause between batches.
- **Quiet windows** are deployment configuration, not code. Staging's are: not in minutes :42–:58 (the hourly air
  chain and P1's :50 run), not 20:50–21:40 (the backup's COPY), not 00:25–00:45 (the daily observations job and
  sensor-health's cut). Outside them the job prefers off-peak hours.
- The job does not run while an index build or a VACUUM FULL / repack runs on the table.

**Resumable.** The run record keeps the horizon, the cursor and the policy versions. If the kernel restarts or a
guard stops the run, the next start continues from the cursor with the same horizon. A run never restarts from
nothing.

**Disk guard.** Before each batch the job checks:
- free space on the database volume is at least the deployment's floor (staging: 3 GB);
- WAL on disk is below its limit (staging: 2 GB);
- if the cold store is on the same disk, the space the next shard needs is counted too.

If any check fails, the run pauses, the run record says why, and the operator gets a task (ADR-0166 §5). Deleting
frees space inside the table for new rows after VACUUM. Returning space to the operating system needs a repack or
VACUUM FULL. That is a separate, disruptive operator action, decided as ADR-0166 §6 describes, and never part of a
trim.

**After a run.** The job runs a plain `VACUUM (ANALYZE)` on the table when the run deleted more than a set share of
its rows (default 2 %). It never runs VACUUM FULL.

**The run record.** Every run writes a `platform.retention_run` in the organisation's tenant:
- the type, the horizon, the effective policy and the versions of the records it came from;
- start, end and status (`running`, `paused: <reason>`, `done`, `failed: <reason>`);
- rows seen, archived and deleted, and the cursor;
- the cold-store manifest ids (`platform.archive`, as today, extended with the whole-row format);
- **`history_complete_from`**: the earliest time from which as-of reads are still exact (`H` for `archive` and
  `drop`; for `daily_snapshot`, `H`, with day-end snapshots before it).

The record is written before the first delete and updated as the run goes. It is the receipt ADR-0166 §3 asks for.

**K2 is replaced.**
- `POST /v1/registry/archive` with `trim_history` becomes "start a retention run now" for one (type, organisation):
  it uses the effective policy, batches and guards. It never deletes inline in the request.
- A trim with no policy (today's "delete all superseded versions") is refused, because no setting means keep
  everything.
- `purge` (deleting every version of a type, including current ones) stays a separate, archived-first operator
  action. It uses the same batching and the same run record.
- Tenant administrators can no longer start a trim. An organisation's administrator requests one, the run follows
  the policy, and the request is a case in the Task Inbox.

### D4. As-of reads before the retained history fail clearly

- The kernel knows, for each (type, organisation), the latest `history_complete_from` from the run records (cached;
  refreshed when a run finishes).
- An as-of read (`known_as_of = T`) on a type whose history is complete only from `C`, with `T < C`, **fails** with
  an error that names the type, the organisation and the date: *"History of `cell.cams` for kmc is kept from
  2026-12-24T12:00Z. This read asks for 2026-12-20T00:00Z. Ask for a later time, or restore the archive
  `platform/archive/…`."* The HTTP status is 410 Gone, and the response carries `history_complete_from` and the
  archive manifest ids.
- It never quietly returns current data, and it never returns "no record" as if the record had not existed.
- For `daily_snapshot` types a caller may opt in with `history: "snapshot"`. The read then resolves to the day-end
  snapshot at or before T, and the response says `resolution: "daily"`. The default is still the clear error.
- Current-state reads and valid-time reads at the present are not affected: they read current versions, and a trim
  never touches those.
- **Engines.** An engine run that reads as-of records `known_as_of` already. When a run must stay repeatable for
  longer than the type's N (for example a published report), the run keeps a copy of its input (the cut) with the
  run's evidence, as ADR-0058 provenance allows, instead of making every organisation keep the whole history. The
  engine's manifest declares its as-of look-back, and the owner request in D2 shows it.

The trims shorten the walk for as-of reads, but they do not make them fast on their own. On `cell.cams`, even 7
days of hourly history is 168 versions a cell. Fast as-of reads for recent cuts need the kernel change in the index
plan's option (b2): "current rows in the window, plus versions closed after the cut", with an index on
(type, organisation, `tx_to`) for closed versions. The trim job needs the same index to find its candidates without
a scan, so the two come together (see *Stages*).

### D5. Writers: no versions without a change

- **The kernel already skips identical writes.** `put` compares the content hash and valid times with the current
  version and returns the existing version when nothing changed (REG-STORE-003/004, live `pg_store.put`). No kernel
  change is needed for that. The churn we see is from writes that do change content.
- **Bookkeeping is not record content.** A writer must not put run timestamps, fetch times or counters into a record
  when the record's meaning has not changed. The scheduler's `last_run` and `next_run` belong to the run log or to
  a status that is not versioned (ADR-0166 §4), not to a new version of the schedule every minute. Until that
  change, `platform.schedule` gets `then: drop` with a short N.
- **A time series is not one record rewritten.** A value for each hour should be its own record (one id for each
  place and hour, written once), as the P1 series ids already are. The "latest" value is then a current-state query,
  or a latest record with a short N. For `cell.cams`, the choice between "readers use the series ids" and "keep the
  per-cell latest record with short retention" belongs to the CAMS driver's and the air engines' owners. Until they
  decide, D1's archive policy bounds the cost.
- **The kernel does not ignore changed fields.** We considered letting a type list fields to leave out of the
  content hash. We rejected it: the new value would be lost, which is overwriting by another name.
- **Owners see churn.** ADR-0166 §5's "top growers" report shows versions per current record for each type and
  organisation. A ratio over a threshold (proposed: 10) becomes a task for the type's owner, asking for a retention
  setting or a writer fix.

### D6. Rollout: `cell.cams` first, dev tenants first

1. **Build and test the mechanism** in the reference implementation: the `x-retention` validation, the floor and
   holds, the batched job, the run record, the D4 error and a restore tool. Conformance tests cover:
   - current versions are never deleted;
   - an as-of read at T ≥ `history_complete_from` returns the same rows (same hash) before and after a trim;
   - an as-of read at T < `history_complete_from` gets the 410 error;
   - the job resumes after it is killed, and the disk guard pauses it.
2. **Owner request** for `cell.cams` (proposed: N = 7 days, `then: archive`, archive kept 365 days). The CAMS driver
   and air engine owners confirm that their as-of look-back for repeatable runs is within 7 days, and that
   sensor-health's `cell.cams` as-of context read is the intended input.
3. **Staging dev tenants first.** Start with airawatdeveloper, then janaagraha and new-delhi, during quiet
   windows, with the guards on. Measure rows deleted, time taken, WAL written, and free space before and after the
   VACUUM.
4. **kmc after P1, with the owner's OK.** A `platform.retention_hold` on kmc `cell.cams` is in place from the start
   and is lifted only when P1 has ended and the owner says so. The P1 series ids are current records with almost no
   history (44 k versions for 38.7 k ids). The trim touches their superseded re-issues only after the hold is lifted.
5. **Then `platform.schedule`** (N = 7 days, `then: drop`, about 640 k versions) and **`city.cell_profile`**
   (`daily_snapshot`), each through its owner's request.

**Expected effect for `cell.cams`** (estimates from today's counts; "now" means if the policy ran today):

| | versions | |
|---|---|---|
| today | 7.63 M (155 k current) | grows about 0.8 M a day |
| removed by a first run at N = 7 | about 2.3 M | kmc about 0.8 M, airawatdeveloper about 1.4 M, janaagraha about 0.1 M |
| kept at steady state, N = 7 | about 5.7 M | 33 k cells rewritten hourly × 24 × 7, plus current records |
| without retention, one month from now | about 32 M | more than today's whole table |

A `cell.cams` version is about 1.4 KB of row data (measured) plus about 0.3 KB of index entries in the six indexes
that cover every version. The first run therefore frees about **4 GB** for reuse inside the table. More
importantly, it caps `cell.cams` at about 10 GB instead of growing by roughly 1.3 GB a day. The archive is gzipped
JSON lines, an estimated 150–250 bytes a version, so about 0.5 GB for the first run. It must go to a store that is not on the
database's disk, or the guard must count it.

**Verification for each (type, organisation)**, in one REPEATABLE READ snapshot before and after:
- the count of current ids and an md5 over (id, content_hash) of current versions are unchanged;
- an as-of read at `history_complete_from + 1 h` gives the same md5 as before;
- an as-of read at `history_complete_from − 1 h` gives the 410 error;
- the run record's archived, deleted and manifest row counts agree;
- for kmc after P1, the next P1-style extract and the next engine cuts give the same rows as before the trim.

**Rollback.** The restore tool reads a run's archive shards and inserts the rows back with their original `seq`,
times, version, hash and agent. This is possible because the deleted versions are all closed, so they never clash
with the one-current-version rule. It then records a `platform.retention_run` of kind `restore` and moves
`history_complete_from` back. A restore is checked with the same md5s. With `then: drop` there is no rollback,
which is why `drop` is allowed only for status data and needs the owner's reason.

## Evidence (staging, 2026-12-31, read-only)

Every query filtered on `(object #>> '{schema}')` and an id prefix, under `statement_timeout = 60000`.

**Table:** `registry_version` 59 GB of rows + 12 GB of indexes (database 71 GB). 23.2 M versions, 10.4 M current.
Disk `/` 120 GB, 112 GB used, 8.9 GB free. WAL 784 MB. `n_tup_del` 31 M since the last statistics reset (earlier
K2 trims and purges); the last `platform.archive` manifest is `cell.crowd_density` trim_history, 34,608 rows,
2026-09-06.

**Versions per current record, the largest types** (all versions from the `rv_schema` statistics; current from
`rv_live_schema_idc`, with exact bounded counts where marked):

| type | all versions | current | versions per current |
|---|---|---|---|
| cell.cams | 7.63 M | 155 k | 49 |
| platform.event | 4.28 M | 2.16 M | 2.0 |
| air.quality | 4.04 M | 3.99 M | 1.0 |
| tax.property_view | 795 k | 361 k | 2.2 |
| platform.schedule | 670,390 (exact) | 71 (exact) | **9,442** |
| geo.osm_feature | 559 k | 554 k | 1.0 |
| city.cell_profile | 528 k | 11,288 (exact, all janaagraha) | 47 |
| cell.boundary_layer | 432 k | 97 k | 4.4 |
| air.sensor_reading | 405 k | 396 k | 1.0 |
| water.complaint | 349 k | 97 k | 3.6 |
| cell.weather_forecast | 292 k | 32 k | 9.2 |
| tax.assessment | 287 k | 170 k | 1.7 |
| news.item | 120 k | about 12 k | about 10 |
| works.work_order | 82 k | 38 k | 2.2 |

Every other type in the statistics (media.frame, device.stream_health, geo.*, vision.detection, …) has about 1.0
version per current record.

**`cell.cams` in detail** (current records, exact bounded counts):

| organisation | per-cell latest records | series records | latest rewritten hourly? |
|---|---|---|---|
| kmc | 8,789 | 38,725 | yes: one cell has 253 versions since 2026-12-20, 24 in the last 24 h |
| airawatdeveloper | 24,277 | 21,829 | yes: one cell has 226 versions since 2026-12-22, 24 in the last 24 h |
| janaagraha | 11,118 | 8,475 | no: one cell has 12 versions, last on 2026-11-24 |
| new-delhi | 24,277 | 8,200 | no: one cell has 1 version |

- kmc series ids: 44,387 versions for 38,725 ids (1.15 each).
- A bounded count of kmc's per-cell latest versions hit the 60 s timeout. 8,789 cells × about 250 versions is
  about 2.2 M.
- One version is about 1,425 bytes (row size, average over the 253 versions of one cell). Each version holds one
  hour (`observed_at`). The 8,789 kmc cells are derived from 25 CAMS grid points (`prov.grid_points`).
- Registry growth: `seq` rose 0.86 M from 2026-12-30 12:10 to 2026-12-31 12:10, and 5.35 M over the 6 days from
  2026-12-24.

**`platform.schedule`:** 71 current schedules, 670,390 versions. `nashik/rtsp-ingest-frames`,
`crowd-sim-vision-frames` and `crowd-count-frames` have 161,609, 161,544 and 161,539 versions (cron `* * * * *`,
first version 2026-09-08). The two latest versions of one differ only in `last_run` and `next_run`.

**`city.cell_profile`:** one janaagraha cell has 49 versions from 2026-11-11 to 2026-12-31, about one a day,
1,903 bytes each.

**K2 as live today** (`airawat-kernel`, `/app/api/app.py` 837–930, `/app/services/registry/pg_store.py` 765–805):
- `trim_history` without `archive` runs `REG.purge_versions(...)` inline: one `DELETE FROM registry_version WHERE
  schema = … AND tx_to IS NOT NULL [AND id prefix]` with `SET statement_timeout = 0`.
- The archive path streams `object::text` only.
- Admin roles include tenant administrators for their own tenant.

## Consequences

- High-churn types stop growing without limit. The table, its all-version indexes and every as-of walk are bounded
  by the owner's N.
- The promise becomes explicit: "this type's runs can be repeated exactly for N days". Before, it was implicit,
  unlimited and unaffordable. Runs that need longer keep their own input copy.
- An as-of read older than the history now fails loudly. Some callers that today get a silently partial answer
  will see errors; that is intended.
- Domain owners get a new duty: set retention for their churning types, with the evidence in front of them.
- The trim job and the restore tool are new kernel code that deletes data. They get the review and conformance
  tests of anything on the registry's write path.
- Freed space is reused by the table but not returned to the disk until a repack or ADR-0166's partitioned
  registry. On staging the first runs make room for growth; they do not shrink the 59 GB file.
- K2's inline trim and tenant-admin trim go away. Any script that calls them will get a refusal or a queued run.

## Alternatives considered

1. **Keep K2 and run it by hand.** Rejected. It deletes all history at once with no age limit, it breaks repeatable
   runs and P1's provenance, it bursts WAL on a full disk, and its archive cannot restore versions as they were.
2. **Hard-code a list of trimmed types in the kernel.** Rejected. That is per-use-case code, and it takes the
   decision from the domain owner.
3. **Overwrite the per-cell latest record in place** (latest-wins with no versions). Rejected for registry records:
   it breaks the never-overwrite rule and as-of reads. ADR-0166 §4 allows latest-wins only for operational status
   kept outside the versioned registry.
4. **Leave out volatile fields from the content hash.** Rejected (D5): the new value would be lost.
5. **Only make as-of reads faster (indexes), keep all history.** Necessary but not enough. Indexes do not stop
   about 0.8 M versions a day from filling an 8.9 GB margin.
6. **Drop old time partitions** (ADR-0166 §4). This is the right long-term mechanism and the policy here carries
   over to it. It needs the registry conversion and room for two copies of the table, which staging does not have.
   The batched trim is what works today.

## Stages

1. This ADR accepted; the network floor record proposed by `airawatstandards`.
2. Kernel slice (reviewed image, not during P1):
   - `x-retention` validation, floor and holds;
   - the closed-version index on (type, organisation, `tx_to`) WHERE `tx_to IS NOT NULL`, built CONCURRENTLY in a
     quiet window;
   - the batched job with guards and run records; the D4 error; the restore tool;
   - K2's trim replaced;
   - the as-of narrow plan of option (b2).
3. `cell.cams` on staging dev tenants (D6 step 3).
4. kmc `cell.cams` after P1 with the owner's OK; then `platform.schedule` and `city.cell_profile`.
5. The scheduler stops versioning `last_run`/`next_run`; the CAMS owners choose series or short-retention latest.

## What we measure

- Versions per current record and growth per day, per type and organisation (ADR-0166 §5).
- For each run: rows archived and deleted, duration, WAL written, pauses and why.
- As-of read latency on `cell.cams` and the count of statement timeouts, before and after.
- 410 "history not retained" errors per caller. A steady stream from one engine means its look-back is longer than
  the type's N.

## Open questions for the owner

1. The network floor: 7 days of complete history for every type, or longer (for example 30 days for audit)?
2. `cell.cams`: N = 7 days with a 365-day archive, or a shorter N once the CAMS owners move readers to the series
   ids?
3. Where the cold store lives on staging. The file store on the same disk only moves the space problem. Is an
   off-host bucket available?
4. Should `drop` be allowed at all, or should every trim archive first, even for schedule status?
5. Should the error for an as-of read before the history be 410 Gone, or a 409 with a machine-readable reason, to
   match the kernel's other refusals?
