# Gate 4, workstream A: storage assurance, backup and disaster recovery, platform PRs

## A1. Storage migration assurance (migration not repeated)

| Requirement | Evidence | Result |
|---|---|---|
| Clean PostgreSQL shutdown | Postgres log: `checkpoint starting: shutdown immediate` → `checkpoint complete` → `database system is shut down` at 10:18:16 UTC. At start: `database system was shut down at 10:18:15` and `ready to accept connections`, with **no crash recovery and no redo**. | ✅ clean |
| Copy integrity | Before the switch, an rsync dry run found **0 differences** for both volumes (PQ-558). | ✅ |
| Filestore reference integrity | All 34,634 file hashes referenced by current records were checked against the 102,402 files on `/data`. **34,632 are present.** The 2 missing are OSM extract (`OSM_PBF`) assets that 8 component-asset records from August reference (bmc, kmc, nashik osm drivers). They are **also absent from the pre-move copy**, so the gap predates the migration. | ✅ the migration lost nothing; 2 old OSM assets need re-uploading (osm drivers) |
| Database restorable | A full dump was taken and restored in an isolated Postgres (A2 below). | see A2 |
| Mount persistence after restart | `findmnt --verify` reports no errors. Both bind mounts are systemd units ordered **before docker.service**, with `x-systemd.requires-mounts-for=/data`. Containers use `unless-stopped`. | ✅ by configuration. Not proven by a reboot: a reboot is the owner's decision. |
| Fails closed if `/data` is missing | The empty mount-point folders underneath the binds were made **immutable** (`chattr +i`, verified through a non-recursive bind). On a throwaway volume, a container trying to initialise a database in an unmounted, immutable folder got **"cannot write"**. If `/data` is absent at boot, the binds are skipped (`nofail`) and Postgres and the filestore **cannot start against the empty root-disk folder**. | ✅ |
| Authentication, tenant isolation, component execution | A signed-in call and a run-token call after the cutover (PQ-558). The scheduler loaded 47 schedules after reload. | ✅ |
| Scheduler and subscriptions | **Finding:** the automation service loaded **0 subscriptions** after the cutover (10:21 UTC), because it started before the kernel was ready. It was found and reloaded at about 10:45 (**2 subscriptions**). In those ~25 minutes, subscription-driven actions would not have fired. Kanpur has none active, and no officer-facing flow was affected. | ✅ fixed; the cutover and rollback scripts now reload **both** services |
| Ownership and permissions | Postgres data: uid 70, mode 700. Filestore: root, mode 755. Identical on the original, `/data` and the mount point (numeric ids preserved). | ✅ |
| Rollback includes post-cutover writes | `move_volumes.sh rollback` was rewritten. With services stopped, it syncs `/data` back over `_data.pre-move` and verifies 0 differences before switching. It removes the fstab lines and immutability, and reloads the scheduler and automation. **Writes made after the cutover are kept.** | ✅ (script; not executed) |
| Originals retained | `_data.pre-move` copies are kept until off-host backups **and** a restore test are done (about 83 GB on the root disk). | kept |

## A2. Backup and disaster recovery

**Scripts** (ops repo, `tools/backup/`):
- `airawat_backup.sh` (nightly);
- `restore_test.sh` (isolated restore and checks).

| Item | What | How |
|---|---|---|
| Kernel database | All governed schemas, records, full version history, audit, KV, schema metadata | `pg_dump -Fc` (a consistent snapshot) + sha256 + table manifest |
| Filestore and analytical files | Content-addressed, immutable objects (14 GB) | Daily rsync snapshots with hard links (only new objects take space); off-host sync of new objects only |
| Platform configuration | Compose and override files, `deploy/`, identity, netfiles, app bundles, agent runtime, sim systems, Vault storage | `tar.gz` + sha256. `.env` and other secrets are included **only age-encrypted** to the owner's public key. **Vault unseal keys are never in a backup.** |
| Governed schemas and metadata | In the kernel database (`registry_schema_meta` and schema records) | Covered by the database dump |
| Model and experiment artefacts | Filestore objects plus the docs repo (Model Lab configs, results, scripts, immutable dataset hashes) | Filestore backup + git |
| Off-host copy | `OFFHOST_TARGET` (S3 bucket in another region, or another host) | Every file leaving the host is age-encrypted. **Without a target the run exits with code 3**, so monitoring sees "no off-host copy". |

**Objectives (proposed):**

| | Proposal | Basis |
|---|---|---|
| Frequency | Nightly at 02:30 IST, under `ionice`/`nice`. The first dump took about 9 minutes. | Measured 2026-12-20 |
| RPO | **24 hours** now. **About 5 minutes** once WAL archiving to the same bucket is added (recommended next step). | |
| RTO | Database restore measured at **23 minutes** (2 CPUs, isolated). A full rebuild (host + images + restore + filestore copy) is estimated at 2–4 hours. | Isolated restore test |
| Retention | Local: 7 daily dumps, 7 filestore snapshots, 14 config archives. Off-host: 7 daily, 4 weekly and 6 monthly, by bucket lifecycle. | |
| Encryption | age (X25519) to the owner's public key. The private key stays offline with the owner. Bucket SSE as well. | |
| Access | A bucket policy allowing write-only `PutObject` from the host's role (no delete, so ransomware cannot remove backups), plus object lock. Reading is for the owner only. | |
| Restore test | **Monthly** (`restore_test.sh`), plus after every schema-provisioning change. Results go to `/data/restore-test/RESULT.json`. | |

**First backup and isolated restore (2026-12-20):**
- **Dump:** `kernel-20261220T1047Z.dump`, 1.78 GB. Took about 9 minutes, exit 0, sha256 verified before the restore.
- **Restore:** into `restoretest-pg`, with `--network none`, 2 CPUs and 4 GB, data on `/data/restore-test`. Live services were not touched.
- **RESTORE RESULT: success.**
  - pg_restore exited 0 in 1,389 s (23 min).
  - 13,964,128 registry versions were restored.
  - The newest seq is 89,226,743. Live was 89,228,723 at check time, consistent with the writes made after the dump.
  - KV: 4,057 rows = live. Schema metadata: 10 = live. Indexes: 12 = live.
  - The test container and its data were removed afterwards (`/data/restore-test/RESULT.json`).
- **Not yet tested:** a restore from an **off-host** copy. That needs the target to be provisioned.

**Still needed from the owner:**
1. An off-host target: an S3 bucket in a second region with object lock, plus an instance role or write-only key installed by an admin.
2. An age public key, from the owner, for encryption.
3. Approval to install the nightly systemd timer.

Deleting the `_data.pre-move` copies is requested **only after** the first off-host copy **and** a restore test from that off-host copy have both succeeded.

## A3. Platform PRs

| PR | State | Next step |
|---|---|---|
| **#92** kanpur-idss 0.2.4 (assurance + diagnostics) | **Merged** `5ac0575b` | Publish, approve and install through the normal process (devrick, then steward, then kanpur-admin). Then one `IDSS_DIAG` run confirms the timestamp labelling (B2). |
| **#91** kernel uninstall | Reviewed (`a3_pr91_review.md`): **merge after fixes**. 304 tests pass. 8 probe tests each confirm a defect. | Six fixes (below). Not deployed: kernel change, separate approval. |
| **#93** decision-router 0.4.1 (new) | Open, 5 tests | Review, then publish. A **precondition for a safe routing test.** |

**PR #91 defects** (detail and file:line in `a3_pr91_review.md`):
1. **The audit is written last.** A partial failure loses it, and a retry records empty details. (High)
2. **No lock between install and uninstall.** A concurrent reinstall can be revoked, or can bring back a revoked token. (High)
3. **Subscriptions are disabled without an event,** so the automation service keeps firing them until it restarts. (High)
4. **The scheduler writes back its cached schedule** after an in-flight run, re-enabling it. (High)
5. **The scheduler falls back to another tenant's installation token** when the tenant has none: after kmc uninstalls, kmc's schedule would run with bmc's token. **This is an existing cross-tenant bug,** and uninstall makes it reachable. It should be fixed independently of #91. (High)
6. **`complete` is reported true when the network URL is unset,** and roles disagree between the kernel and the network. (Medium-High)

Also: credentials that survive (bundle members, dev tokens, the legacy admission key, warm connector containers), and a weak audit trail. Tenant isolation of the endpoint itself is sound.

**Isolated routing test: a safety finding.**
- The installed router routes **every** actionable recommendation on every run, not only the one that triggered it.
- Kanpur has **two real, never-routed recommendations from September**:
  - `waste-segregation-compliance`;
  - `welfare-residential-density-city`.
- Any router run, including the Gate 3 test plan, would route them to whatever `DECIDER` the installation names. Today that is an officer role.
- Gate 3's plan also assumed the subscription body could set `DECIDER`. It cannot: `DECIDER` is installation configuration.
- **The test is therefore postponed until #93 is published.** The revised plan, for kanpur-admin:
  1. Create the role `air.routing-test`, with only a named test account.
  2. Install router 0.4.1 with `DECIDER=role://kmc/air.routing-test`.
  3. Add a new subscription `ds:kmc:platform/subscription/router-test` with `match.where = {produced_by: "stage0-routing-test"}`.
  4. Run the Stage 0 `routing_test`. Its test record must carry a `proposed_action`, or the router treats it as not actionable. Expect exactly one case, task and Inbox item, addressed to `air.routing-test`. Then retract them.
  5. Separately, the owner decides what to do with the two September recommendations before any production routing is restored.

## A4. Governed record types (proposals for the domain owners; nothing filed)

| Manifest | Content | Owner |
|---|---|---|
| `air-sensor-reading-0.4.json` | `air.sensor_reading` 0.4.0 = 0.3.0 plus:<br>• **`space` optional**, with `quality.unplaced = true` (valid readings are kept and never given an invented location);<br>• `window` {start, end, label convention, timezone of label, aggregation, samples, basis};<br>• `available_at`;<br>• `location_ref`;<br>• retention hint **indefinite** (it was 90 days and never enforced; raw observations are authoritative).<br>Validated: 0.3-shaped records and unplaced records both validate. | air domain (airawatstandards) |
| `platform-ingestion-0.1.json` | `platform.ingestion_run` 0.1.0 (counts by stratum, missing and unplaced entities, source errors, gaps, checkpoint, and a **classification separating ingestion failure, source unavailable and sensor silent**). `platform.ingestion_gap` 0.1.0 (gap ledger with attempts). | platform domain |
| `air-intelligence-0.2.json` (updated) | `air.sensor` location history is now typed: lat, lon, valid_from, valid_to, source, confidence, verified, note. Readings join by time, never to the latest location. Plus the Gate 2 analytical types: `air.quality` 0.2, `air.sensor_assessment`, `air.sensor_profile`, `air.diagnosis`, `air.field_report`. | air domain |
| `intelligence-model-lab-0.3.json` (Gate 2) | Generic experiment records (eval_run and eval_result 0.3, `intelligence.dataset`, `intelligence.model`) | intelligence domain |

Filing: each domain owner runs `bash tenant-bootstrap/bootstrap.sh manifests/<file>.json`.
