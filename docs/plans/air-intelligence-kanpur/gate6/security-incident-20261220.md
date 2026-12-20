# Security incident 2026-12-20: cross-tenant component execution (staging)

**Separate from the Air Intelligence programme.**

**Status:**
- Evidence preserved.
- Scope established for writes. Reads cannot be audited.
- Fixes written and tested on copies of the deployed code.
- **Containment is not yet deployed: awaiting your approval.**

## 1. What happened

The staging scheduler (`/app/reference/scheduler.py`, `_installed_for`) returned another organisation's installation when the requesting organisation had none. That installation's run token came with it. So a run requested for organisation T executed with organisation U's credentials and grants.

The scheduler's `POST /run` also accepts any caller on the internal Docker network, with no authentication.

## 2. Evidence preserved (2026-12-20 13:20 UTC)

`/data/backups/incident-20261220/` on staging, **immutable** (`chattr +i`) with SHA256SUMS:
- container logs (all rotations kept) for scheduler, app-host, kernel, automation and network;
- the deployed `scheduler.py`;
- the app-host pipeline excerpt;
- the full-history writer scan;
- the kernel dump `kernel-20261220T1047Z.dump` (1.78 GB). This is the registry state at 10:47 UTC, kept out of normal backup retention.

The backup clean-up now skips held files instead of failing.

## 3. Affected organisations, records and credentials

| Credential used (installation) | Owner org | Ran on behalf of | Effect | When | Records |
|---|---|---|---|---|---|
| `ds:airawat:driver/osm-roads` run token | **bmc** | new-delhi, kmc, amritsar, nashik, lucknow | wrote OSM road features into each tenant's own namespace | 27 Aug – 9 Sep | 234,360 · 36,063 · 20,793 · 16,645 · 990 |
| `ds:airawat:engine/embed-chunks` run token | **airawat** (platform) | kmc | read kmc document sections and wrote embeddings into kmc | 19–21 Aug | 4,046 |
| `ds:airawat:pipeline/city-baseline` | **bmc** | kmc | started the road-layer run | 21 Aug | 1 |

- **Documents involved:** kmc's knowledge document sections, read by the embed-chunks run under the platform tenant's installation (19–21 August).
- **No other organisation's data was copied into another namespace.** Every write landed in the requesting tenant's own namespace.
- **Disclosure:** reads aren't logged, so it can't be shown that bmc's or airawat's grants were used to *read* other data. The components involved are a road-data fetcher (public OSM) and an embedder of the requesting tenant's own sections. Neither is designed to read other tenants' data.

**Credentials to rotate** (after the fix is deployed):
- bmc `osm-roads` and `city-baseline`;
- airawat `embed-chunks`.

These are run tokens bound to installations. Rotating means **reinstalling each component in its owner's organisation**, done by that organisation's administrator. That mints a new run token and revokes the old one. I don't do this myself.

**Other paths still open:**
- Any tenant admin's "Run now" with any component id.
- The knowledge pipeline in tenants without their own `doc-acquire` (installed only for kmc).
- Any container on `airawatos_default` calling `/run` (22 platform containers, plus `connector-demo-connector` and `vms-fixture`).
- No enabled schedule or subscription is currently exposed: 0 of 51.

## 4. Legitimacy of the affected records (no deletion)

| Records | Integrity | Authorisation | Provenance | Recommendation |
|---|---|---|---|---|
| 308,851 OSM road features in 5 tenants | Content from OpenStreetMap through the documented driver, unmodified | **Not authorised:** written under bmc's installation | `agent = component://ds:airawat:driver/osm-roads`. The record doesn't show which tenant's token was used. | **Keep**, add a provenance note (a new version with `prov.incident = "2026-12-20 cross-tenant execution"`), or re-fetch under each tenant's own `osm-roads` install (all five now have `ds:airawatdeveloper:driver/osm-roads` installed) and retract the old ones. **Owner decision per tenant.** |
| 4,046 kmc embeddings | Derived from kmc's own sections | Not authorised: platform-tenant installation | as above | Re-embed under kmc's own installation once installed, then retract. Or keep with a provenance note. |
| 29,609 platform-app writes into `airawat` (Aug) and 6,703 dev-tenant writes | Probably legitimate (early app behaviour; Studio dev runs) | To verify | — | Verify against the Studio run history. No action until then. |

## 5. Remediation (code written and tested; deployment needs approval)

| # | Change | Where | Tests |
|---|---|---|---|
| R1 | Scheduler: a run for T uses **only T's installation and token**. No tenant → only a tenantless legacy record. | `main`: PR #94 · staging: `patches/2026-12-20-scheduler-tenant-isolation.py` | PR: 5 unit tests (2 fail on the old code). Staging patch: 5 install checks on a copy of the deployed file. |
| R2 | Interim caller gate on staging `/run`, `/reload` and `/tests`: only app-host and automation, resolved by name at request time. Others get 403 and a log line. Fails closed if nothing resolves. | same staging patch | 4 caller checks (allowed ×2, other container refused, nothing resolves → refused) |
| R3 | Knowledge pipeline: mandatory steps must be installed **in the uploader's organisation**, or nothing runs and the document is marked failed with the reason. The optional step is skipped with a recorded reason. If installations can't be read → fail closed. | staging: `patches/2026-12-20-ingest-own-install-only.py` | 5 scenarios on a copy of the deployed file |
| R4 | `main`: port the same pipeline rule (main's pipeline is an older host-subprocess form) and keep the ADR-0124 token gate enforced | follow-up PR | — |

## 6. Deployment plan (for your approval)

**Pre-checks:**
- No index build running (`pg_stat_progress_create_index` empty).
- The December backfill finished, or paused at a checkpoint.
- Back up the deployed `scheduler.py` and `app_host.py` to `*.bak-20261220`.

| Step | Action | Verify | Roll back |
|---|---|---|---|
| D1 | Apply R1 + R2 to `/app/reference/scheduler.py` in `airawat-scheduler`. **Restart** the container (no recreate). Reload schedules. | `/healthz` ok. 47 schedules loaded. | Restore `.bak`, restart |
| D2 | Apply R3 to `/app/reference/app_host.py` in `airawat-app-host`, restart | `/session` 200. Signed-in call ok. | Restore `.bak`, restart |
| D3 | **Security regression tests** (below) | all pass | roll back D1/D2 |
| D4 | The affected owners reinstall `osm-roads`/`city-baseline` (bmc) and `embed-chunks` (airawat) to rotate the run tokens | old token refused | — |
| D5 | Log PQ. Leave the incident folder in place. | — | — |

**Security regression tests (D3), run on staging with a test component installed only in `airawatdeveloper`:**
1. **A component runs only with an installation in the requesting tenant.** Run now as a kmc admin → `not installed for tenant 'kmc'`, and 0 records written anywhere.
2. **The token belongs to the requesting tenant and component.** A run for `airawatdeveloper` succeeds, and every record it writes is under `ds:airawatdeveloper:`.
3. **Scheduled and manual runs follow the same rule.** A schedule in kmc for the same component → refused, with the same message.
4. **Document uploads can't use another tenant's installation.** Upload a document in janaagraha (no `doc-acquire`) → document `failed: doc-acquire not installed in this organisation`, and no run.
5. **Missing installation fails closed.** As in 1 and 4. Kernel component list unreadable → document failed: `cannot verify`.
6. **Unauthorised internal requests are rejected.** `POST scheduler:8103/run` from `airawat-workflow` and from `connector-demo-connector` → 403.
7. **Legitimate runs still work.** The kmc kanpur-idss hourly schedule and a janaagraha scheduled run both succeed. A kmc admin's Run now of kanpur-idss succeeds. automation → decision.route is still accepted.

## 7. Notification (for you to decide)

- **Affected organisations:**
  - **bmc:** its credential was used for other tenants.
  - **airawat** (platform): same.
  - **new-delhi, kmc, amritsar, nashik, lucknow:** records written by a run that wasn't theirs.
  - **kmc:** its documents were processed under another installation.
- All of them are on staging. Most are pilot or demo organisations, but kmc and others carry real institutional data.
- **Recommendation:** inform each affected organisation's administrator in writing. Cover what happened, which records, that no data crossed into another organisation's namespace, the fix, and the choice about the affected records.
- Whether any regulatory or contractual notification applies (e.g. data-processing agreements with KMC) is **for you and the institutions to determine**. I don't send these messages.
