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
| G-06 | PC | Knowledge collections and access → no collection/audience/language; any user reads any chunk; `resolve-citation` unrestricted; brute-force ≤5000 | `collection`, `audience` (roles), `language` on `knowledge.document`; kernel row filtering of chunks/embeddings via the parent document; authorised `resolve-citation`; vector index (pgvector) | 001, 009, 018, 043, 055 and every grounded step | All tenants with mixed audiences | 2 |
| G-07 | RC | OCR in ingest → `pypdf` only; Tesseract English-only; PaddleOCR Arabic unverified | OCR fallback in `doc-acquire` via the `paddleocr` runtime, language from configuration; Arabic models in both OCR runtimes | 004, 035, 038, 041, 045 | Any scanned-document domain | 2–3 |
| G-08 | RC | Missing/contradictory knowledge → no detector | Knowledge-gap signal in `knowledge-engine` (low score / conflicting citations) → `route_to` a knowledge-steward case | 001, 009, 018, 043 | All knowledge assistants | 3 |
| G-09 | PC | Enterprise **write** operations → only ad-hoc `ctx.fetch` POST; no contract, no retries | Connector **operation** interface (`@connector.op`): request/response schema refs, `side_effect`, `idempotent`, idempotency key, retry policy, error-code map; broker retries only idempotent or keyed operations (aligns with DEBT-B179) | 007, 008, 011, 013, 029, 037, 040, 046, 047, 052 … | All transactional integrations | 2 |
| G-10 | PC | Idempotency keys → `ctx.fetch` drops headers | Forward an allow-list of headers (`Idempotency-Key`, `Content-Type`) through `/v1/fetch` | Same as G-09 | All | 2 |
| G-11 | RC | Ten simulated enterprise systems → none (fixed-row demo connector only) | **`sim-system` component**: declarative system definition (operations, schemas, seed state, state transitions) + fault profile (latency, error rate, timeouts, partial pages, duplicates) from a component asset; own state store; the ten systems are ten configurations | 40+ processes | Every demo/test of any domain; contract testing | 2 |
| G-12 | PC | Operation catalogue + replaceable adapters → verbs restricted to 13 canonical names (ADR-0108); bindings global per verb | **`integration.operation` catalogue** mapping business operations (GetStudent, CreatePaymentRequest …) to a canonical verb + schemas + binding; bindings scoped by tenant/adapter so sim → real is a data change | All integrated processes | All tenants | 2 |
| G-13 | RC | Generic document/text intelligence → domain-specific classifiers only | Schema-driven **extract** (OCR + LLM, field confidence), **classify-and-route** (taxonomy + org routing from data), **verify** (rules + LLM consistency), **evidence-assess** (requirements vs evidence), **report assembly** | 003–005, 010, 014, 028, 035, 038, 041, 045, 050, 053, 057–060 | All tenants | 3 |
| G-14 | PC | Role permissions (what a role may do beyond task steps) → ADR-0151 decision 6 not built; role grants have no read-vs-act distinction (found in staging access checks, PQ-181: the auditor cannot read across units) | Role permission sets checked by the host/kernel, including read-only permissions (audit, compliance) | Workspaces, admin functions, audit and compliance read-across | All tenants | 3 (interim 2026-12-03: auditor + compliance officer granted university-wide scope; no workflow routes decisions to them) |
| G-15 | PC | Policy effective dating → rules have no valid-from/to or version pinning | `valid_from`/`valid_to`/`version` on `policy_rule`; evaluate "as of"; record ruleset version in decision evidence | 005, 013, 021, 024, 038, 040, 044, 056 | All rules | 3 |
| G-16 | RC | Matching / reconciliation → none | **match-reconcile engine**: configurable keys and tolerances, 2/3-way match, discrepancy records → exception case | 030, 036, 039 | Finance, procurement, any reconciliation | 3 |
| G-17 | RC | Anomaly detection, forecasting → modelling runtime only | Generic anomaly (z-score / IsolationForest on any schema) and forecast-with-champion/challenger components; outputs labelled *illustrative* unless validated | 016, 030, 039, 054 | All tenants | 3/6 |
| G-18 | RC | Scheduling/optimisation → greedy knapsack only | **Constraint solver component** (OR-Tools CP-SAT in the modelling runtime) with constraints as data | 017, 020, 022, 051, 052 | Rostering, routing, allocation anywhere | 3/6 |
| G-19 | PC | Model routing parity → confined components' `/v1/complete` may bypass tenant model choice and in-house routing for sensitive data (to verify) | Kernel injects tenant, model choice and sensitivity from the run spec | Every AI step on student/HR data | All tenants | 3 |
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
