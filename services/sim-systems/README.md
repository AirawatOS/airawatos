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

Tests: `python3 test_sim_systems.py`.

## Seed primitives

`seq`, `choice`, `weighted`, `int`, `float`, `date_in`, `parent`, `field`, `ref` (a row of another entity, optionally
matched to the parent), `classify` (bands), `pct_of`, and `person` (aligned English/Arabic names by gender). Steps run
in order; `for_each` + `per`/`count` generate child rows.
