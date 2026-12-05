# doc-ingest — code review, 0.2.5 hardening, platform guarantees and gap register

**Status:** 2026-12-05. **Context:** the knowledge pipeline behind UNI-009 (doc-ingest → doc-chunk-version →
embed-chunks → knowledge-engine; rule-extract for governance rules). Two reviews of `drivers/doc-ingest/run.py`
(ours, and an external one that scored 0.2.3 at 4.8/10: "proof of concept, not production"), the owner's additions
(2026-12-05), and verification on staging. **Related:** ADR-0162 (Component Engineering Standard, proposed), ADR-0159
(collections), ADR-0160 (installed versions), gap G-42 in `03-gap-register.md`.

## 1. What changed

| Version | What | Where |
|---|---|---|
| 0.2.4 | permanent vs temporary failures; stuck `extracting` reclaimed; real version; update keeps other fields; HTML structure; paged reads; `ALLOWED_HOSTS`; non-UTF-8 decoding; 13 tests | components `0a051fa` |
| **0.2.5** | identity semantics (below); idempotent recovery; per-page extraction artifact + `extraction_quality`; size / expansion / text / parse-time limits; https + each redirect checked before it is followed; filtered queries; tenant-scope check; version from the platform; explicit run context; 33 tests | components (this change) |
| (deployed) | doc-ingest 0.2.5 Test passed, published, updated in university-staging + university-dev; first scheduled runs `ok` (2026-12-05 03:55 UTC) | Studio / staging |
| rule-extract **0.1.1** | holds a document whose extraction is partial until a person approves it | components (this change) |
| `knowledge.document` **0.5.0** | `content_hash`, `source_hash`, `pages_blob`, `extraction_quality` (additive) | `manifests/platform-di025.json` |

**0.2.5 is deliberately interim.** Its own limits, error classes, paging, redirect checks and reclaim are the
per-component pattern ADR-0162 replaces. Each is marked below with the platform/SDK change (P-number, ADR-0162) that
removes it from the driver.

## 2. Identity — four things, never confused

| Thing | Id | Meaning | Rule |
|---|---|---|---|
| Ingestion request | `ds:<t>:knowledge/ingest_request/<x>` | one **operation**: someone asked for this file/URL/Doc to be added or updated | written by the Knowledge app / app host (patch 130); its status is the operation's progress |
| Logical document | `ds:<t>:knowledge/document/<doc_id>` | the **document** people search and cite | `doc_id` is assigned **once**, at the request's first claim, and written onto the request; every retry of that request uses it. Either the request names it (an *update*, or the host assigned it — patch 130 uses title + fingerprint of the source Doc) or it is `<title-slug ≤40>-<first 8 hex of sha256(request id)>` (`doc-<hash>` for a title without Latin letters). Two requests never share a document by accident: **the same title is not the same document**. |
| Document version | `ds:<t>:knowledge/version/<doc_id>-v<n>` | a **revision**, made by doc-chunk-version when the content changes | `root_hash` over the sections; same content → no new version |
| Content hash | `content_hash`, `source_hash` (`sha256:<hex>`) | equal hash = the same content | text hash (UTF-8 extracted text) and original-bytes hash; the filestore is content-addressed, so `blob` agrees |

**Who may write a document:** only the request that created it (`source.request`) or a request that names it
explicitly. Any other collision is refused (Permanent), never overwritten. An explicit update of a **retired**
document is refused (restore it first).

**Compatibility:** documents ingested before 0.2.5 keep their ids (title slugs). A re-upload of the same title through
"+ Add Document" now makes a **new** document; updating an existing one is explicit (Update from Docs, or a request
naming `doc_id`).

## 3. Idempotent recovery

A request is claimed (status `extracting`, `doc_id` fixed) before any work. On every (re)run:

| The document… | 0.2.5 does |
|---|---|
| does not exist | creates it (`outcome: created`) |
| already holds **this content** (`content_hash` or `blob` equal) | **nothing to the downstream state**: `current_version`, `status`, sections and embeddings untouched; only missing metadata added (`outcome: unchanged`). Covers: a crash between the document write and the request update, then the engines running, then the reclaim; and an update whose text did not change. |
| holds **other content** | a new version: other fields kept, `current_version` cleared so doc-chunk-version re-sections it (`outcome: new_version`) |

Tested: crash after the document write → the section/embedding engines run → reclaim after 30 min → the document is
byte-identical, never rewritten, one document only, and the request continues to `indexed` (`Recovery.*`).

## 4. Extraction quality, separate from ingestion status

- Every PDF page is recorded in a **page artifact** (`pages_blob`, JSON in the filestore): page number, status
  `ok | empty | failed`, characters, the page's text, the error. No page is dropped silently.
- `extraction_quality` on the document: `status complete | partial`, `pages_total`, `pages_with_text`,
  `empty_pages`, `unexpected_empty_pages` (empty pages *between* pages with text — a blank first/last page is normal),
  `failed_pages[{page, error}]`, `requires_review`, `checked_by`.
- **Partial** = any failed page or any unexpected empty page. A partial document is ingested and searchable, but
  **rule-extract 0.1.1 will not propose rules from it** until `extraction_quality.approved_by` is set (DI-03).
- Refused as a scan (Permanent): no page with text, or fewer than `MIN_TEXT_PAGES_PCT` (50 %) of pages with text. A
  short valid PDF (one page, 50 characters) is accepted (the old 200-character rule is gone).

## 5. Runtime isolation on staging — verified 2026-12-05

How a scheduled doc-ingest run actually executes: scheduler (`RUNTIME_MANAGER_URL` set) → runtime manager
`/v1/invoke` → `_common/launcher.py` → because doc-ingest declares `runtime.profile: documents`:
`docker run --rm --network airawatos_default -v <dir>:/drivers:ro --env-file <0600> airawatos-runtime-documents:0.1.0
python /drivers/run.py`. (`host.py`'s L1/L2 paths are **not** used for scheduled runs.)

| Control | Enforced by the platform today? | Evidence |
|---|---|---|
| Tenant scoping of reads/writes | **Yes** — kernel (`_read_scope` → `id_prefix`; write authorisation) | kernel `api/app.py`, staging |
| One run per component per organisation | **Yes**, within one scheduler process (`_INFLIGHT`) | live `scheduler.py`; test below |
| Certified runtime image | **Yes** (`LAUNCHER_REQUIRE_CERTIFIED_IMAGE=1`, digest-locked) | runtime-manager env, launcher |
| Wall-clock limit | **Yes** — `LAUNCH_TIMEOUT` 1700 s | runtime-manager env |
| Secrets not on the command line | **Yes** — 0600 env-file | launcher |
| Installed version passed to the run | **Yes** — `AIROS_COMPONENT_VERSION` | live `scheduler.py` |
| Memory / CPU / process limits | **No** — no `--memory`, `--cpus`, `--pids-limit` | launcher `docker run` |
| Non-root, read-only filesystem, dropped capabilities | **No** — image user empty (root); no `--read-only`, `--cap-drop`, `no-new-privileges` | `docker image inspect`; launcher |
| Network | **No** — `airawatos_default` is not internal: internet access and direct reach to every platform service | `docker network inspect` (internal=false); the scheduler and runtime-manager containers on it reach the internet |
| `confinement_min` (doc-ingest declares L1; 23 components declare L2) | **Not read** by the launcher or scheduler | source |
| Filestore only through the broker | **Unknown** — the scheduler reads `filestore/files/<id>` with no token | `scheduler.py:441`; not probed (DI-13) |

**Consequence:** until the platform enforces them (ADR-0162 P7/P8), doc-ingest's own limits are the only protection
against a hostile or huge document; and a parser bug runs as root with network access. Each run now logs what it
observes (`confinement observed {uid, memory_limit, root_writable}` in its RESULT), so a fix is visible in the logs.

## 6. Tests

| Suite | Where | Result |
|---|---|---|
| doc-ingest 0.2.5 (fake broker: content-addressed files, filtered + paged queries, 404; fake pypdf with failing / empty / slow pages) | `components/drivers/doc-ingest/test_run.py` | **33 pass** — recovery after partial writes (5), identity and collisions (7), extraction quality incl. rule-extract hold (7), redirects and size caps (4), resource exhaustion (5), platform guarantees seen from the driver (5) |
| Platform guarantees, against the **live** staging `scheduler.py` and `launcher.py` | `platform-spec … patches/tests/2026-12-05-platform-guarantees-components.py` | **6 hold, 5 expected failures** (the gaps DI-10/11/12): overlap guard per organisation ✔, released after a run ✔, version passed ✔, secrets via env-file ✔, wall-clock bound ✔, certified image ✔; guard across scheduler instances ✘, memory/CPU/pids ✘, non-root/read-only/caps ✘, broker-only network ✘, `confinement_min` enforced ✘ |

The tenant-scoping guarantee is checked continuously from inside the driver: any record of another organisation
returned for one of its own types is ignored and counted (`foreign_rows_ignored` in every run's RESULT).

## 7. Gap register

Severity: **Critical** (data loss, cross-tenant exposure) · **High** (wrong answers or unsafe runtime) · **Medium** ·
**Low**. Status: **Fixed** (0.2.5 / rule-extract 0.1.1, tested), **Interim** (fixed in the driver; the platform fix
should replace it), **Open**, **To verify**.

| ID | Finding | Severity | Status | Proposed resolution | Owner | Acceptance criteria |
|---|---|---|---|---|---|---|
| DI-01 | PDF pages that fail to extract were dropped silently | High | Fixed | per-page artifact + `extraction_quality` | doc-ingest | `Quality.test_partial_pdf_recorded_per_page` |
| DI-02 | Partial text could feed rule extraction | High | Fixed | rule-extract 0.1.1 holds unless approved | rule-extract | `Quality.test_rule_extract_holds_partial`; a held document is logged by rule-extract |
| DI-03 | No way to **approve** a partial extraction | High | Open | a partial document raises a case + Task Inbox task for the collection's steward role ("Review incomplete text: pages 12–14 failed"), with the page artifact as the preview; Approve (note required) sets `approved_by/at/approval_note`; Reject retires it or asks for a better file. Generic (any collection), per reuse-platform-mechanisms | app host + Knowledge app | partial ingest → task appears for the steward role; approve → `approved_by` set and rule-extract proposes on its next run; self-approval by the uploader refused where the collection needs a second person |
| DI-04 | Answers may cite a partial document without saying so | Medium | Open | Knowledge app badge "N pages could not be read"; the assistant adds a caution when citing it | knowledge-engine + Knowledge app | a partial document shows the badge; a cited answer carries the caution |
| DI-05 | Title-derived ids collided (40-character slug) | Critical | Fixed | identity semantics §2 | doc-ingest | `Identity.test_same_long_title_two_documents`, `…never_overwritten` |
| DI-06 | Recovery could reset downstream state | High | Fixed | §3 | doc-ingest | `Recovery.test_crash_after_document_write_then_downstream_then_reclaim` |
| DI-07 | An update takes the document out of answers while it is re-sectioned | Medium | Open | doc-chunk-version sections a **pending** version while the current one stays current; switches when it is embedded | doc-chunk-version (+ embed-chunks) | during an update, searches still return the old version; after embedding, the new one |
| DI-08 | Two components writing the same document (doc-ingest update vs doc-chunk-version) — last write wins | Medium | Open | conditional writes (P3); doc-chunk-version writes with `if_match` | kernel → engines | concurrent update + sectioning: no lost content (test with P3) |
| DI-09 | No atomic claim/lease on a request | High at scale | Open (mitigated: one scheduler, overlap guard) | `aos.work` claim/lease on conditional writes (P3, P4); delete the driver's claim/reclaim | kernel + SDK | two concurrent runs on one queue process each item once (ADR-0162 conformance) |
| DI-10 | The overlap guard is in-process: a scheduler restart or a 2nd instance can overlap | Medium | Open | durable guard or leases (P4) | scheduler | `test_guard_spans_scheduler_instances` passes |
| DI-11 | Runs have no memory/CPU/pids limit, run as root, writable filesystem | High | Open | launcher L2 flags for every profiled run; enforce `confinement_min` (P7, P8) | runtime manager / launcher | `test_memory_cpu_pids_limits`, `test_non_root_read_only_no_caps`, `test_confinement_min_is_enforced` pass; RESULT shows `uid≠0`, a memory limit |
| DI-12 | Runs sit on the platform network: internet + direct access to every service | High (security) | Open | broker-only internal network (P7); egress only via `/v1/fetch` | runtime manager | `test_broker_only_network` passes; a run cannot reach the internet or the filestore directly |
| DI-13 | The filestore may serve `/files/<id>` without a token on that network | Critical if true | To verify | verify; if open, require a service token (P10) | platform security | unauthenticated `GET /files/<id>` from that network → 401 |
| DI-14 | Redirect target checked after following | High | Interim (driver) | broker `/v1/fetch` validates each hop (P9) + `aos.acquire` (P12) | kernel + SDK | `Web.test_redirect_through_a_real_opener_never_connects_to_the_bad_host` passes against `aos.acquire` |
| DI-15 | No download / decompression / text / parse-time limits | High | Interim (driver) | platform defaults + `aos.extract` caps (P8, P12) | SDK + runtime | `Resources.*` pass against the SDK; driver limits removed |
| DI-16 | doc-ingest fetches the web directly (no broker audit, rate limit or per-organisation narrowing) | Medium | Open | move to `ctx.fetch` / `aos.acquire`; per-install host narrowing (P11) replaces `ALLOWED_HOSTS` | doc-ingest + kernel | egress appears in the broker audit; a narrowed host → 403 |
| DI-17 | Retries of non-idempotent calls | Low here (writes by id; content-addressed files) | Open (platform) | SDK retry policy: idempotent or keyed calls only (P1, P2) | SDK | ADR-0162 conformance "error classes" |
| DI-18 | "Indexed" ignores which embedding model made the embeddings | Medium | Open | embed-chunks records per-version indexing (model, count) on the version; doc-ingest reads that instead of scanning embeddings | embed-chunks → doc-ingest | after a model change, documents show "re-indexing" until re-embedded |
| DI-19 | Rules counted across versions | Low | Fixed | count only rules cited to the current version's sections | doc-ingest | `Platform.test_rules_counted_against_current_version_only` |
| DI-20 | Whole-type scans | Medium | Partly fixed — doc-ingest filters requests, reads documents/versions by id; embeddings still one paged scan; doc-chunk-version, rule-extract, embed-chunks still use fixed limits | `ctx.query(where=)` (P1); engines migrated (ADR-0162 M2) | SDK + engines | no fixed `limit` without a cursor in the knowledge pipeline (conformance check) |
| DI-21 | No page-level citations | Medium | Open | doc-chunk-version reads `pages_blob`; each section's locator carries its page(s) | doc-chunk-version + knowledge-engine | an answer from a PDF cites "p. 12" |
| DI-22 | No structured logs, metrics or durable run report | Medium | Open | `ctx.log`, metrics, `platform.run` records (P1, P5, P6) | SDK + scheduler | a run's report is visible in Studio after a scheduler restart |
| DI-23 | Request fields not validated beyond the type | Low | Open | `aos.config` + typed inputs (P1); the kernel already validates records against their type | SDK | bad config fails the run with a clear message |
| DI-24 | Provenance named the wrong version | High | Fixed (platform-supplied) | `AIROS_COMPONENT_VERSION`; later `ctx.component` (P1) | doc-ingest | `Identity.test_hashes_recorded`, `Platform.test_version_from_platform` |
| DI-25 | Global state, broad `except` | Low | Fixed (driver) | explicit `Ctx`; specific exceptions; the one remaining broad catch classifies "temporary" deliberately | doc-ingest | code review |
| DI-26 | Quality checks are heuristics (scan share, reversed Arabic) | Medium | Accepted (signals) | OCR for scans (G-07); reversed-Arabic check stays a refusal with a clear reason | doc-ingest + documents runtime | scanned PDF → OCR text with `method: ocr` in `text_derivation` |
| DI-27 | ~~~60 old requests stuck `pending`/`extracting` in university-staging~~ — **withdrawn 2026-12-05**: the count included every historical version of each request; the latest versions are 16 requests, all `indexed` | — | Closed (not a finding) | — | — | first 0.2.5 runs (03:55 UTC) in university-staging and university-dev finished `ok` with nothing to reclaim |
| DI-28 | HTML parsed with regular expressions | Low | Open | `aos.extract` with a real HTML parser (P12) | SDK | HTML fixtures (tables, nested lists) extract as lines |

**Deployment order for 0.2.5:** (1) owner runs `bootstrap.sh manifests/platform-di025.json` (`knowledge.document`
0.5.0 — 0.2.5 writes the new fields and the type refuses unknown fields); (2) Studio: Test → publish → approve →
update doc-ingest 0.2.5 in university-staging and university-dev; (3) rule-extract 0.1.1 when it is next deployed
(it is not scheduled for the university today).
