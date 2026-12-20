# Tenant isolation: scheduler run-token fallback (remediation plan)

Status 2026-12-20: **investigated; fix in PR #94 (not deployed); containment proposed for approval.** Handled separately from PR #91.

## The defect

`core/scheduler/scheduler.py` `_installed_for(cid, tenant)`:
1. It returned the tenant's own install record when one existed.
2. **Otherwise it returned the first install record of the component for _any_ tenant.**
3. `run_component` then read the run token for **that record's tenant**.

So a run requested for tenant T executed with tenant U's run token, and therefore U's admission, grants and data scope, while the component's environment said `TENANT=T`/`WRITE_TENANT=T`.

The staging scheduler (`/app/reference/scheduler.py`, an older build) has the same fallback. **It also has no ingress check on `POST /run`.** Any container on `airawatos_default` can call it with any `{component, tenant}`: 22 platform containers plus `connector-demo-connector` and `vms-fixture`. It is not published on a host port, and nginx does not proxy it.

## How it can be reached

| Path | Who | Reachable today? |
|---|---|---|
| A tenant's `platform.schedule` naming a component it has not installed | Any schedule writer in T | Yes. **No enabled schedule is exposed today** (scan below). |
| A tenant's `platform.subscription` firing a component it has not installed | Subscription writers in T | Yes. None exposed today. |
| "Run now" (`/bridge/run`): any component id, run as the caller's tenant | **A tenant admin in any tenant** (or a Studio role in a development tenant) | **Yes.** The id is caller-supplied. |
| The knowledge pipeline (`INGEST_STEPS`) on every document upload | Any member who uploads | Yes. Step 1, `doc-acquire`, is installed **only for kmc**. |
| The assistant's `run` tool | Signed-in users | Yes (same path as Run now) |
| A direct `POST scheduler:8103/run` from a container on the internal network | Anything on `airawatos_default` | Yes on staging (no ingress gate). `main` has the gate. |

Which install it falls back to depends on list order, which is not controlled. 17 components are installed in 4–10 tenants each (for example `buildings-footprints` in 10). Two legacy records have no tenant at all: `ds:airawat:engine/air-diagnosis` and `ds:airawat:driver/air-quality/satellite-aod`.

## Has it happened? (read-only investigation)

| Check | Result |
|---|---|
| Enabled schedules and subscriptions whose tenant lacks its own install, while another tenant has one (51 triggers) | **0** |
| Scheduler fires in the retained logs (17–20 December; older logs have rotated away): 33 distinct schedule × component pairs | **0** ran on another tenant's install. 7 named components installed for **no** tenant, so they failed "not installed": nashik report-triage, news-gdelt and news-classify; kmc hotspot-detection; news-rss in janaagraha, new-delhi and nashik. |
| Knowledge pipeline: who wrote document and chunk records, by tenant | Every `doc.document` was written by the tenant's own Docs app on behalf of its own user. Every `knowledge.chunk` was written by `doc-chunk-version`, which each of those tenants (janaagraha, university-dev, university-staging) **has installed**. No record was written by `doc-acquire` in any tenant. **No cross-tenant write was found in this pipeline.** |
| All component-authored writes, by tenant, against that tenant's installs (full history; 9.4 M writes by 312 writers) | Run on an **isolated restore of the dump** (`forensic-pg`, no network; removed afterwards), because full scans are not allowed on the live database. Raw output: `forensic-writers-20261220.txt`. **Cross-tenant use found** (see below). |
| Runs before 17 December | **Cannot be established from scheduler logs** (rotated). The registry `agent` column records the component, not which tenant's token was used. Write-side evidence comes from the full-history scan above. |

### What the full-history scan shows

These are component runs (not apps acting for a signed-in user) that wrote into a tenant **with no install of that component**, while another tenant had one:

| Component (only installed for) | Wrote into | Records | When | Assessment |
|---|---|---|---|---|
| `ds:airawat:driver/osm-roads` (**bmc**) | new-delhi 234,360 · kmc 36,063 · amritsar 20,793 · nashik 16,645 · lucknow 990 | 308,851 | 27 Aug – 9 Sep | **Consistent with the fallback.** These tenants' runs (city-baseline pipelines) used bmc's install. The data is public OSM roads, written into each tenant's own namespace. Those tenants later installed `ds:airawatdeveloper:driver/osm-roads`. |
| `ds:airawat:engine/embed-chunks` (**airawat**) | kmc | 4,046 | 19–21 Aug | **Consistent with the fallback.** It embedded kmc document sections under the `airawat` install, so it **read kmc documents with another tenant's credential**. |
| `ds:airawat:pipeline/city-baseline` (bmc) | kmc | 1 | 21 Aug | Same pattern (the pipeline that started the osm-roads runs) |
| `ds:airawat:app/city-scan`, `city-setup`, `admin` (new-delhi) | airawat | 29,609 | 21–25 Aug | Platform apps writing without on-behalf-of attribution into the platform tenant. Probably early app behaviour, not the scheduler. Kept for review. |
| `record-sync` (university-staging), `kumbh-crowd-sim`, `crush-risk-engine`, `crowd-safety-advisor` (nashik), `stp-plants`/`stp-reports`/`effluent-standards` (new-delhi) | airawatdeveloper (the developer tenant) | 6,703 | 28 Aug – 9 Dec | Most likely **Studio dev runs**: a dev token confined to the developer tenant, the intended path. Verify against the Studio run history. |

- 45 further rows are apps writing **on behalf of a signed-in user** in that user's own tenant (for example `org-setup`, `jan-seva`, `lifecycle-engine`). That is app access by members, not a scheduler run token. It is a separate question (which apps a tenant may use without installing) and is listed for review.
- **Reads cannot be audited.** The registry records writers only, so cross-tenant reads by fallback runs leave no trace except through what they wrote.

**Why the writes were accepted, and today's behaviour:**
- The deployed kernel now refuses any run-token write outside the run's own tenant (check C4).
- A fallback run today would therefore have its writes into the requesting tenant **refused**, but could still **read** with the other tenant's grants.
- Either check C4 was not active on staging in August and September, or the token used was minted for the requesting tenant. That isn't recorded, and staging's deployment history for C4 would settle it.
- Either way, **the scheduler fix is still needed to prevent cross-tenant reads.**

**Data impact:** the writes are public road data, and section embeddings of kmc's own documents, placed in each tenant's own namespace. No other tenant's data was copied across tenants by these writes. Reads under the wrong credential most likely happened (kmc documents embedded by a run attributed to the `airawat` install). Reads aren't logged, so this can't be proven either way. (The kmc road layer used in the Gate 4 C7 diagnosis is one of these osm-roads writes. The content is public OSM data.)

## Containment (proposed; each needs your approval)

1. **Deploy the fix to staging (PR #94).** It touches `_installed_for` and one line in `run_component` of the staging scheduler's `/app/reference/scheduler.py` (backup first, then restart the scheduler, then reload).
   - Verification: an existing tenant's schedule still runs.
   - A run requested for a tenant without its own install now fails with "not installed for tenant".
   - This is a platform service, not the kernel or the network. It still waits for your approval.
2. **Close the unauthenticated `/run` on staging.** Port `main`'s ingress gate (ADR-0124: token addressed to `svc:scheduler`, caller allow-list `app-host`), or as an interim step bind the scheduler's `/run` to accept only the app-host container. Separate approval.
3. **Knowledge pipeline:** step 1 (`doc-acquire`) should be installed for every tenant that uses Docs → Knowledge, or the pipeline should skip it like the optional `extract` step. After the fix, uploads in tenants without it **fail visibly** instead of borrowing kmc's install.
4. **Legacy tenantless installs:** retire `air-diagnosis` 0.1.0 and `satellite-aod` 1.4.0, or re-install them per tenant.
5. **The 7 schedules for components installed nowhere:** disable them (owners: nashik, kmc, janaagraha, new-delhi admins). They fail every hour.

## Tests

- **Unit** (PR #94): own install used; **no fallback to another tenant's install**; a tenantless legacy record is not used for a named tenant; it is used only for a tenantless run; not-installed → none. **2 of the 5 fail on the old code.**
- **Integration** (to run on staging after deployment, with an isolated test component):
  1. Install a test component in `airawatdeveloper` only.
  2. Run it with tenant `kmc` through `/bridge/run`. Expect `not installed for tenant 'kmc'`, and **0 records written anywhere**.
  3. Run it for `airawatdeveloper`. Expect `ok`, with records only under `ds:airawatdeveloper:`.
  4. Revoke the install and run again. Expect refused (token revocation).
  5. Kernel down, then network down. Expect refused, with no fallback.

## Not in scope here

The uninstall lifecycle defects (PR #91) stay a separate review. Kernel and network deployment keep their own approval gates.
