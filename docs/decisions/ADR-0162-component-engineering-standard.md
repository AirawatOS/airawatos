# ADR-0162 — Component Engineering Standard: components state domain policy; the platform and the SDK own everything else

**Status:** Proposed (2026-12-05). Not yet reviewed by the owner.
**Date:** 2026-12-05
**Related:** ADR-0051 (point-of-use verification), ADR-0063 (identifiers; `_common/ids.py`), ADR-0085 (universal
delivery), ADR-0090 (certification), ADR-0124 (service identity), ADR-0158 (environments and promotion), ADR-0160 (runs
use the installed version), ADR-0161 (governed operations: K-op, Idempotency-Key). Staging patches SC1, SC4, K-op/S-op,
K-ra, K-rot, 124 (PORT-QUEUE PQ-188, PQ-206, PQ-211, PQ-213, PQ-217/218, PQ-219).

## Context

**Trigger.** An external review of the `doc-ingest` driver (`components/drivers/doc-ingest/run.py`) on 2026-12-05
found: no atomic claim or lease on a request, no idempotency keys, retry and backoff hand-written in a private
`call()`, paging hand-written, the organisation held in a global, broad `except`, no structured logs or metrics, no
limits on download size or parser work, the redirect check made *after* the redirect was followed, the version a
constant (wrong provenance), and no tests. It also found engines that query with a fixed `limit` and no cursor
(`doc-chunk-version`, `rule-extract`), so they silently stop at the first page.

**The first response repeated the problem.** `doc-ingest` 0.2.4 (components `0a051fa`, same day) fixed several of
these *inside the driver*: its own `Permanent` exception, its own 30-minute "stuck" reclaim, its own paging loop, its own
version read from `meta.yaml`, its own `ALLOWED_HOSTS`, 13 unit tests. That is correct work in the wrong place: the
next 120 components would each need the same fixes, written slightly differently. The owner asked us to stop fixing
cross-cutting concerns separately in every component.

`doc-ingest` 0.2.5 (same day) goes further in the driver — page-level extraction quality, identity rules, idempotent
recovery, download/expansion/parse-time limits, redirect checks before following — because the platform provides none
of these today and the knowledge pipeline is in use. It is **explicitly interim**: the gap register
(`docs/plans/university-tenant/08-doc-ingest-review.md`, DI-01…DI-28) marks each driver-side item with the change
below that removes it from the driver, and its 33 tests become the acceptance tests for `aos.acquire` / `aos.extract`
/ `aos.work`. Platform guarantees are tested against the live scheduler and launcher
(`patches/tests/2026-12-05-platform-guarantees-components.py`: 6 hold, 5 known gaps as expected failures).

**How widespread it is** (survey of the components worktree, 51 drivers + 70 engines, `*.py` grep, 2026-12-05):

| Pattern | Drivers (51) | Engines (70) |
|---|---|---|
| Import the `aos` SDK | 11 | 8 |
| Define a private broker helper (`def call/_call/api/_req/post…`) | 39 | 41 |
| Use `urllib.request` / `requests` directly | 45 | 42 |
| Read `RUN_TOKEN` themselves | 42 | 37 |
| Query with a fixed `"limit": N` | 13 | 23 |
| Follow `next_cursor` | 3 | 1 |
| Send an `Idempotency-Key` | 0 (1 in `feat/record-sync`: `operation-runner`) | 0 |
| Read the run's version from `AIROS_COMPONENT_VERSION` | 3 (drivers + engines together) | |
| Any size limit on bytes read | 1 (drivers + engines together) | |
| `except Exception` | 41 | 34 |
| `import logging` | 0 | 0 |
| Have a `test_*.py` | 2 | 7 |
| Declare `confinement_min: L2` | 23 (drivers + engines) — not enforced, see below | |

**Principle.** A component states *domain policy*: what to read, what to decide, what to write, which hosts it needs,
what counts as a permanent failure for its domain. Everything else — transport, identity, the organisation, retries,
idempotency, claiming and leases, paging, egress, limits, confinement, provenance, logs, metrics, run reporting — is
provided by the platform (kernel broker, scheduler, runtime manager/launcher) and the shared SDK (`aos`), and a
component **inherits** it by using the SDK. A component that does it by hand is non-conforming, even if correct.

## What is guaranteed today

"Repo" = `Airawat/kernel`, `platform-spec/reference`, components worktree `kp-wt` (identical `_common` to
`Airawat/components/_common`). "Staging" = read from the running containers (read-only) or verified by the coordinator
on 2026-12-05. "Inferred" = read from code, not observed running.

| # | Concern | Provided today by | Evidence | Gap |
|---|---|---|---|---|
| 1 | Tenant isolation (reads) | **Kernel** | `/v1/query` passes `id_prefix=[f"ds:{tenant}:"]` from the run spec (repo `kernel/api/app.py:1468`); `/v1/read` refuses another steward (`:1431-1434`); `_read_scope` (`:266`). Staging verified (coordinator). | None at the broker. Components' own `startswith("ds:<t>:")` filters are redundant. |
| 2 | Tenant isolation (writes) | **Kernel** | `_authorize_component_write`: cross-tenant write refused, prod→dev refused, core-reserved kinds refused (repo `:1512-1539`). | None at the broker. |
| 3 | Organisation of the run, in the component | **Nothing uniform** | Scheduler sets `TENANT`/`WRITE_TENANT` env (staging `scheduler.py:~318`); Studio sandbox does not, so components call `/v1/context` themselves (doc-ingest `run.py:317-331`, global `T` at `:28`, `global T` at `:328`). SDK does it once (`aos/__init__.py:501`). | Two sources of truth; components that skip `/v1/context` fail in sandbox (doc-ingest 0.2.0, embed-chunks 0.1.2 fixes). |
| 4 | Authorisation scopes | **Kernel** (steward grant per scope) + certification (declared scopes) | `_steward_authorizes` on query/read; `_decide` on write (repo `:1534`); K-ra record access by role (staging PQ-211). | None for the component to do. |
| 5 | Run identity / token | **Scheduler + kernel**, per *install*, not per run | Scheduler passes `inst["run_token"]` (staging `scheduler.py:~349`); "re-install reuses the token" (PQ-216); K-rot rotation by an administrator (PQ-219). | No run id: a write, an egress call or a lease cannot name the run that made it; a leaked token lives until rotated. |
| 6 | Overlap / claiming | **Scheduler**, in process | `_INFLIGHT` set of `(component_id, tenant)` under `_LOCK` → `skipped-overlap` (staging `scheduler.py:36, 305, 472, 544`; SC1, PQ-188). Covers scheduled, run-now and event paths. | Does not cover: a second scheduler instance; a Studio sandbox Test or app-host run (separate process); work items *inside* a run (two components, or a run and a retry, can take the same request). No claim primitive: doc-ingest "claims" by writing `status=extracting` after reading `pending` (`run.py:239`) — read-then-write, not compare-and-set. |
| 7 | Leases and stale-work recovery | **Nothing** (per component) | doc-ingest: `extracting` older than 30 min → `pending` (`run.py:333-340`); operation-runner: re-sends `sent` with the same key (`feat/record-sync` `run.py:102`). | Each component invents its own timeout; no owner, no fencing — a slow live run can be "reclaimed" and both write. |
| 8 | Retries / backoff (broker calls) | **SDK** (when used); 80 private copies | SDK `_req`: 4 tries, 1.5 s × n on 502/503/504 and on `URLError` (`aos/__init__.py:163-179`). doc-ingest `call()`: 4 tries on any 5xx (`run.py:64-77`). | SDK retries every method, including `POST /v1/fetch` (an external write) and retries on `URLError` after the request may have been sent; no jitter; no `Retry-After`; no permanent/temporary classification. |
| 9 | Idempotency of record writes | **Data model** (write by id is latest-wins) | `/v1/write` has no idempotency key and no expected-version (repo `:1542-1552`; staging `app.py:1842`, no `If-Match`/`expected_version` in the handler). | Repeating a write is harmless only if the object is identical; a state transition (pending→extracting) cannot be made conditional. |
| 10 | Idempotency of egress | **Kernel K-op** (staging only) | `/v1/fetch` forwards `Idempotency-Key`/`If-Match`/`Content-Type`; a write to a host declared `writes: true` without a key → 428 (staging `app.py:1912-2012`, PQ-213/216). Not in repo `kernel/`. | **SDK `ctx.fetch` drops `headers`** — `ffetch` never puts them in the payload (`aos/__init__.py:490-500`), so an SDK component cannot make a keyed write and gets 428. operation-runner works only because it bypasses the SDK. |
| 11 | Paging | **Kernel** cursor; **SDK** `kfind` follows it (`:448-455`) | doc-chunk-version `limit 1000/2000` (`run.py:335, 342`), rule-extract `500/3000/5000/8000` (`run.py:88-106`), embed-chunks `20000/50000` (`run.py:59, 63`), none follow `next_cursor`. | 36 components with a fixed limit; silent truncation once data grows. SDK `facts()` loads everything into memory (no streaming). |
| 12 | File store | **Kernel + filestore**: content-addressed, write-once (`/v1/file/put|get`, repo `:1727-1760`) | `ctx.file.put/get` in SDK. | Whole blob base64 in one JSON body (no streaming, no size cap). **To verify:** scheduler reads `FILESTORE/files/<id>` with no auth header (staging `scheduler.py:441`); if the filestore serves unauthenticated on `airawatos_default`, any container there could read any organisation's file by id, bypassing the broker. Not probed. |
| 13 | Egress allow-list & redirects | **Kernel** for `/v1/fetch` (declared host, rate limit, audit, secret injection — repo `:1669-1724`). **Nothing** for direct `urllib` | doc-ingest fetches directly (`run.py:104-117`); `urlopen` follows redirects and the host is checked afterwards (`:110-111`). | Profiled runs have open internet (below), so declared egress is not enforced for direct calls; redirects not validated hop by hop anywhere (also unknown inside secrets `/fetch`); no response size cap. |
| 14 | Resource limits | **Launcher**: wall time only | `LAUNCH_TIMEOUT` (repo default 1200 s, staging 1700 s). Profiled runs: `docker run --rm --network airawatos_default -v …:/drivers:ro --env-file …` — no `--memory/--cpus/--pids-limit/--read-only/--cap-drop/--user/no-new-privileges` (launcher `:382-416`; staging verified by coordinator). | No memory/CPU/pids cap; no download, page, decompression or parse-time caps (doc-ingest has `MAX_PDF_PAGES` only, its own). One large PDF can exhaust the host. |
| 15 | Confinement level | **Nothing enforced on the scheduled path** | Scheduler → runtime manager `/v1/invoke` → `_common/launcher.py` (staging verified). `confinement_min` is not read by `launcher.py` (0 matches) or `scheduler.py`. No profile → plain `subprocess.run` inside the runtime-manager container (`launcher.py:331`, clean env, same network and filesystem — inferred). Profile → container as row 14, on `airawatos_default` (internal=false: internet, and every service on that network directly — staging verified), image user root (`airawatos-runtime-documents:0.1.0`, empty `Config.User` — staging verified). `host.py` `_launch_l2` (internal broker-only network, read-only, cap-drop ALL, no-new-privileges, uid 65534, 256 MB, 128 pids — repo `host.py:263-294`) exists but is **not** on this path; its L1 is a subprocess with a Python egress shim (`host.py:228-247`). | The 23 components declaring L2 do not get L2. Drivers parsing untrusted documents run as root with internet and direct service access. |
| 16 | Secrets | **Launcher + secrets service**: materialised into a 0600 env-file, not argv (`launcher.py:373-404`); or injected server-side by `/v1/fetch` | Staging verified. | Env-file secrets are visible to all code in the container (and its parsers); preferred path (`/v1/fetch` inject) is optional. |
| 17 | Versioned provenance | **Scheduler** passes `AIROS_COMPONENT_ID/VERSION` (staging `scheduler.py:~320`); ADR-0160 pins the installed source | 3 components read it; ≥10 hard-code a `"version": "x.y.z"`; doc-ingest reads its own `meta.yaml` (`run.py:32-45`). PQ-206: some sources' `meta.yaml` version lags the listed version. | Provenance can be wrong in three different ways; the SDK does not expose the version. |
| 18 | Structured logs | **Nothing** | stdout `print`; scheduler keeps the last 400 lines (staging `scheduler.py:~352`). | No run id, no levels, no fields; not searchable across runs. |
| 19 | Metrics / tracing | **Nothing** | — | No counts, durations, error rates, no trace id across broker → secrets → upstream. |
| 20 | Run outcome reporting | **Scheduler**, in memory | `_RUNS = deque(maxlen=200)` (staging `scheduler.py:37`); status from exit code; components print `RESULT: {json}` by convention (doc-ingest `run.py:369`). | Lost on restart; 200 entries across all organisations; no durable `run` record; no partial/failed-items accounting. |
| 21 | Config / inputs | **Scheduler** → env: Settings config (ADR-0092), file assets, `SUBJECT_REF` (staging `scheduler.py:~322-330`) | Each component parses `os.environ` itself, with its own defaults. | No typed, validated config; a mistyped value becomes a default silently. |
| 22 | Testing / conformance | **Certification**: digest + declared-vs-observed I/O | `conform.py` (static, 69 lines); `conformance_run.py` (reads/writes/egress against a recording broker, schema validation); SDK `Ctx.in_memory` + `aos test`. | Nothing checks paging, idempotency, claiming, limits, error classes, logging. 9 of 121 components have tests. |

## Decision — the Standard

A component conforms when it follows these rules. Each rule names the facility that makes it automatic; where the
facility does not exist yet it is marked **new** and listed in the next section.

### A. Transport, identity, organisation

| # | Rule | Made automatic by |
|---|---|---|
| A1 | MUST reach the platform only through `aos.ctx` (`facts`, `query`, `get`, `write`, `write_many`, `file`, `fetch`, `ai`). MUST NOT read `RUN_TOKEN`/`AIRAWAT_API` or build broker requests. | SDK `Ctx.from_broker` (exists) |
| A2 | MUST take the organisation from `ctx.tenant`. MUST NOT read `TENANT`/`WRITE_TENANT` or keep it in a global. | SDK (exists, `/v1/context`) |
| A3 | MUST NOT filter rows by `ds:<tenant>:` itself (the broker does). | Kernel `id_prefix` (exists) |
| A4 | MUST take its version from `ctx.component.version` (and id from `ctx.component.id`); never a constant, never `meta.yaml`. | **new** SDK `ctx.component` from launcher-supplied `AIROS_COMPONENT_*`, set from the *verified installed* version (ADR-0160) |
| A5 | MUST stamp `produced_by` with `ctx.provenance()` (component, version, run id). | **new** SDK helper + **new** run id |

### B. Reading

| # | Rule | Made automatic by |
|---|---|---|
| B1 | MUST read collections with `ctx.query(schema, where=…)` (iterates all pages, server-side filter) or `ctx.facts`. MUST NOT pass a fixed `limit` without following the cursor. | SDK `kfind` (exists); **new** `ctx.query` generator that pushes `filter` to `/v1/query` and streams pages |
| B2 | SHOULD filter on the server (`where`) instead of loading a whole type and filtering in Python. | **new** `ctx.query(where=)` |

### C. Writing, idempotency, work items

| # | Rule | Made automatic by |
|---|---|---|
| C1 | Record ids MUST be deterministic from natural keys (`ids.entity`/`object_id`), so a repeated run writes the same ids. | `_common/ids.py` (exists; move into `aos.ids`) |
| C2 | Bulk writes MUST use `ctx.write_many`. | SDK (exists) |
| C3 | A component that processes queued items (requests, jobs) MUST use `aos.work`: `for item in ctx.work.claim(schema, status="pending", lease="15m", max_attempts=3): …` — the SDK does a conditional transition (`pending → claimed`, with `claimed_by=<run id>`, `lease_until`), renews the lease while the handler runs, and records `done` / `failed` / `retry` from the handler's result or exception. Expired leases return the item to `pending` (or `failed` after `max_attempts`). | **new** SDK `aos.work` + **new** kernel conditional write (D below) |
| C4 | A handler MUST raise `aos.Permanent(reason)` for failures retrying cannot fix and `aos.Temporary(reason)` (or let any other exception mean temporary). It MUST NOT catch `Exception` to swallow it; it MAY catch to convert to one of these. | **new** SDK exception classes; `aos.work` maps them to item state; `aos.Reject` stays as an alias of `Permanent` |
| C5 | MUST NOT write its own stuck/timeout reclaim logic. | `aos.work` lease expiry |

### D. Egress and files

| # | Rule | Made automatic by |
|---|---|---|
| D1 | MUST reach external hosts only with `ctx.fetch` (brokered). No direct `urllib`/`requests`/sockets. | Kernel `/v1/fetch` (exists); **new** enforcement: L2 network (F1) makes direct egress impossible |
| D2 | MUST declare hosts with `aos.egress(host, …, writes=True|False)`; a per-organisation narrowing (doc-ingest's `ALLOWED_HOSTS`) is configuration the broker applies, not component code. | SDK `egress` (exists); **new** per-install egress narrowing in the kernel policy |
| D3 | An external write MUST pass `idempotency_key=` (default: the work item's id). | Kernel K-op (staging); **fix** SDK to forward headers; **new** `ctx.fetch(..., idempotency_key=)` |
| D4 | MUST acquire documents with `ctx.acquire(url|file_id, max_bytes=…, types=[…])` → `(file_id, bytes, detected_type)`: validates every redirect hop against the declared hosts before following it, caps size while streaming, detects type from content, stores the original. | **new** SDK + broker `fetch` options `follow_redirects=validated`, `max_bytes` |
| D5 | SHOULD extract text with `aos.extract(file_id)` (pdf/docx/html/txt, decoding fallbacks, page/time caps, presentation-form normalisation) in the `documents` runtime; domain checks (e.g. reversed Arabic) stay in the component. | **new** SDK module, shipped in the `documents` runtime image |

### E. Limits and confinement

| # | Rule | Made automatic by |
|---|---|---|
| E1 | MUST run at least at its declared `confinement_min`; a component that parses untrusted input (documents, images, archives, HTML) MUST declare L2. | **new** launcher enforcement (F1) |
| E2 | MAY declare `limits: {memory, cpu, time, max_bytes, max_pages, max_decompressed}`; the platform applies defaults when absent; MUST NOT rely on more. | **new** launcher flags + SDK caps |
| E3 | MUST NOT read secrets from env when `ctx.fetch(inject=…)` can carry them. | Kernel/secrets (exists); certification warns on env secrets |

### F. Logs, metrics, outcome, config, tests

| # | Rule | Made automatic by |
|---|---|---|
| F1 | MUST log with `ctx.log.info/warn/error(msg, **fields)` (JSON lines with run id, component, version, organisation, item id). `print` is allowed only through it. | **new** SDK logger |
| F2 | Counters/durations come from the SDK automatically (broker calls, retries, items claimed/done/failed, bytes fetched); a component MAY add `ctx.metric(name, value)`. | **new** SDK + run report |
| F3 | MUST end by returning (or the SDK records) a run report: `{status: ok|partial|failed, items: {done, failed, retried}, counts, errors[]}`. No `RESULT:` printing. | **new** SDK `driver.run` writes `platform.run` via the scheduler/kernel |
| F4 | MUST read configuration through `aos.config(name, type, default, required)`, declared in `meta.yaml` `config:` with a type; bad values fail the run with a clear message. | **new** SDK + `meta.yaml` typed config |
| F5 | MUST ship tests that run with `Ctx.in_memory` (`aos test`), including one for a repeated run (idempotent) and one Permanent and one Temporary failure. | SDK `in_memory` (exists); certification gate (below) |

## Platform and SDK changes

| # | Change | Owner | Acceptance criteria |
|---|---|---|---|
| P1 | **SDK 0.x → "standard" release**: `ctx.component`, `ctx.provenance()`, `ctx.query` (server filter, streamed pages), `Permanent`/`Temporary`, `ctx.log`, metrics counters, run report, `aos.config`, `aos.ids`. Retry policy: only idempotent methods or keyed calls; honour `Retry-After`; jitter; never retry a 4xx. | Components / SDK | `aos test` on doc-ingest rewritten with the SDK passes; `selftest_*` cover each API; a `POST /v1/fetch` without a key is never retried (test). |
| P2 | **Fix `ctx.fetch` header drop** (`aos/__init__.py:490-500`); add `idempotency_key=`. | SDK | operation-runner rewritten on `ctx.fetch` passes the K-op chain test (`patches/tests/2026-12-04-egress-idempotency-chain-test.py`). |
| P3 | **Kernel conditional write**: `/v1/write` (and batch items) accept `if_match: <current version id or hash>` / `if_absent: true`; 412 on mismatch. Absent today in repo and staging. | Kernel | Two concurrent claims of one item: exactly one gets 200, the other 412 (test); existing callers unaffected. |
| P4 | **`aos.work` claim/lease** on P3: claim = conditional `pending→claimed` with `claimed_by` (run id), `lease_until`; renew; release with outcome; expiry recovery done by the claimer of the next run, guarded by P3 so a live slow run's late write fails with 412 instead of overwriting (fencing by version). | SDK | Kill a run mid-item → the item is reclaimed after the lease and done exactly once; two runners on one queue never process one item twice (test with the in-memory and a live broker). |
| P5 | **Run identity**: scheduler mints a run id per run, passes it (`AIROS_RUN_ID`); kernel records it on writes/egress audit; later a short-lived per-run token derived from the install token (closes "re-install reuses the token"). | Scheduler + kernel | Every record written in a run and every `prov.egress` row carries the run id; run token expires after `LAUNCH_TIMEOUT`. |
| P6 | **Durable run records** `platform.run` (status, timings, report, log tail) instead of `_RUNS` deque. | Scheduler | Survives a scheduler restart; per-organisation listing; Studio shows the report. |
| P7 | **Launcher confinement**: enforce `confinement_min`; for L2 use the `host.py _launch_l2` flags — internal broker-only network, `--read-only` + tmpfs, `--cap-drop ALL`, `no-new-privileges`, `--user 65534`, `--memory`, `--cpus`, `--pids-limit` — for every profiled run; in-process (no profile) allowed only for L1 components that do not parse untrusted input. **L2 becomes the default for drivers.** | Runtime manager / launcher | doc-ingest runs on staging with the flags; `confinement_probe.py` inside the run shows no internet, no direct kernel/filestore, non-root; a component declaring L2 with no profile is refused (exit 87). |
| P8 | **Resource defaults**: memory 512 MB, 1 CPU, 128 pids, time per component `limits.time` ≤ `LAUNCH_TIMEOUT`; broker `max_bytes` on `/v1/fetch` and `/v1/file/put` (default 50 MB, declared up to a platform cap); SDK `extract` page/time/decompression caps. | Launcher + kernel + SDK | A 2 GB download stops at the cap with a Permanent error; a zip bomb stops at `max_decompressed`; a run over memory is killed and reported as `failed: memory`. |
| P9 | **Validated redirects and response cap in `/v1/fetch`** (each hop's host checked against the declared egress before following; max hops 5; size cap). Check what secrets `/fetch` does today. | Kernel + secrets | A redirect to an undeclared host is refused before connecting (audit row `redirect-not-declared`). |
| P10 | **Filestore access only via the broker** — verify and, if open, close unauthenticated `FILESTORE/files/<id>` on `airawatos_default`. | Platform security | From a container on that network, `GET /files/<id>` without a service token → 401. |
| P11 | **Per-install egress narrowing** (replaces doc-ingest `ALLOWED_HOSTS`): an organisation may narrow a component's declared hosts in Settings; the broker applies it. | Kernel | Narrowed host → 403 from `/v1/fetch`; config visible in the install. |
| P12 | **`aos.acquire` / `aos.extract`** in the SDK and the `documents` runtime. | SDK + runtimes | doc-ingest's fetch/detect/extract code (≈150 lines) deleted; behaviour equal on its 33 tests (0.2.5). |

## Conformance and migration

**Checks** (added to `conform.py` static checks and `conformance_run.py` behavioural checks; one shared function so
Studio, the CLI and certification run the same thing):

| Check | How |
|---|---|
| Uses the SDK only | Static: no `urllib.request`, `requests`, `http.client`, `socket`, no `RUN_TOKEN`/`AIRAWAT_API`/`TENANT` reads, no private broker helper. |
| No fixed limit | Static: no `"limit":` literal in a `/v1/query` body; behavioural: test broker returns 3 pages, the component must read all. |
| Version not hard-coded | Static: no version literal in provenance; behavioural: test broker passes `AIROS_COMPONENT_VERSION=9.9.9`, every written `produced_by.version` must equal it. |
| Idempotent re-run | Behavioural: run twice on the same fixture; the second run writes no new ids and no changed objects (except timestamps declared volatile). |
| Claims are conditional | Behavioural: two concurrent runs on one queue; each item processed once. |
| Error classes | Behavioural: fixture forces a 404 egress (→ Permanent, not retried) and a 503 (→ Temporary, retried by the next run). |
| Keyed external writes | Behavioural: any `/v1/fetch` to a `writes: true` host carries an Idempotency-Key. |
| Confinement declared | Static: driver that imports a parser (pypdf, docx, lxml, PIL, zipfile, tarfile) declares L2 and a profile. |
| Tests present | `aos test` runs ≥1 test file. |
| Structured output | Behavioural: stdout lines are JSON from `ctx.log`; a run report is produced. |

**Where checks run.** Studio sandbox **Test** runs the full set and shows failures as plain reasons; certification
(ADR-0090) **refuses** a non-conforming version once the rule is in force; the Marketplace listing shows "conforms to
standard 1". Existing certified versions keep running (ADR-0160 pins them) until upgraded.

**Migration plan.**

| Stage | Work | Count |
|---|---|---|
| M0 | P1, P2, P3 (SDK + conditional write); conformance checks in *report-only* mode across all components → baseline | 121 drivers/engines + 3 pipelines |
| M1 | P7, P8 on staging behind a per-component switch; doc-ingest first | 1 |
| M2 | **Knowledge pipeline**: doc-ingest (P4, P12), doc-chunk-version, embed-chunks, rule-extract (paging + claim) | 4 |
| M3 | The other drivers with queues or external writes: operation-runner, record-sync, court-filing-intake, ingest-*, news-*, water-complaints | ≈10 |
| M4 | Remaining components with fixed limits (36) and private helpers (80, overlap large); simple ones mechanically | ≈100 |
| M5 | Conformance becomes a certification gate; L2 default for all drivers; in-process path limited to L1 engines | — |

Rough effort: M0 4–5 days, M1 2 days, M2 3 days, M3 4 days, M4 2–3 weeks (mostly mechanical), M5 1 day.

## Consequences

- A fix to retries, paging, claiming, limits or logging is made once in the SDK/platform and reaches every component on
  its next upgrade, instead of being repeated per component (as doc-ingest 0.2.4 did).
- Components get smaller: doc-ingest should lose its `call`, `mine`, `put`, `get_file`, `fetch_url`, `detect_format`,
  `extract_text`, `_decode`, `_version`, `run_tenant`, the reclaim loop and the error bookkeeping, keeping its domain
  stages and the Arabic checks.
- The SDK becomes a security boundary in practice; it needs versioning, tests and review like the kernel. Components
  vendored with an old SDK must be republished to conform.
- L2 by default costs container start time (~1 s) and needs every parser in a certified runtime image.
- Until P7 lands, the 23 components declaring L2 are running without it; that should be stated in the gap register.

## Open questions for the owner

1. **L2 default now or after M2?** P7 changes how every profiled component runs on staging. Proposal: doc-ingest first
   (M1), then all profiled components.
2. **Conditional write shape**: `if_match` on the record's current version id (simplest) vs a general
   compare-and-set on a field (`status`)? Proposal: version id.
3. **Per-run tokens (P5)** now, or run id only now and short-lived tokens with the hardening work (ADR-0124)?
4. **Run reports as records** (`platform.run`, readable per organisation) or only in the scheduler? Proposal: records,
   so Studio and the Task Inbox can show failed items.
5. **Gate date**: when does certification refuse non-conforming components — at M5, or for *new* components from M0?
6. **In-process engines** (`HANDLERS`, 34 engines run inside the app host) are not on the launcher path: should the same
   rules (logs, provenance, paging) apply through `Ctx.from_host` now? Proposal: yes for B, C, F; E does not apply.
7. **Filestore exposure (P10)** needs verifying before anything else; who checks it?

## Not verified

- Whether the filestore answers `GET /files/<id>` without a token on `airawatos_default` (scheduler `:441` calls it
  without one) — not probed.
- Whether secrets `/fetch` follows redirects and checks each hop; whether it caps response size.
- In-process (no profile) runs: that they share the runtime manager's network and filesystem is read from
  `launcher.py:331`, not observed.
- Kernel `/v1/query` maximum page size (whether a large `limit` is capped server-side) — not checked; the fixed-limit
  problem holds either way.
- Counts above are a `grep` over the components worktree; a component may match a pattern without being wrong.
