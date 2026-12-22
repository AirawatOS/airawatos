# Storage, backup and recovery plan (Gate 3)

## 1. Measured state (2026-12-20)

**Disk:** 120 GB root, 13 GB free (90%). The Docker volumes `airawatos_kernel_pg` (69 GB) and `airawatos_filestore_data` (14 GB) share it.

**Registry `registry_version`:** 59 GB of table + 10 GB of indexes, 13.7M row versions, about 13 GB of live tuples.
- About **45 GB is reusable space inside the table**. Postgres reuses it for new rows, so registry growth fills it before the disk grows. **It is not filesystem capacity**, and it can only be returned through a compaction.

**Growth:**

| Store | Rate |
|---|---|
| Registry (written row data, 1% sample) | Nov 6.8 GB, 1–20 Dec 3.0 GB (≈ 4.5 GB/month). The largest steady writer is Janaagraha's hourly grid. |
| Filestore | +0.57 GB per 30 days |

**Air Intelligence (Kanpur) footprint:**
- **Recovery:** about 75k sensor-hours, ≈ 75 MB of registry data.
- **Offline datasets:** ≈ 50 MB per four months, ≈ 150 MB per year.

**Backups:** **none automated**. The only database dump was an August pre-deploy file (now archived off-host). The recovery used a **targeted** snapshot of Kanpur's readings (159,648 rows, sha256 recorded, copied off-host) plus a rollback-by-id list, which suits an additive write.

## 2. Storage classes (no deletion without an approved policy)

| Class | Examples | Store | Retention | Recovery |
|---|---|---|---|---|
| Authoritative source history | Readings, reference data, context series, fires, decisions, field reports | Registry (bitemporal) | Permanent | Nightly database backup + WAL (point-in-time) |
| Current operational projections | Latest-48 h `air.quality`, current profiles | Registry, bounded | Rolling; older versions compacted only under the approved policy | Rebuildable from history files |
| Historical analytical outputs | Hourly grids, daily assessments | Filestore Parquet + `intelligence.dataset` | 24 months, then archive | Filestore backup; rebuildable from sources + code version |
| Experiment artefacts | Predictions, truth, configs, scored results | Filestore + `intelligence.eval_*` | Champions permanent; others 12 months | Reproducible from dataset hashes |
| Model artefacts | Calibration and estimation models | Filestore + `intelligence.model` | While referenced + 12 months | Filestore backup |
| Temporary / reproducible | Exports, scratch, run-local files | Run-local / tmp | Deleted at run end | Re-run |

## 3. Backup and recovery architecture (proposed; the owner provisions)

1. **Database:** nightly `pg_dump -Fc` of the kernel database, plus continuous WAL archiving (e.g. `wal-g` or pgBackRest) to **off-host object storage**.
   - Retention: 7 daily, 4 weekly and 6 monthly dumps; WAL for 7 days.
   - Writes go straight to object storage, **never to the root disk**.
2. **Filestore:** nightly incremental sync of the volume to object storage (content-addressed, so it dedups naturally).
3. **Secrets (Vault):** its own snapshot to a separate encrypted bucket. Never in the data backup.
4. **Restore tests:**
   - monthly: restore the latest dump to a scratch instance and verify row counts per organisation and a sample of record hashes;
   - quarterly: a point-in-time restore drill;
   - results are recorded.
5. **Runbooks:**
   - per-organisation restore: export from the restored scratch instance, then a governed re-import;
   - whole-platform restore;
   - an RTO/RPO target (proposed: RPO 1 h with WAL, RTO 4 h).

## 4. Capacity

- **Separate data volume ≥ 250 GB**, holding the Postgres and filestore volumes (or grow the root volume to 250 GB). The sizing rationale:
  - current use is 83 GB;
  - compaction needs about 25 GB of working space;
  - 12 months at the measured ≈ 4.5 GB/month is about 55 GB;
  - plus a 25% free floor.
- **Off-host backup storage** of about 2× the database dump size plus WAL. A 13 GB live set compresses to about 4–6 GB per dump, so roughly 60–100 GB with retention.
- **After the move**, a **reviewed** compaction plan for `registry_version`:
  - a `pg_repack`-style online rebuild, or `VACUUM FULL` in a downtime window;
  - only with a verified backup and a written migration and retention plan;
  - **no historical versions are removed.**

## 5. Janaagraha hourly grid (platform storage issue)

- **Size:** about 4M live `air.quality` rows (~3 GB), still growing; one row per cell per hour as live registry records.
- **Migration** (needs Janaagraha's administrator and the retention policy):
  1. new grids are written as `air.quality` 0.2 with a **48-hour bounded projection** plus daily Parquet (`intelligence.dataset`);
  2. existing history is exported to Parquet and verified by hash;
  3. only then, under the approved policy, old live rows are compacted.

## 6. Safety thresholds used in operations

| Threshold | Action |
|---|---|
| Free disk < 8 GB | Recovery runs stop (enforced by the recovery loop) |
| Free disk < 15% | No new bulk writes |
| Free disk < 10% | Alert the owner |
