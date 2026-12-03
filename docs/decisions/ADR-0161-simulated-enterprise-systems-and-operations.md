# ADR-0161 — Simulated enterprise systems and governed operations

**Status:** Accepted (owner, 2026-12-03). S1 done 2026-12-03: `sim-systems` on staging with the Student Information System (airawatos `feat/sim-systems`). S2 done 2026-12-04: `record-sync` 0.1.0 copies the SIS into `education.*` records in university-staging (PQ-210); reads limited by role (G-37 closed, K-ra + patch 123). Next: S3.
**Related:** university gaps G-09, G-10, G-11, G-12 (`docs/plans/university-tenant/03-gap-register.md`); ADR-0108 (verb
naming), data-connectors (`data.read@0.1.0`, warm connectors, `rest-connector`), broker `/v1/fetch` (egress, Vault).

## Context

A university runs about ten enterprise systems (student information, admissions, learning, finance, HR,
procurement, research, documents, facilities/IT, library). AirawatOS must connect to them, not replace them. None is
available for the demonstration, and the platform has only a fixed-row `demo-connector`.

What exists: governed **reads** (`data.read` connectors, warm, through the broker gateway, with paging and an error
map; the config-driven `rest-connector`). What is missing: governed **writes** (only an engine calling `ctx.fetch`
POST, with no contract, no retries, and headers such as `Idempotency-Key` dropped — G-09, G-10), a **catalogue** of
business operations with replaceable adapters (G-12), and **systems to talk to** (G-11).

## Decision

1. **A simulator service outside AirawatOS.** One service, `sim-systems`, hosts every simulated system from a
   **declarative definition** (one file per system): its entities and fields, seed data, the operations it offers
   (HTTP method + path, request/response shapes), state transitions, and a **fault profile** (latency, error rate,
   timeouts, partial pages, duplicate deliveries). Each system keeps its own state (not AirawatOS records). It is
   test infrastructure, labelled *simulated*, deployed only where synthetic data is allowed (development, staging).
   AirawatOS reaches it **only** through connectors and the broker's governed egress — exactly as it would a real
   system — so replacing a simulator with the real system changes a connector's address and credentials, nothing else.

2. **Reads use the existing connector path.** Each system's read operations are served to AirawatOS by a
   `rest-connector` configuration (`data.read`), mapping the system's response to governed `education.*` (and other)
   record types.

3. **Writes get a governed operation interface (G-09, G-10).** A connector declares operations
   (`@connector.op`): request/response schema references, `side_effect` (none / creates / updates / deletes / sends),
   `idempotent`, the idempotency key field, retry policy, and an error-code map. The broker forwards an allow-list of
   headers (`Idempotency-Key`, `Content-Type`) and retries only idempotent or keyed operations.

4. **An operation catalogue (G-12).** `integration.operation` records map business operations (GetStudent,
   CreatePaymentRequest, …) to a canonical verb, request/response types and a binding (connector + operation), scoped
   per organisation, so a process names the business operation and each organisation binds it to its simulator or
   its real system.

## First system: Student Information System (SIS)

| | |
|---|---|
| Entities | student, programme, course, section, enrolment, attendance record, grade, academic standing |
| Read operations | GetStudent, SearchStudents, GetEnrolments, GetAttendance, GetGrades, GetAcademicStanding |
| Write operations | RecordAttendance (idempotent by session + student), RequestGradeChange (keyed), UpdateStudentStatus (keyed) |
| Seed | ~300 synthetic students across the university's faculties (from its organisation units), English + Arabic names, courses and a semester of grades/attendance; includes the 3 synthetic student members |
| Faults (default off) | latency 50–300 ms; configurable error rate, timeouts, partial pages, duplicate events |

## Rollout

| Slice | Work | Est. (days) |
|---|---|---|
| S1 | `sim-systems` service + SIS definition + seed; deployed to staging (own container, own state volume); reachable only via the broker's egress allow-list | 2 |
| S2 | Governed `education.student` / `education.enrolment` / `education.attendance` / `education.grade` types (T-01) + a `rest-connector` configuration reading SIS into them; searchable in the Data app with the university's roles | 1–2 |
| S3 | Operation interface (G-09/G-10) + SIS write operations through it; idempotency and retry tested with the fault profile | 2–3 |
| S4 | Operation catalogue (G-12), per-organisation bindings | 2 |
| S5 | The other nine systems as definitions (configuration, not code) | 3–4 |

## Consequences

- Every lighthouse process can be built and tested against realistic systems with failures, before any real system
  exists; contract tests come for free.
- One new service to operate in development/staging; never in production.
- Write operations become governed (contract, idempotency, retries, audit) for every organisation, not only the
  university.

## Alternatives considered

- **Simulate inside AirawatOS** (records the platform writes to itself, or a fixed-row connector per system). Hides
  the integration problems the simulation exists to expose (latency, failures, idempotency, mapping); rejected.
- **The existing `/sim/` participant servers in the app host.** Built for the network demo's gig platforms; putting
  enterprise simulators inside the platform's own web server mixes test infrastructure into production code; rejected.
- **Ten hand-written mock servers.** Ten codebases to maintain; the declarative definition makes each system
  configuration; rejected.
