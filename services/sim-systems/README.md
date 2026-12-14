# sim-systems — simulated enterprise systems (ADR-0161)

Realistic stand-ins for an organisation's enterprise systems (student information, finance, HR, …) for development and
staging. **Synthetic data only — never deploy where real personal data is allowed.**

- One service; each system is a **definition file** in `systems/` (entities, operations, seed recipe, state
  transitions, fault profile). No per-system code.
- AirawatOS reaches a simulator **only** through connectors and the broker's governed egress, exactly like a real
  system — replacing it with the real system changes a connector's address and credentials.
- Real-system behaviour: API key (`SIM_KEY_<SYSTEM>`), paging (`?limit=&cursor=`), `Idempotency-Key` on writes,
  checked state transitions, injected faults (latency, 503 errors, timeouts, partial pages, duplicates).

| Endpoint | |
|---|---|
| `GET /healthz`, `GET /` | health, list of systems |
| `GET /<system>` | the system's contract (entities with counts, operations, fault profile) |
| `<method> /<system>/<path>` | the system's operations |
| `POST /_admin/<system>/faults`, `/reset` | change the fault profile; reseed (admin key) |
| header `X-Sim-Fault: error\|timeout\|partial\|duplicate\|none` | force a fault on one request (testing) |

Systems: **sis** — Student Information System (300 students, programmes, courses, sections, enrolments, attendance,
grades, standing; writes: RecordAttendance, RequestGradeChange, UpdateStudentStatus).

S5 (2026-12-06): **admissions, lms, finance, hrms, procurement, research, dms, facilities, library** — each in its own
vendor format (`"format"`: list envelope + paging style, single-record envelope, error body + statuses), with business
rules (`"checks"`, `"lookups"`), effects on other rows (`"effects"`), writes that finish later (`"completes_later"`: 202,
then done or failed — `SIM_LATER_SCALE` scales the delay, `POST /_admin/<s>/settle` finishes them now), a read-only key
(`SIM_KEY_<S>_READONLY`: writes 403) and `X-Sim-Fault: forbidden | later-fail`. One synthetic population: a step may
seed from another system's seeded rows (`"for_each": "sis:student"`, `ref.system`), so students, staff, purchase orders
and invoices line up across systems. Tests: `test_sim_systems_s5.py`; every operation end to end through the
Operation Runner: components `drivers/operation-runner/test_conformance_s5.py`.

Property Tax C3 (2026-12-14): **mseva** — a city's property-tax system of record (Punjab mSeva style). The city
files an assessment application for a property it has issued a notice for (`POST /pt/applications`, natural key
tenantCode + noticeNo); 60% are ASSESSED, 40% LAPSE; an assessed application creates the mSeva property and a demand;
70% of demands are PAID (receipt, channel), 30% fall OVERDUE. Engine additions it uses (generic): `"on_done"` effects on
a write that finishes later (as `"on_fail"`), the `"create"` effect (a new row with a system-assigned key, optionally
finishing later itself via `"later": "<operation name>"`), and the `concat` / `choice` operands. Tests:
`test_sim_mseva.py`.

Tests: `python3 test_sim_systems.py`.

## Seed primitives

`seq`, `choice`, `weighted`, `int`, `float`, `date_in` (optional output format, e.g. `%d/%m/%Y`, `%s`), `parent`, `field`,
`ref` (a row of another entity — or another system's — optionally matched), `classify` (bands), `pct_of`, `mul`, `add`,
`template`, `map`, `add_time`, and `person` (aligned English/Arabic names by gender). Steps may filter parents (`where`,
`where_in`, `sample`) and total children into a parent (`aggregate`). Steps run
in order; `for_each` + `per`/`count` generate child rows.
