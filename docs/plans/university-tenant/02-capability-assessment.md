# University Tenant — Phase 0 Capability Assessment

Date: 2026-12-03. Responds to brief §2 ([`00-implementation-instructions.md`](00-implementation-instructions.md)).
Method: read-only inspection of the live staging services (`airos`: network, identity, kernel, app host, scheduler,
automation, model gateway, runtime manager), the components repo, the platform-spec reference code and the ADRs, in
four parallel investigations; findings re-checked where they were security-relevant. Line numbers refer to the live
staging files on this date. Gap IDs (G-nn, S-n) refer to [`03-gap-register.md`](03-gap-register.md).

**Categories:** **A** Available · **P** Partially available · **M** Missing reusable capability · **T** Tenant-specific
configuration.

---

## 0. Headline findings

1. **The spine exists.** Tenant creation, an org model with scoped authority, governed record types, a knowledge
   pipeline with citations, a deterministic rule engine, recommendations → signed human decisions with receipts, a
   lifecycle/workflow engine, events, schedules, install-time seeding and Studio publishing are all real and in use.
2. **Two isolation defects must be fixed before onboarding a new organisation** (S-1 identity overwrite, S-2
   cross-tenant subscription matching). Both are confirmed in code.
3. **The process descriptor already exists:** `platform.service_spec` (ADR-0109, Proposed) — the brief's "do not invent
   a parallel format" is satisfiable by extending it, not by a new type.
4. **The largest generic gaps** are: write operations to enterprise systems + a simulated-system component; knowledge
   collections with access control; SLA/timers/escalation actually firing; authority features (delegation, segregation
   of duties, quorum, threshold routing); action-level autonomy; Arabic with right-to-left; workspaces; an evaluation /
   scenario runner; model usage & cost records.

---

## 1. Tenancy, identity, organisation, roles

| Requirement (brief) | Cat. | Evidence |
|---|---|---|
| Create a production tenant | A | `POST /v1/tenants` (network `api.py:2514`, steward-only; creates steward key + `ds:<id>:steward`, env default `production`); governed join route `/v1/join/decide` (`:732`) creates `<id>-admin` (create-only, must-change password) |
| Repeatable, idempotent setup | P | Idempotent operator script exists (`operator/legacy-staging/urban-demo/provision_urban_demo.py`); apps seeded at first admin login; roles/org/site come from solutions installed by hand → G-01 bootstrap manifest |
| Synthetic demo users with roles | A (+S-1) | `/bridge/user-create` (`app_host:3175`); effective roles = token roles + `governance.role_grant` + acts-as (`:2286`, patch 85) |
| Isolation of users | **P — defect S-1** | Usernames are global (`identity.py` `USERS`); `_provision_login` (`app_host:5277`) creates without `create_only` → can overwrite/move another organisation's user |
| SSO / MFA | M | OIDC hook only (ADR-0068); not needed for the demo — record only |
| Org units, hierarchy, positions, reporting lines | A | `org.*` types in `components/solutions/org-foundation-basic-erp/govern_schemas.py`; Org Setup app 0.6.0 |
| Contextual authority by unit | A | `org-rbac-engine` posting → scoped `role_grant` with ancestor containment (`grant_covers`) |
| 23 university roles | T | Organisation roles via `/bridge/org-roles` (patch 83), immediate, with `acts_as` |
| Shared `education.*` vocabulary | T (governance step) | No `education` domain among 64; standards body creates the domain (`/v1/domains`), owner assigned (N13); then roles/types decided by the owner |
| Role permissions (beyond task-step roles) | M | ADR-0151 decision 6 not built → G-14 |
| Data isolation between tenants | A | Kernel id-prefix reads, `_assert_write_own_tenant`; scoped exceptions for platform services |
| Event isolation | **P — defect S-2** | `automation.py:94 _matches` has no tenant check; subscriptions of all tenants are loaded |

## 2. Languages and experience

| Requirement | Cat. | Evidence |
|---|---|---|
| English + Arabic | P | i18n runtime (`/shared/i18n.js`, `AOS.t`, locale on user prefs); but `SUPPORTED_LOCALES` is deployment-wide (default `en,hi`), RTL map empty (`i18n.js:18`), no `ar` labels/INTL/catalogue, CSS uses left/right, ~3 of ~62 apps translated → G-02, G-03 |
| Per-tenant language, currency, timezone | M | Deployment-wide locales; currency default INR (`i18n.js:70`) → G-02 tenant profile |
| University Home + 10 role workspaces | M | Desktop = role-gated app grid (`_may_access_app :2480`) + Inbox; Home counts only network items; no workspace/dashboard composition → G-04 |
| Public site `/t/university` | A | Organisation site, services, website assistant (ADR-0155), member apply |
| Branding | M (low) | Deployment-wide themes only → G-02 |
| Notifications | P | `notify.py` writes `platform.inbox_item` only; tenant default `"kmc"` bug; email provider used only for join; no templated email/SMS in user language → G-05 |

## 3. Information plane

| Requirement | Cat. | Evidence |
|---|---|---|
| Govern education record types | A + T | Schema requests with five lints and steward/domain-owner approval (network `:1892–1990`); production tenants cannot use local schemas |
| Reuse existing types | A | 380 schemas/64 domains: `hr.*`, `finance.*`, `procurement.*`, `org.*`, `credential.*`, `doc.document`, `project.*` |
| Relationships, identifiers, provenance, history | A | `x-ref`, `identifiers[]` + resolve-by-identifier (kernel `:1463`), bitemporal `/history`, `/prov` |
| External-system information not stored | A | `x-source` route/cache placements (kernel `:336–465`); live sources refuse as-of queries |
| Workflow/runtime state | A | `platform.case`, lifecycle, tasks, inbox items |
| Knowledge ingest → chunk → embed → retrieve → cite | A | `_run_ingest_pipeline` (`app_host:552`), `knowledge-engine`, citation re-hash |
| Knowledge collections | M | No collection/audience/language on `knowledge.*` → G-06 |
| Knowledge access control (students vs staff) | M | Tenant-wide reads; `resolve-citation` returns text to any hash holder → G-06 |
| Arabic retrieval | P | `bge-m3` multilingual; chunker and OCR not verified on Arabic → G-03, G-07 |
| OCR in ingest | M | `pypdf` only → G-07 |
| Route missing/contradictory knowledge to review | P | `ctx.route_to` exists; no detector → G-08 |
| Retrieval scale | P | Brute-force cosine over ≤5000 embeddings → G-06 (index) |

## 4. Enterprise systems and integration

| Requirement | Cat. | Evidence |
|---|---|---|
| Read operations | A | `data.read` connectors (warm, broker gateway, paging, error map); config-driven `rest-connector` |
| Write / transaction operations | P | Only an engine calling `ctx.fetch` POST through the broker (egress, rate limit, secret injection, audit); no governed write contract → G-09 |
| Idempotency keys | M | `ctx.fetch` drops headers → G-10 |
| Retries / backoff | M | Single call through the gateway → G-09 |
| Ten simulated enterprise systems | M | Only a fixed-row `demo-connector` → G-11 |
| Operation catalogue (GetX/CreateX, contracts, side effects, permissions) | P | Verbs carry request/response contracts, but ADR-0108 restricts verb names to 13 canonical plane verbs; bindings are global per verb; no side-effect/idempotency/error metadata → G-12 |
| Replaceable adapters | M | Bindings not scoped by tenant/adapter → G-12 |
| Vault secrets, governed egress | A | Broker `/v1/fetch` |

## 5. Intelligence plane

| Capability | Cat. | Evidence / representation |
|---|---|---|
| Knowledge retrieval, grounded answers | A | `knowledge-engine` retrieve, `ai-assist`, agent `search_knowledge` |
| Document extraction | P | OCR runtimes present (`ocr` English-only, `paddleocr`, `vision`), no extraction engine → G-13 |
| Document classification / verification | P | Domain-specific classifiers only (news, report triage) → G-13 |
| Eligibility assessment | A + T | `rule-engine` (`governance.policy_rule`, all/any/not, 11 operators, rulesets, trace) — deterministic |
| Policy interpretation | P | `policy-engine` (`org.policy` by rank/role/unit), `find_rules`; no effective dating → G-15 |
| Classification and routing | P | Lifecycle `route.role` + scope is generic; no generic classify-and-route skill → G-13 |
| Recommendation | A | `governance.recommendation` + skills |
| Matching / reconciliation | M | → G-16 |
| Summarisation | A | `ctx.ai`, `ai-assist`, agent `summarize_data` |
| Anomaly detection | M | modelling runtime only → G-17 |
| Evidence assessment | P | `decision-assurance` dossier; `evidence-gap-recommender` is air-specific → G-13 |
| Scheduling / optimisation | M | Greedy knapsack only → G-18 |
| Predictive analytics | P | modelling runtime (sklearn/xgboost) + champion/challenger pattern (air-specific) → G-17; retention risk must be labelled illustrative |
| Report generation | P | Docs/Sheets/Slides drafting, proposal drafter → G-13 |
| Agents with bounded tools | A | `/bridge/agent` (10-step loop, tools from shelf apps, READ auto / WRITE confirm, `platform.agent_session` audit); Agent Studio = `platform.agent_profile`/`agent_skill` records |
| Model choice, in-house routing for sensitive data | P | Host calls honour tenant model choice and sensitivity; confined components via kernel `/v1/complete` likely do not → G-19 (to verify) |

## 6. Governance and authority

| Requirement | Cat. | Evidence |
|---|---|---|
| Institutional policies (14 areas) | T | `org.policy`, `governance.policy_rule`, rulesets; documents → `rule-extract` → approval |
| Authority separate from AI | A | AI writes recommendations; signed `governance.decision` by the authority (`decision.py`, Vault key) with `evidence_manifest`; public `/verify` |
| Contextual authority | A | Scoped grants (org-rbac) |
| Thresholds | P | Lifecycle `guard.compute` (e.g. `approval_limit` in `hr-workflows`) blocks; no routing to a higher level → G-20 |
| Delegation of authority | M | Not built (ADR-0152 later decisions; ADR-0148 proposed) → G-20 |
| Segregation of duties | M | `actor_field` equality only → G-20 |
| Multi-stage approvals | A | Lifecycle graph decision/gateway nodes with `after` joins |
| Committee / quorum | P | All-of joins only; no k-of-n or vote record → G-20 |
| Decider holds the assigned role | **P** | Decision service does not check it (kernel read ACL only) → G-20 |
| Signed decision for every approval | P | Service-workflow approvals mark tasks done without a signed `governance.decision` → G-21 |
| Governed action after approval | A | `sop_workflow` instantiate; lifecycle effects `call {engine, verb, required}` |
| Autonomy L0–L4, enforced outside the model | M | Only READ-auto / WRITE-confirm in the agent; `confinement_min` is sandboxing, not autonomy → G-22 |

## 7. Execution plane

| Pattern / requirement | Cat. | Evidence |
|---|---|---|
| User-initiated request | A | Service Studio offering → `h_service_open/advance` (`lifecycle-engine run.py:476–583`) |
| Event-triggered | A (+S-2) | Event outbox → relay (at-least-once, backoff, dead-letter after 6) → automation → governed verb |
| Scheduled | P | Cron per minute works; overlap lock per component across organisations; history ~200 runs in memory → G-23 |
| Long-running workflow | P | Cases persist; graph timers write one-shot schedules but the scheduler is cron-only → G-23 |
| Human-approved action | A | Lifecycle transitions with role + guard; Inbox actions |
| Exception-driven case | P | Guard + subscription opening a case (configuration) |
| Monitoring & intervention | P | Scheduled engine + Inbox; no live case/SLA operations view → G-04 |
| Multi-system coordination | P | `call` effects, federated legs; no saga/compensation or partial-failure ledger → G-24 |
| Retries / timeouts / idempotency | P | Relay only; automation swallows action failures and returns 200 (no retry) → G-25 |
| Escalation and SLAs | M | Declared in schema/Service Studio, never enforced → G-23 |
| Pick up / release / reassign | A | Patch 86 (ADR-0152 part 1) |
| Absence / delegation of tasks | M | ADR-0152 later decisions → G-20 |
| Service-workflow branching | P | Service Studio offerings are linear; use `platform.lifecycle`/`platform.workflow` for branches |

## 8. Studio, solutions, process specification

| Requirement | Cat. | Evidence |
|---|---|---|
| Configuration packaging / tenant package | A | Solution `__contributions__` (`$tenant`, `app_host:15632`), `setup:` runs, `inputs:`, lifecycle hooks (ADR-0104) |
| Studio in a production tenant | P | Studio is developer-only (sandbox); production authoring = Service Studio, Settings, Org Setup, Knowledge → build in AirawatDeveloper, install in `university` |
| Process specification | P | `platform.service_spec` (ADR-0109; e.g. `components/solutions/org-foundation/basic-erp.service-spec.yaml`) covers domain model, operations, rules, workflows, apps, roles, acceptance, status per element; lacks trigger, evidence, observability, evaluation, lifecycle sections → G-26 |
| 60-process catalogue with status | M | No catalogue view → G-26 |

## 9. Testing, evaluation, observability

| Requirement | Cat. | Evidence |
|---|---|---|
| Platform regression | A | `make verify` nets (unit, conformance, flowmap, vaultscope, netdoors, ops, restore-drill, matrix, fresh install) |
| Component tests | A | Studio Test, engine unit tests, interface conformance suites (ADR-0090) |
| Process scenario tests (positive/negative/exception) | M | No runner executes acceptance criteria against a tenant → G-27 |
| AI evaluation (groundedness, citations, extraction accuracy) | M | Model Lab (ADR-0132/0134) not in code; no groundedness checker → G-27 |
| Decision audit (who, authority, evidence) | A | Signed decisions + evidence manifest; attributed bitemporal writes (ADR-0056) |
| Egress, media, Vault audit | A | `prov.egress`, `prov.media_session`, Vault audit device |
| Model usage, latency, cost | M | Gateway prints usage to stdout only; ADR-0079 proposed → G-28 |
| Durable run logs, per-case trace | M | In-memory run ring; no trace linking a case to its runs and model calls → G-23, G-28 |
| Retention policy | M | Only per media/file type → G-29 |

---

## 10. What this means for the lighthouses

| Lighthouse | Ready today | Blocked by |
|---|---|---|
| L1 UNI-009 Student policy assistant | Ingest, retrieval, citations, assistant | G-06 collections/ACL, G-02/03 Arabic+RTL, G-08 gap routing, G-27 evaluation |
| L2 UNI-035 Invoice extraction | OCR runtimes, `ctx.ai`, governed types | G-13 extraction engine, G-07 OCR in ingest (Arabic optional), G-27 extraction scoring |
| L3 UNI-014 Grievance management | Service Studio offering, cases, tasks, pick-up/reassign, Inbox | G-23 SLA/escalation, G-05 notifications, G-13 classify-and-route; S-2 |
| L4 UNI-036 Invoice reconciliation | Rule engine, cases, recommendations | G-11 simulated systems, G-09/12 operations, G-16 match/reconcile |
| L5 UNI-013 Scholarship processing | Rules, recommendations, signed decisions, governed effects | G-20 committee/SoD/thresholds, G-21 signed decisions in workflows, G-11/09 finance write |
| L6 UNI-046 Employee onboarding | Org/HR types, lifecycle, effects | G-24 compensation, G-23 timers, G-11/09 HRMS/IT writes, G-10 idempotency |

The plan's Phase 3 is therefore larger than first estimated; see the revised sequence in
[`01-implementation-plan.md`](01-implementation-plan.md) §4a.
