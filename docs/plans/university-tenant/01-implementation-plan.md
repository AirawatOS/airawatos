# University Tenant — Implementation Plan

Responds to [`00-implementation-instructions.md`](00-implementation-instructions.md) (the brief). Drafted 2026-12-03.
Status: **proposed — awaiting owner decisions in §9 before Phase 1.**

This plan is grounded in what the platform demonstrably does today (much of it exercised end to end on staging between
2026-11-29 and 2026-12-02: Studio publish/compose, sandbox installs, Knowledge → rule extraction → approval,
recommendation → router → Task Inbox, Settings config, the launcher's certified-source delivery). Items marked
**(P0-verify)** are believed true but must be confirmed in Phase 0 before anything is built on them.

---

## 1. Review of the brief

**Strong and right for AirawatOS.** Configuration over code, reuse before development, authority separate from AI,
deterministic-first, systems of record stay external, a gap register, and honest status reporting are exactly the
platform's own rules (memory: *reuse platform mechanisms*, *generic network mechanisms*). The lighthouse-then-templates
sequence is the correct way to avoid 60 bespoke builds.

**Where the brief needs a decision or a correction:**

1. **Scale vs. honesty.** "All 60 configured, executable, tested with positive/negative/exception scenarios" is several
   weeks of work even at high reuse. The brief already forbids over-claiming; the plan therefore tracks per-process
   status in five states (§7) and sets the Phase 6 exit at *executable + scenario-tested*, not "demo-ready UI".
2. **Arabic.** The platform ships locales `en,hi` only (app host `SUPPORTED_LOCALES` default; verified 2026-12-03). Arabic
   needs a generic enhancement: an `ar` catalogue **and right-to-left layout** in the shell and shared UI kit. That is a
   platform gap (G-1), not tenant config. Proposal: Arabic for the Lighthouse-1 assistant and the University Home first.
3. **"Plans" and "autonomy levels L0–L4"** have no dedicated platform abstraction today (P0-verify). The decision spine
   gives recommendation (AI) vs. decision (signed, by a person) vs. governed action; L0–L4 should be expressed as a
   *policy on actions* evaluated outside the model — likely a new generic record type + enforcement point (G-2).
4. **Process catalogue / standard process spec.** There is no governed "process" record linking a business process to
   its components, triggers, authority and tests (P0-verify against Service Studio services and Studio projects). The
   brief forbids a parallel format, so the plan proposes the smallest generic addition: a governed process descriptor
   that *references* existing records rather than duplicating them (G-3), with Studio projects as the build unit.
5. **Scheduling/optimisation and prediction.** No solver component exists (G-4). Prediction exists as a pattern
   (pm25-features / pm25-model with a champion/challenger gate) but nothing for students; retention risk (UNI-016) must
   be a labelled *illustrative rule-based* score, per the brief.
6. **Where it runs.** This checkout is the DEMO (staging, `airos`) instance; every staging change is logged in
   `PORT-QUEUE.md` (platform-spec, branch `chore/legacy-staging-demo-ops`). The plan assumes the tenant lives on staging
   (decision §9-1).

---

## 2. Platform mechanisms to build on (first-cut mapping)

| Brief area | AirawatOS mechanism (today) | First-cut category |
|---|---|---|
| Tenant creation | Network `/v1/tenants` + identity realm + participant (ADR-0116); environment `production`/`development` | Available (P0-verify the operator path) |
| Repeatable tenant package | Solution **contributions** (ADR-0092 §I: governed records with `$tenant` placeholders materialised at install) + seed drivers + install-time `setup:` runs | Partially available |
| Org units, reporting lines | Org Setup app / `org-rbac-engine` in the *Org Foundation (basic ERP)* solution | Partially available (P0-verify hierarchy) |
| Roles & authority | Shared role catalogue (`governance.role`, domain-owned), organisation roles + role mapping "acts as" (ADR-0151), role grants, officer authority (ADR-0147 amendment) | Available |
| Users | Tenant-admin user creation (`/bridge/user-create`), identity realms | Available |
| Information entities | Governed record types (schema requests → steward approval), registry with bitemporal versions and provenance | Available (tenant + vocabulary work) |
| Knowledge | Knowledge app → `doc-ingest` → `doc-chunk-version` → `embed-chunks` (bge-m3) → retrieval with citations (`/bridge/retrieve`, `resolve-citation`); `rule-extract` 0.1.7 → human approval | Available; gaps: ingest failures invisible in Knowledge UI, per-collection permissions (P0-verify) |
| Grounded assistant | `/bridge/ai-assist` (grounded, confirm-gated actions), `doc-ask`; shared `AOS.assistant` drawer; per-org model choice, sensitivity routing to in-house models | Available |
| Enterprise systems | Data connectors (warm connector placement, `connector-demo-connector` running), governed egress, secrets via Vault | Partially available — **no simulated-enterprise-system component** (G-5) |
| Enterprise operation catalogue | Governed interfaces/verbs (`designing-a-verb`, verb bindings) | Partially available (P0-verify fit for request/response operations) |
| Intelligence components | Components: driver / engine (verbs) / skill / app; `ctx.ai` → model gateway; OCR and vision runtimes present (`ocr`, `paddleocr`, `vision` images attested) | Available; extraction, classification, matching skills to build generically |
| Rules / eligibility | `governance.rule` (+ rule engines), deterministic evaluation in skills (pattern proven by air-quality advisory) | Available; generic rule-evaluation component to confirm (P0-verify `governance-rules`, `rule-engine`) |
| Recommendations → decisions | `governance.recommendation` → `decision-router` 0.5.1 (DECIDER + SOURCES) → case/task/inbox → `/bridge/decide` → signed `governance.decision` with evidence manifest (receipt) | Available |
| Workflows, cases, tasks | Service Studio declarative services: workflow → case → Task Inbox; pick up / release / reassign (ADR-0152); intake grant | Available |
| Long-running / retries / compensation | Scheduler + events/subscriptions (ADR-0104), jobs (ADR-0140) | Partially available — no saga/compensation primitive (G-6, P0-verify) |
| Notifications | `airawat-notify` service | Available (P0-verify channels) |
| Schedules | `platform.schedule` (cron, per tenant) | Available; known limits: overlap lock is per component across orgs, run history keeps only ~1 h |
| Evidence, provenance, audit | Provenance on every record, receipts on decisions, run logs, model-interaction receipts | Available; gap: run history retention |
| Config without code | Settings → Components → Configure (`platform.component_config`, now delivered to runs — kernel K-cfg) | Available (fixed 2026-12-02) |
| Studio | Projects, scaffold, Test, Publish (sandbox), Publish as Solution (local install), Submit for review → steward | Available (fixed 2026-12-01/02) |
| Workspaces / home | Desktop with role-gated apps; organisation public site `/t/<tenant>`; Home attention counts | Partially available — no "workspace" grouping (G-7, P0-verify) |
| AI evaluation | Model Lab benchmark work (ADR-0134, proposed) | Missing as a generic eval harness (G-8) |
| Bilingual UI | Locales `en,hi` | Missing for Arabic + RTL (G-1) |

---

## 3. Shape of the solution

- **Generic platform work** (components repo + platform patches; reusable by any tenant):
  - a **simulated enterprise system** component: config-driven operations (input/output schema, seed records,
    state transitions, injectable faults), so the ten systems are *ten configurations of one component*;
  - shared **intelligence components**: knowledge assistant (existing), document extract/classify/verify, rule
    evaluation, match/reconcile, classify-and-route, summarise, evidence-assess, report assembly, a constraint
    **scheduler** (CP-SAT or similar), an illustrative risk scorer;
  - **governance**: action-level autonomy policy (L0–L4) enforced outside the model; thresholds, delegation and
    segregation of duties on decisions (extend what ADR-0147/0151 already give);
  - **process descriptor + catalogue** and an **evaluation harness** (scenarios as data, run against any process);
  - **Arabic + RTL**.
- **University tenant package** (tenant-specific, no code): one solution whose *contributions* carry the org
  structure, roles, users, policies, rules, prompts, record seeds, enterprise-system configurations, process
  descriptors and test scenarios — so `install` recreates the tenant idempotently, and `reset` = retire + reinstall.
- **Processes** are compositions: a process descriptor points at a service workflow (cases/tasks), the components it
  invokes, the rules and authority it uses, its triggers and its scenarios.

---

## 4. Phases

Effort is in focused working days for one engineer with this assistant, assuming no major platform surprises; Phase 0
re-estimates everything.

| Phase | Work | Exit criteria | Est. |
|---|---|---|---|
| **0 · Inspect & assess** | Read tenant/identity/participant creation, org-rbac, roles, Service Studio workflows, connectors, interfaces/verbs, notify, rule engines, OCR runtime, i18n; capability assessment of every brief requirement (4 categories); gap register v1; confirm §9 decisions | `02-capability-assessment.md` + `03-gap-register.md` reviewed by owner | 2 |
| **1 · Tenant** | Create `university` (Demo University, production environment) through the real operator path; tenant package skeleton (solution + contributions); 13 org units; 23 roles (map to shared role catalogue, propose new `education.*` roles to the domain owner); ~25 synthetic users; role-gated Desktop | Install/reinstall is idempotent; each demo user sees only their apps; isolation spot-checked against another tenant | 2 |
| **2 · Information** | Classify 60+ entities (tenant-maintained / external / reference / document / derived / runtime); request education record types (schema requests → steward); knowledge collections (10) with synthetic docs incl. a few Arabic; simulated-enterprise component + configs for the ten systems; operation catalogue | Operations callable with success/validation/auth/transient-failure modes; documents searchable with citations | 4 |
| **3 · Shared components** | Intelligence components above; autonomy policy + enforcement; process descriptor; eval harness | Each component tested alone, published, certified | 5 |
| **4 · Lighthouses** | The six (§5), one vertical slice at a time, each finished through the real UI | Each lighthouse passes its scenarios end to end; gaps logged | 8 |
| **5 · Templates** | Turn lighthouse configurations into the 13 templates (§6); prove "new process by configuration only" on 3 processes | 3 processes added with zero new code, measured | 3 |
| **6 · Remaining 54** | Configure by template, add scenarios, run | Status table per process; no process "done" without passing scenarios | 10–15 |
| **7 · Experience** | University Home, 10 role workspaces, process catalogue view, Studio additions | Each persona completes a scripted journey | 4 |
| **8 · Hardening** | Regression (existing tenants), security/governance tests, resilience tests, metrics, docs, reset & demo runbook | Definition of Done (brief §22) checked item by item | 4 |

Total ≈ **42–47 working days**. A credible early demo (tenant + Lighthouses 1–3) is reachable at ~day 14.

---

## 5. Lighthouse plan (what each proves, what it needs)

| # | Process | Built from | Proves | Known risks |
|---|---|---|---|---|
| L1 | UNI-009 Student policy assistant | Knowledge pipeline + `ai-assist` grounded answers + citations; "insufficient information" → a review task | RAG with citations, access control, refusal, Arabic (G-1) | Per-collection permissions (P0-verify); model capacity (the hosted GPU returned "at capacity" on 2026-12-01) |
| L2 | UNI-035 Invoice extraction | OCR runtime + generic extract skill (schema-driven) + validation | Structured extraction, confidence, eval against expected JSON | OCR runtime placement; synthetic invoice set needed |
| L3 | UNI-014 Grievance management | Service Studio service (intake form → case → tasks) + classify-and-route skill + escalation schedule + notify | Cases, routing by org unit, authority, escalation, audit | Escalation timers (P0-verify) |
| L4 | UNI-036 Invoice reconciliation | Simulated Finance + Procurement systems + deterministic 3-way match + AI discrepancy note → exception case | Multi-operation integration, deterministic + AI split, exceptions | Depends on G-5 |
| L5 | UNI-013 Scholarship processing | Simulated SIS + rules (eligibility) + document verify + recommendation → decision by Scholarship Committee → governed award action in Finance | Authority, human-approved decisions, governed financial action, receipts | Committee (multi-approver) decisions — G-9 if not supported |
| L6 | UNI-046 Employee onboarding | HRMS + identity/IT + facilities simulated systems; long-running workflow; partial-failure + retry + reconciliation | Multi-system coordination, compensation, completion tracking | Saga/compensation (G-6) |

---

## 6. Templates → shared components

| Template | Shared components | Example processes |
|---|---|---|
| Knowledge Assistant | knowledge pipeline, grounded assistant | 001, 009, 018, 043, 055 |
| Document Processing | OCR, extract, classify | 004, 035, 041, 045 |
| Eligibility Assessment | rule evaluation (+ extract) | 005, 012, 021, 024, 044 |
| Verification Workflow | verify skill + case + approval | 003, 038, 041, 047 |
| Request & Case Management | intake service + classify-and-route + escalation | 010, 011, 014, 050, 053 |
| Approval Workflow | service workflow + authority + thresholds | 037, 040, 047, 049 |
| Reconciliation | match/reconcile + exception case | 030, 036, 039 |
| Multi-system Onboarding | long-running workflow + enterprise operations | 008, 046 |
| Scheduling & Optimisation | constraint scheduler | 020, 022, 051, 052 |
| Proactive Monitoring | schedule + rule evaluation + notify | 015, 054, 056 |
| Evidence Assessment | evidence-assess skill + case | 026, 031, 058, 060 |
| Recommendation | recommendation skill → router → decision | 002, 016, 017, 027, 048 |
| Reporting | report assembly | 032, 034, 057, 059 |

Process-to-template assignment for all 60 is produced in Phase 0 and maintained in the status table.

---

## 7. Tracking (honest status)

Per process, one of: **Catalogued** → **Configured** (executable configuration exists) → **Executed** (ran end to end
once) → **Validated** (positive/negative/exception scenarios pass) → **Demo-ready** (reachable through the UI by the
right persona). Simulated integrations are labelled *simulated* everywhere they surface. Metrics from brief §20 are
recorded per phase; lighthouse effort is tracked separately from template effort.

Repository homes (P0-verify and adjust):
- plan, assessment, gap register, status, metrics: `docs/plans/university-tenant/` (this folder);
- generic components: the components repo (`AirawatOS/components`);
- tenant package (solution + contributions + synthetic data): components repo, `solutions/university-demo/`;
- staging changes: platform-spec `operator/legacy-staging/` with a `PORT-QUEUE.md` row each.

---

## 8. Known platform issues that will affect this work (from 2026-11-29 → 12-02)

- Scheduler: the "already running" lock is per component **across organisations**; run history keeps only ~200 runs
  (~1 h). Both matter once 60 processes schedule shared components.
- Long full-history reads (the air advisory read 3.95M cells, ~20 min) — process components must query narrowly.
- Hosted model capacity ("GPU at capacity" on 2026-12-01) — evaluation runs need a reliable model choice.
- App-host restarts sign every user out (sessions in memory) — plan demo windows around deploys.
- Knowledge app does not show ingest failures; `doc-ingest` egress only allows `mohua.gov.in` (synthetic docs are
  uploads, so this does not block us).
- Remaining `_developer_token` (passwordless `devrick`) uses in the app host need a proper service identity.

---

## 9. Decisions needed from the owner before Phase 1

1. **Where:** the `university` tenant on staging (`airos`) alongside the other demo tenants — recommended — or a
   separate stack?
2. **Environment:** `production` tenant (realistic: Marketplace installs, real approvals) with building done in the
   AirawatDeveloper sandbox — recommended — or a `development` tenant?
3. **Arabic:** do the generic `ar` + RTL enhancement now (scoped to Home + Lighthouse 1), or defer to Phase 7?
4. **Pace and checkpoint:** accept ~45 working days, with an owner review after Phase 0 and after each lighthouse?
5. **Model:** which model the university tenant uses for assistants and evaluation (hosted Kimi/Gemma vs. an external
   provider), given the capacity issue.
6. **Roles vocabulary:** propose new shared `education.*` roles to the role domain owner, or keep them as university
   organisation roles (ADR-0151) only?
