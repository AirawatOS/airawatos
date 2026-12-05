# University Tenant — Architectural Gap Register

Started 2026-12-03 (Phase 0). Living document — every gap discovered later is added here (brief §19).
Evidence for each entry is in [`02-capability-assessment.md`](02-capability-assessment.md).

**Type:** PC missing platform capability · RC missing reusable component · EA missing enterprise adapter ·
TC tenant configuration · DD demonstration data · NS cannot yet be fulfilled safely/reliably.
**When:** the phase in which it must exist (Pre = before the tenant is created). **Status:** all *Proposed* unless
noted. **Test evidence:** filled in when the enhancement ships.

## Security and isolation — fix before onboarding

| ID | Type | Defect | Generic fix | Affects | When | Status / evidence |
|---|---|---|---|---|---|---|
| S-1 | PC | `_provision_login` (`app_host:5277`) creates users without `create_only`; usernames are global, so creating `registrar` in one organisation can overwrite and move another organisation's user | Pass `create_only`, return 409 "name taken" to the admin; later: per-realm usernames | All tenants; university users (Phase 1) | Pre | **Fixed 2026-12-03** (PQ-168: identity I3 refuses any cross-organisation move centrally; app-host 99 + network N26 send `create_only`). Live probe: move → 409, same-org re-provision 200; no moved accounts found among 227 |
| S-2 | PC | Automation `_matches` (`automation.py:94`) ignores tenant; all tenants' subscriptions are loaded, so a subscription can fire for another organisation's events | Match only events whose tenant equals the subscription's tenant (platform subscriptions explicitly marked cross-tenant excepted) | All tenants; every event-triggered university process | Pre | **Fixed 2026-12-03** (PQ-168, automation A1: subscription org = subject-id org, fail closed). Live: kmc's framer + router no longer fire on Janaagraha recommendations; kmc's own still do |
| S-3 | PC | The identity provisioner secret (`IDENTITY_INTERNAL`) is not set on staging, so the default written in the source is in use — anything on the internal network can create users | Set a real secret (Vault) in identity, app-host, network and operator scripts; fail to start without one in production | All tenants | Pre | **Fixed 2026-12-03** (PQ-169, patch S3: random secret in a root-only file in identity, app-host, network; operator scripts read it). Old default → 403; all three load the same value |

## Platform capabilities and reusable components

| ID | Type | Requirement → limitation | Proposed generic enhancement | Affected UNI processes | Reuse beyond university | When |
|---|---|---|---|---|---|---|
| G-01 | PC | Repeatable tenant setup → roles/org/site/apps applied by hand after creation | **Tenant bootstrap manifest**: one idempotent operation that creates the tenant, installs listed solutions, applies contributions, org roles, units, shelf and site settings; "reset" = retire + re-apply | All | Every new organisation (cities, departments) | 1 |
| G-02 | PC | Per-tenant language, currency, timezone, branding → deployment-wide env, INR default (language/currency/time zone done PQ-175; still open: phone number format is Indian-only, pages show the tenant id instead of the brand name) | **Tenant profile** record read by `/session`, `config.json`, `i18n.js` (locales, default locale, currency, timezone, brand) | All | All tenants | 1 |
| G-03 | PC | Arabic UI → no `ar`, empty RTL map, left/right CSS, few app catalogues; `org.*` records have a single `name` (no per-language names; done PQ-177); member pages (`/t/<tenant>/register`, `/me`) English-only | `ar` in labels/INTL/RTL/AI-translation names; logical CSS in shared kit, desktop, shell, drawer; `ar` catalogues for the apps the university uses; RTL check in UI tests | Home, L1 first; then all user-facing | Any Arabic/Urdu/Hebrew deployment | 1–7 |
| G-04 | RC | University Home + 10 role workspaces + operations view → only app grid and Inbox | **Workspace component**: a page described in data (Inbox counts, KPI tiles, shortcuts, process launchers, live cases/SLA list), role-gated | Home, 10 workspaces, monitoring processes | All tenants (role homes) | 7 (Home stub in 1) |
| G-05 | PC | Notifications → in-app inbox only; `notify.py` defaults tenant to `kmc` | Channel routing for `inbox_item` (email via `provider/email-sender`, SMS) with templates in the user's language; remove the `kmc` default | 010, 014, 015, 050, 053, 056 … | All tenants | 3 |
| G-06 | PC | Knowledge collections and access → no collection/audience/language; any user reads any chunk; `resolve-citation` unrestricted; brute-force ≤5000 (collections + audiences built: ADR-0159, PQ-185/186) | `collection`, `audience` (roles), `language` on `knowledge.document`; kernel row filtering of chunks/embeddings via the parent document; authorised `resolve-citation`; vector index (pgvector) | 001, 009, 018, 043, 055 and every grounded step | All tenants with mixed audiences | 2 **Staging evidence 2026-12-03:** 14 synthetic documents (8 en, 6 ar; 163 sections, bge-m3) in 10 collections; audience matrix through the kernel filter (K-kc), real staff grants: visitor 2 docs (admissions); student via host assertion 9; forged member assertion (wrong secret) 2 — refused; registrar 11 (no finance/board/research); finance officer 12; faculty 12 (+research ethics); provost 13 (+board, finance); internal auditor, knowledge steward, administrator 14. In-app (2026-12-03): registrar — attendance, Arabic grade appeal, purchases refused ('No document you can read answers this question', relevance bands, knowledge-engine 0.1.4); finance officer — finance manual readable, clause 2.1 first. Site (patches 114–115, 2026-12-03): visitor — admissions answered (IELTS 2.3, en + ar), purchases and student handbook not readable; signed-in student — Student Handbook 3.1 (75 percent) answered, finance not readable. **G-06 closed in staging (kernel + apps).** Open polish: site shows only Answer-band passages (proposed patch 116); the site's assistant beyond search is Lighthouse 1. |
| G-07 | RC | OCR in ingest → `pypdf` only; Tesseract English-only; PaddleOCR Arabic unverified; pypdf scrambles Arabic order and tables (2026-12-03 review: doc-ingest 0.2.0 refuses reversed Arabic, reads .docx) |  OCR fallback in `doc-acquire` via the `paddleocr` runtime, language from configuration; Arabic models in both OCR runtimes | 004, 035, 038, 041, 045 | Any scanned-document domain | 2–3 |
| G-08 | RC | Missing/contradictory knowledge → no detector; staff/student assistants do not ground on approved rules (expert chat does) | Knowledge-gap signal in `knowledge-engine` (low score / conflicting citations) → `route_to` a knowledge-steward case | 001, 009, 018, 043 | All knowledge assistants | 3 |
| G-09 | PC | Enterprise **write** operations → only ad-hoc `ctx.fetch` POST; no contract, no retries | Connector **operation** interface (`@connector.op`): request/response schema refs, `side_effect`, `idempotent`, idempotency key, retry policy, error-code map; broker retries only idempotent or keyed operations (aligns with DEBT-B179) | 007, 008, 011, 013, 029, 037, 040, 046, 047, 052 … | All transactional integrations | 2 |
| G-10 | PC | Idempotency keys → `ctx.fetch` drops headers | Forward an allow-list of headers (`Idempotency-Key`, `Content-Type`) through `/v1/fetch` | Same as G-09 | All | 2 |
| G-11 | RC | Ten simulated enterprise systems → none (fixed-row demo connector only) | **`sim-system` component**: declarative system definition (operations, schemas, seed state, state transitions) + fault profile (latency, error rate, timeouts, partial pages, duplicates) from a component asset; own state store; the ten systems are ten configurations | 40+ processes | Every demo/test of any domain; contract testing | 2 |
| G-12 | PC | Operation catalogue + replaceable adapters → verbs restricted to 13 canonical names (ADR-0108); bindings global per verb | **`integration.operation` catalogue** mapping business operations (GetStudent, CreatePaymentRequest …) to a canonical verb + schemas + binding; bindings scoped by tenant/adapter so sim → real is a data change | All integrated processes | All tenants | 2 |
| G-13 | RC | Generic document/text intelligence → domain-specific classifiers only | Schema-driven **extract** (OCR + LLM, field confidence), **classify-and-route** (taxonomy + org routing from data), **verify** (rules + LLM consistency), **evidence-assess** (requirements vs evidence), **report assembly** | 003–005, 010, 014, 028, 035, 038, 041, 045, 050, 053, 057–060 | All tenants | 3 |
| G-14 | PC | Role permissions (what a role may do beyond task steps) → ADR-0151 decision 6 not built; role grants have no read-vs-act distinction (found in staging access checks, PQ-181: the auditor cannot read across units) | Role permission sets checked by the host/kernel, including read-only permissions (audit, compliance) | Workspaces, admin functions, audit and compliance read-across | All tenants | 3 (interim 2026-12-03: auditor + compliance officer granted university-wide scope; no workflow routes decisions to them) |
| G-15 | PC | Policy effective dating → rules have no valid-from/to or version pinning; retrieval returns superseded documents alongside current ones (knowledge.document already has effective_from/effective_to/supersedes) | `valid_from`/`valid_to`/`version` on `policy_rule`; evaluate "as of"; record ruleset version in decision evidence | 005, 013, 021, 024, 038, 040, 044, 056 | All rules | 3 |
| G-16 | RC | Matching / reconciliation → none | **match-reconcile engine**: configurable keys and tolerances, 2/3-way match, discrepancy records → exception case | 030, 036, 039 | Finance, procurement, any reconciliation | 3 |
| G-17 | RC | Anomaly detection, forecasting → modelling runtime only | Generic anomaly (z-score / IsolationForest on any schema) and forecast-with-champion/challenger components; outputs labelled *illustrative* unless validated | 016, 030, 039, 054 | All tenants | 3/6 |
| G-18 | RC | Scheduling/optimisation → greedy knapsack only | **Constraint solver component** (OR-Tools CP-SAT in the modelling runtime) with constraints as data | 017, 020, 022, 051, 052 | Rostering, routing, allocation anywhere | 3/6 |
| G-19 | PC | Model routing parity → confined components' `/v1/complete` may bypass tenant model choice and in-house routing for sensitive data (to verify; rule-extract names no model) | Kernel injects the organisation's resolved model, tenant and sensitivity into every component run (not each component reading settings) | Every AI step on student/HR data | All tenants | 3 |
| G-20 | PC | Authority depth → no delegation, no segregation of duties, no k-of-n committee, thresholds block instead of escalate, decider's role not checked by the decision service | **Decide-time policy decision point** used by the decision service and the lifecycle engine: assignee role/scope, SoD exclusions (requester, prior approvers), `governance.delegation` (from/to/scope/window/limit), `governance.authority_matrix` (amount → level, route upward), quorum decision node with recorded votes | 006, 013, 029, 031, 037, 040, 042, 046, 047 | Every approval in every tenant | 3 |
| G-21 | PC | Service-workflow approvals produce no signed decision | Service/lifecycle decide steps emit a signed `governance.decision` with evidence manifest | All human-approved processes | All tenants | 3 |
| G-22 | PC | Autonomy L0–L4 → only agent READ-auto / WRITE-confirm | **`governance.autonomy_policy`** (component/agent × action verb → level + bounds such as amount caps, allowed schemas), enforced in one gate for agent tools, skill writes and effects, recorded in sessions/receipts | All AI-involved processes | All tenants | 3 |
| G-23 | PC | Timers, SLA, escalation, scheduling robustness → cron-only scheduler, timers never fire, SLA declared but ignored, per-component lock across orgs, run history in memory | Scheduler: one-shot `run_at`/`run_after` with verb + body; lock per (component, tenant); durable `platform.run` records. Engine: enforce `sla.escalate` on tick and per-step SLA in service workflows | 008, 014, 015, 046, 050, 053, 060 and all scheduled monitors | All tenants | 3 |
| G-24 | PC | Multi-system coordination → no compensation, no partial-failure ledger, no wait-for-event | Workflow graph `wait_event` and `compensate` nodes reusing governed verbs; idempotency key on `call` effects; step ledger for reconciliation | 008, 046 | All long-running cross-system work | 3 |
| G-25 | PC | Event action failures → `automation._fire` swallows errors and returns 200; processed-event set in memory | Non-2xx on action failure so the relay retries/dead-letters; persisted processed-event ids | All event-triggered | All tenants | 3 |
| G-26 | PC | Process specification + catalogue → `platform.service_spec` lacks trigger, evidence, observability, evaluation, lifecycle; no catalogue view | Extend `platform.service_spec` (no new format) with those sections + a per-process status; **catalogue view** (organisation-scoped list over specs) in the workspace/Studio | All 60 | All solutions | 3 |
| G-27 | RC | Scenario and AI evaluation → no runner | **Scenario runner** executing a spec's acceptance items (submit → tasks → decisions → effects → assertions) against a tenant; AI scorers (groundedness, citation accuracy, extraction F1, classification accuracy); ship Model Lab (ADR-0134) as the AI part | All 60 | All solutions; CI | 3 |
| G-28 | PC | Model usage, latency, cost; per-case trace → stdout only | Durable `metering.usage` from the gateway/runtime (ADR-0079 slice 1) linked to case/run; case trace view | All AI processes; observability §17 | All tenants | 3 |
| G-29 | PC | Retention policy for audit, receipts, run logs | Configurable retention per record class (tenant profile) with legal-hold | Governance (policy: data retention) | All tenants | 8 |
| G-30 | PC | Development → staging → production → only `development` vs `production` exist; an approved listing is installable by every production tenant at once; no staging evidence or promotion | ADR-0158: `staging` environment with production rules; linked environments per organisation; candidate listings; `platform.test_report`; promotion as a signed decision in the production organisation; kernel install gate | All 60 (every release) | Every organisation with a release process | 1 (E1–E2), 3c (E3), with G-27 (E4) |
| G-31 | PC (governance) | Domain ownership too broad → `labour` owns all of `hr` (set 2026-11-25 for the Avsar demo), so the Ministry of Labour decides every organisation's internal HR vocabulary (leave, attendance, compensation, the HR officer role); only `hr.job_*` are labour-market types | Move labour-market types (job posting, application, offer) to an `employment` domain owned by labour; return `hr` to the standards body. Touches Avsar and the Jobs listings (ADR-0140): needs its own decision and a migration | University HR roles (worked around: `org.hr-officer`, option A, 2026-12-03) | Every organisation's HR | later (owner decision) |
| G-32 | PC | Member roles cannot say which shared role they represent → `platform.member_role` has no `acts_as`, so a `student` member is not `education.student` and services whose audience is a shared role cannot match members | `acts_as` on member roles (member_role@0.2.0) honoured where services check their audience | Every student-facing process (L1, L3 …) | Any organisation with members | 3 (with Lighthouse 1) |
| G-06b | PC | Retrieval quality → dense-only, brute force over ~5,000 JSON vectors loaded through the kernel per question; exact codes ("Section 4.11.1", "Form A-12") match poorly | Hybrid search: a kernel search endpoint doing the lexical leg in SQL (partial GIN expression indexes on current knowledge.chunk rows, `arabic`/`english` text search by language, `pg_trgm` for codes; Arabic normalisation — diacritics, tatweel, alef/ya/ta-marbuta — inside the index and query, never in stored text) and then the K-kc audience filter; reciprocal rank fusion (k=60) with the dense leg in knowledge-engine; cached embeddings; pgvector later (not in the current Postgres image) | 001, 009, 018, 043, 055 and every grounded step | All knowledge assistants | 3a (with L1) |
| G-33 | RC | Policy rules beyond thresholds → rule-extract keeps only quantitative {metric, operator, value} rules, with an air-quality (CPCB) prompt in its code; approvals, delegations, attachments and qualitative eligibility are dropped | Deontic extraction: obligation / prohibition / permission / delegation / threshold with actor (a governed role, else `unmapped_role` for review), action, trigger and exception conditions, effective dates (G-15), routing (rules engine only when a computable threshold exists; otherwise workflow + assistant), the citation (chunk hash + anchor) kept, model confidence recorded but never auto-approving; prompt templates per domain outside the code; a new governance.rule version | 005, 013, 021, 024, 038, 040, 044, 056 (policy-driven) | Every organisation's policies | 3c (with L5) |
| G-34 | PC (blocker) | Components run the latest certified version, not the installed one → publishing a version in Studio changes the code running in every organisation that has the component at its next run, before steward approval and without an upgrade (staging 2026-12-03: university-staging/-dev ran `embed-chunks` 0.1.3 with 0.1.2 installed; Janaagraha ran 0.1.2/0.1.3 with 0.1.1 installed). Cause: one overwritten source record and one certificate per component; installs pin nothing. Breaks ADR-0158 for components (staging certification, promotion, rollback) | ADR-0160 (Proposed): per-version source records, install pins version + evidence digest, runs and the launcher use the installed version (verified against the listing history); staged V0 backfill report → V1 → V2 shadow then switch → V3 | All 60 (every component release) | Every organisation | **Before any component is installed in university production** (V0–V2, ~3 days). Interim: treat Publish as deploy-to-everyone — publish only after a green Test, one component at a time |
| G-35 | PC | Engines the host runs in-process never pick up new versions → the host keeps a durable cache of each engine's source and reuses it forever once present (the 'Refresh from marketplace' it documents has no caller), plus an in-memory copy per process. Staging 2026-12-03: the Knowledge app's search ran knowledge-engine **0.1.1** (cached 2026-09-20) while 0.1.2–0.1.4 were certified, approved and installed; ~65 of 146 cached components are behind their listed version (e.g. city-intelligence 0.3.0 vs 0.5.2, chat-engine, finance-engine) **Also (2026-12-03):** the host's fetch of the certified source fails (its developer sign-in is refused: "boot token unavailable (HTTP Error 401)"), so it falls back to the on-disk copy in /app/components — the same folder Studio reads drafts from. Staging a draft for Studio therefore makes the site run it before Test/Publish/approval (happened for knowledge-engine 0.1.4 and converse-engine 0.4.1, both later certified unchanged); the converse engine had also been hand-edited in the cache on 2026-11-29. | Part of ADR-0160: the host loads the organisation's INSTALLED version (cache keyed by version + digest, not by component), and an upgrade refreshes it; meanwhile an administrator refresh per component | Every in-host engine (knowledge, chat, finance, city intelligence …) | Every organisation | With ADR-0160; knowledge-engine refreshed now on owner approval |
| G-36 | PC | A new type version can be validated with the OLD definition, permanently → the kernel caches a type's definition by name for 5 minutes but its compiled validator by (name, version) forever; right after a new version is published, the first write builds the new version's validator from the cached old definition and keeps it (staging 2026-12-03: platform.component_asset@0.2.0 refused its own new fields until the cache was refreshed) | Cache the definition by (name, version) too, or drop a version's validator when its definition is re-fetched; meanwhile refresh the kernel schema cache after publishing a type version | Every type change | Every organisation | Small kernel fix; workaround documented |

## Tenant configuration and data (not platform gaps)

| ID | Type | Item | When |
|---|---|---|---|
| T-01 | TC | `education` domain (owner: standards body) + shared `education.*` roles, then ~25–35 education record types via schema requests — identical in all three environments | 1–2 |
| T-02 | TC | 13 org units, 23 org roles acting as `education.*` shared roles, ~25 users, postings — in `university-dev`, `university-staging`, `university`; Settings → AI = Gemma in each | 1 |
| T-03 | TC | 14 institutional policy sets as `org.policy` / `policy_rule` / rulesets | 2–3 |
| T-04 | DD | Synthetic records (students, staff, courses, budgets, POs, invoices …) for the ten simulated systems | 2 |
| T-05 | DD | Ten knowledge collections of synthetic documents (some bilingual), invoice and credential document sets with expected outputs | 2 |
| T-06 | TC | 60 process specs, offerings/lifecycles/workflows, subscriptions, schedules, router DECIDER/SOURCES per process | 4–6 |
| T-07 | TC | Workspace definitions for Home + 10 roles | 7 |

## Not safely achievable yet (state honestly in demos)

| ID | Type | Item |
|---|---|---|
| N-01 | NS | Validated predictive models (retention risk UNI-016) — no real outcome data; synthetic, clearly labelled illustrative only |
| N-02 | NS | Production enterprise integrations — all ten systems simulated |
| N-03 | NS | Arabic OCR quality — unverified until G-07 is tested |

### G-37 — Record reads are not limited by role within an organisation

**Found:** 2026-12-04 (ADR-0161 S2). The kernel keeps records inside their organisation, but any staff member can read every record of a type; the `sensitive` label does not restrict reads. Role-limited reads exist only for knowledge documents (ADR-0159 audiences). Student grades, attendance and standing are readable by every university staff member.
**Fix (proposed, needs owner approval — kernel):** a governed per-organisation access record per record type listing the roles that may read it (e.g. grades: `education.registrar`, `education.academic-advisor`); the kernel filters query/read results by the reader's effective roles (with acts-as), as it already does for knowledge collections. Generic, not education-specific.
**Status:** closed in staging 2026-12-04 (PQ-211, PQ-212). Kernel patch K-ra enforces `governance.record_access` on query, resolve, aggregate, count and by-id history/prov reads; app-host patch 123 lists a sensitive type in the Data browser only to readers its rule allows. University 0.5.0 carries five education.* rules. Verified by the owner: the registrar sees all five types, facilities staff see none; record-sync (a component) unaffected. Remaining: `/v1/registry/exists` and `/resolve-by-identifier` still confirm a record exists (no contents); rules are per type, not per row (a faculty member sees every student's grades, not only their own sections'); students do not yet see their own records.

> **2026-12-04 (ADR-0161 S3):** G-09 and G-10 closed in staging — writes to a system of record go through an `integration.operation_request` outbox and the `operation-runner` driver; the broker forwards `Idempotency-Key`/`If-Match`, requires a key for writes to a declared write host, and returns the replay answer; verified against the simulated SIS (PQ-213, PQ-214). Still open: declaring operations in a component's certified manifest, and the per-organisation catalogue (G-12, S4).

> **2026-12-04 (ADR-0161 S4):** G-12 closed in staging for writes — a request names a catalogue operation; the organisation's binding picks the system (K-ib, K-ib2, operation-runner 0.2.0; PQ-215, PQ-216). Open: catalogue entries governed in the network by the domain owner (change 1); reads by operation; the install reply exposes a component's run token (security, same class as K-rt stage 2).

### G-38 — Services have one language

**Found:** 2026-12-04 (UNI-009, building the first university service). A service offering (`network.service_offering@0.1.0`) has a single `title`, and its form labels, help texts, choice lists and step names are single-language; Service Studio has no language settings. G-03 made the platform's screens, documents and the Ask bilingual, but not services: an Arabic-speaking student sees an English service title and form.
**Fix (proposed):** offerings carry per-language texts the same way record types do (`titles {locale: text}`, and per-field `labels`, `help`, choice `labels`, step `titles`), optional and additive; Service Studio shows a language switcher for the organisation's locales (tenant profile) with the default language required and others optional; the site, the Ask, My applications and the Task Inbox show the person's language with fallback to the default. Generic — every organisation with more than one language.
**Status:** open. Interim: the university's first service (*Unanswered question*) is published with its English title.

### G-39 — Service Studio assumes a city

**Found:** 2026-12-04 (UNI-009). A service saved by Service Studio carries `"domain": "urban"` and `"audience": "civic.resident"` whatever the organisation is — not shown on any screen; the university's first service (*Unanswered question*) has both. Also: "Who can apply" offers *Anyone with a verified identity* as the default; a step's outcomes are fixed to approve / send back / reject.
**Fix (proposed):** the domain and audience come from the organisation (its governed domain, its member roles) and are shown and editable; outcomes per step configurable (labels + whether a note is required). Generic.
**Status:** open; harmless for the first service, needed before student-facing services.

### G-40 — Configuration packages have no screens

**Found:** 2026-12-04 (owner, carrying a Service Studio change to staging). ADR-0158 rule 3a's pipeline — capture in
development, seal as a configuration package in the network, install in staging, promote to production after
certification — exists in the network (N32) and is used only by the operator's tenant bootstrap. An organisation's
administrators cannot publish a version from development, see what it contains or how it differs, install it in
staging, or promote it — they depend on an operator running a script.
**Fix (proposed):** a generic **Settings → Releases** page, the same in every environment, showing the pipeline:
development — *Publish a new version* (what it will contain by record type, what changed since the last version, a
note), staging — *Install version X* (the install record: written / failed), production — *Promote* (needs an active
certification; the decision goes through a case → Task Inbox → signed decision, ADR-0158 E3). Uses the existing
network and kernel calls; the bootstrap stays an operator tool for creating organisations.
**Status:** open.

### G-41 — Knowledge documents cannot be edited; Docs and the Knowledge library are not connected

**Found:** 2026-12-05 (UNI-009 R3). The Knowledge app lists a collection's documents, their content, original file,
version history and stages, and can reprocess — but cannot edit a document, add a new version of one, or retire one
(retiring exists only in the operator's bootstrap). The Docs app (`doc.document`) edits documents but has no way to
send one to the library.
**Owner decision (2026-12-05):** people edit in the **Docs app** and publish into the **Knowledge library** — one
editor for everything, the library stays the governed, searchable set.
**Fix (proposed, generic):**
- Docs → **Publish to the Knowledge library**: pick a collection (allowed by its `steward_role`, or administrators /
  knowledge stewards), language, document type; files a `knowledge.ingest_request` with the document's text and a
  link back to the doc (`source_doc`). Publishing the **same doc again** makes a **new version** of the same knowledge
  document (re-sectioned, re-embedded; history kept), never a second document.
- Knowledge app: for a document published from Docs, **Edit in Docs**; for any document, **Retire** with a reason
  (status only, never deleted) — both for the collection's stewards.
- R3 (add to FAQ) creates the FAQ entry **as a Docs document** published to the FAQ collection, so staff correct it
  in Docs later like anything else.
**Status:** built and deployed on staging 2026-12-05 (types collection 0.2.0 / document 0.4.0 / ingest_request 0.3.0;
app-host patch 130, apps 130b; university 0.11.0; PQ-231) — owner tests pending.

### G-42 — The knowledge pipeline is not production-grade; components re-implement platform concerns

**Found:** 2026-12-05 — two code reviews of `doc-ingest` (one external: 4.8/10, "proof of concept") and verification
on staging. Text could be lost silently (failed PDF pages), document ids could collide, recovery could reset
downstream state, partial text could feed rule extraction; and the runtime gives scheduled runs **no** memory/CPU
limits, root, and open network access (`confinement_min` is not enforced).
**Done:** doc-ingest 0.2.5 + rule-extract 0.1.1 + `knowledge.document` 0.5.0 (identity, idempotent recovery,
per-page extraction quality, limits, redirect checks; 33 tests) and platform-guarantee tests against the live
scheduler and launcher (6 hold, 5 known gaps). Details, identity rules and the 28-item register (DI-01…DI-28):
`08-doc-ingest-review.md`.
**Platform fix (proposed):** ADR-0162 *Component Engineering Standard* — components state domain policy; the SDK
and platform own transport, claiming, idempotency, paging, egress, limits, confinement, provenance, logs and run
reports; conformance checked in Studio Test and at certification. doc-ingest's own limits and reclaim are interim
until then.
**Status:** open — DI-03 (approval of partial extractions), DI-11/12 (runtime confinement) and DI-13 (filestore
exposure, to verify) first.

