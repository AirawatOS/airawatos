# ADR-0161 — Simulated enterprise systems and governed operations

**Status:** Accepted (owner, 2026-12-03). S1 done 2026-12-03: `sim-systems` on staging with the Student Information System (airawatos `feat/sim-systems`). S2 done 2026-12-04: `record-sync` 0.1.0 copies the SIS into `education.*` records in university-staging (PQ-210); reads limited by role (G-37 closed, K-ra + patch 123). S3 done 2026-12-04: broker K-op + secrets S-op, `integration.operation_request`, `operation-runner` 0.1.0; verified in university-staging (PQ-213, PQ-214). S4 done 2026-12-04: catalogue + bindings + runner 0.2.0, kernel K-ib/K-ib2, verified (PQ-215, PQ-216); change 1 (catalogue owned by the domain owner, network-governed) pending. S5 design approved 2026-12-06 (below): Operation Runner 0.3.0 translation first, then the nine systems; change 1 is a separate decision. **Amendment A1 (organisation-chosen connection hosts) proposed 2026-12-08.**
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

## S3 design (approved by the owner 2026-12-04; built and verified)

**What the code showed.** The broker's egress (`/v1/fetch` → secrets service) builds the outbound request itself:
only User-Agent, Content-Type and the injected key are sent, so a component's `Idempotency-Key` never reaches the
system (G-10); only rate-limit response headers come back, so `Idempotent-Replayed` / `ETag` / `Location` are lost.
A component's declared capabilities travel manifest → certificate → store listing → install as a fixed set of
fields (egress, secrets, config, scopes); a new `operations:` declaration would need certification, network store
and kernel install changes together — that belongs with the catalogue (S4), not here.

**S3 decision (smallest change that makes writes governed and retry-safe):**

1. **Broker header allow-list (kernel `/v1/fetch` + secrets `/fetch`).** A component may pass `headers`; only
   `Idempotency-Key`, `If-Match` and `Content-Type` are forwarded (anything else refused). Responses also return
   `idempotent-replayed`, `etag`, `location`. **Rule enforced at the broker:** a write method (POST/PUT/PATCH/
   DELETE) to a host the component declares with `writes: true` in its egress must carry an `Idempotency-Key` —
   otherwise 428, audited. The audit record (`prov.egress`) gains the method and whether a key was sent (never the
   key's value). GET behaviour is unchanged.
2. **A governed request queue.** New type `integration.operation_request` — {system, operation, params, body,
   idempotency_key (= the request id), status: pending → sent → done | failed | rejected, attempts, last_error,
   response, requested_by, requested_at}. Apps, services and workflows ask for a write by creating a request; they
   never call the system directly. Access to the type follows G-37 rules (K-ra).
3. **An `operation-runner` driver** (generic; the SIS's operations as built-in configuration like record-sync's
   mappings, or MAPPING_JSON): each operation states method + path template, side effect, whether it is idempotent,
   the retry policy and an error map (409 → rejected "not allowed in the current state", 422 → rejected "invalid
   request", 428 → failed "missing key", 503/504/timeout → retry). On its schedule it sends pending requests with
   the request id as the `Idempotency-Key`; it retries only keyed or idempotent operations, up to the policy, and a
   retry after a timeout cannot apply the change twice (the system replays the first answer). After a successful
   write it records the system's response on the request; the next record-sync picks up the changed record.
4. **Tests against the simulator's fault profile:** forced 503 and timeout → retried and applied exactly once
   (`Idempotent-Replayed` seen); 409 (suspended → graduated) → rejected with the reason; missing key → refused by
   the broker; duplicate attendance mark → one mark.

**Out of S3:** per-organisation bindings and the operation catalogue (S4); an approval step before a write (a
service workflow creating the request, per the platform's workflow → case → Task Inbox pattern) is the first
process to use this, not part of the mechanism.

## S4 design (approved by the owner 2026-12-04; built and verified)

**What the code showed.** The network's governed interfaces are a fixed set of canonical plane verbs (ADR-0108:
`lifecycle.request`, `lifecycle.update`, `registry.write`, …); a domain action such as "record attendance" is not
a new verb. Interface *bindings* are one endpoint per deployment, not per organisation. So the catalogue is a
layer of business operations defined in terms of those verbs, with each organisation's own bindings.

1. **The catalogue (shared, standards-body managed).** Governed type `integration.operation`; records under the
   platform steward (`ds:airawat:integration/operation/<name>`), readable by every organisation. Each names one
   business operation — e.g. `education.record_attendance` — and states: the canonical verb it is
   (`registry.write`), the record type it acts on, what it changes, the request fields (required / optional), and a
   plain description. First five: `education.record_attendance`, `education.request_grade_change`,
   `education.update_student_status` (writes) and `education.get_student`, `education.list_enrolments` (reads,
   satisfied today by record-sync's `education.*` records).
2. **Each organisation's bindings.** Governed type `integration.binding`, one per operation the organisation
   offers: {operation, system, component (e.g. operation-runner), system_operation (e.g. RecordAttendance),
   status}. Managed like access rules: written in development, carried to staging/production by the
   configuration package; the kernel refuses anyone else (one more type on the K-ra write gate — a kernel change).
   Pointing an operation at the real system later = changing its binding (+ that system's key), nothing in any
   process.
3. **Operation Runner 0.2.0.** A request may name a catalogue operation only (`education.record_attendance`, no
   system); the runner finds the organisation's active binding for it, checks the request against the catalogue's
   required fields (rejected with the missing field otherwise), and sends it with the bound system operation.
   Requests naming a system operation directly (S3 style) keep working. No binding → rejected "this organisation
   has not connected this operation to a system".
4. **The university's bindings** (package 0.7.0): the three write operations → `sis` via operation-runner.

**Out of S4:** reads by operation (record-sync stays per system; the catalogue documents which type answers
which read), the other nine systems (S5).

### Rule: network exchanges and the operation catalogue (owner decision 2026-12-04)

The network (ADR-0138…0150) and the operation catalogue serve different purposes and are not substitutes:

- **The network** carries exchanges **between organisations** — listings, requests, responses, offers — between
  participants that hold identities, participation credentials and keys, under network roles and rules, with signed
  receipts and consent.
- **The catalogue + bindings** connect **one organisation to its own systems of record** (an SIS, a finance
  system): those systems are not participants (an API and a key, no identity, nothing to sign) and no second party
  is involved.

**Rule 2.** One vocabulary serves both. Any network request type that an organisation must fulfil from one of its
own systems **names the catalogue operation it needs** (e.g. a "verify enrolment" request from a scholarship body
→ `education.list_enrolments`); the receiving organisation's **bindings** decide which system answers it, and the
answer goes back through the network as usual (custodian, receipts). Processes therefore never name a system,
whether the request came from inside the organisation or across the network. Built with the first such exchange;
every new network request type that needs a back-office system is reviewed against this rule.

**Change 1 (agreed, refined 2026-12-04).** Three layers, three owners:

| Layer | What it says | Owned by | Example |
|---|---|---|---|
| **Shared operation** | what a business action *means*: its fields and rules | the **domain owner** (the standards body while the domain has none) | `education.record_attendance`: student, class session, date, present/absent |
| **Organisation-only operation** | an action only this organisation has | the **organisation**, in its own namespace; never usable in a network message | an internal step specific to Demo University |
| **Binding + translation** | which of *its* systems does it, and how to say it in that system's format | the **organisation** (configuration, carried by its package) | → Banner SIS `PostAttendance`; `student_id → StudentNo`, `true → "P"` |

A shared operation needs an owner because others build against it once — apps and components used by many
organisations, and other organisations' network messages (rule 2). Binding and translation never involve the
domain owner. Organisation-only operations exist so that an internal, one-organisation action does not need anyone
else's approval.

**Translation (gap found 2026-12-04).** Operation Runner 0.2.0 sends a request's fields to the system unchanged;
this works only because the simulated SIS uses the catalogue's field names. A real system with a different API needs
a **request/response translation per system operation** in the organisation's mapping (field renames, value and date
formats, nesting, codes — like record-sync's read mapping). Planned as Operation Runner 0.3.0, the first part of S5;
the nine further simulated systems will deliberately use different formats to prove it.

## S5 design (approved by the owner 2026-12-06)

**Principle (owner, 2026-12-06): a simulated system must be replaceable by the real one with minimal code changes —
in practice none above one generic component.**

```
process / app / component ──names──▶ catalogue operation        (never a system, never a system's format)
                                     organisation's binding + translation   (configuration, per organisation)
                                     Operation Runner                        (one generic component)
                                     broker egress + Vault key ──▶ simulated system ⇄ real system
```

1. **Only catalogue operations above the runner.** Processes, apps and components name catalogue operations and use
   catalogue field names; none names a system, an address, a vendor field or a vendor code.
2. **Operation Runner 0.3.0 — translation in the binding (first part of S5).** Each binding carries, as
   configuration: the system operation (method + path template); **request mapping** (renames, value codes, date and
   number formats, nesting, constants); **response mapping** (envelope, paging, renames back); **error mapping** from
   the system's statuses/bodies to five catalogue outcomes — `invalid`, `not_permitted`, `not_found`, `conflict`,
   `retry_later` (only `retry_later` is retried); **late completion** — for a system that accepts now and finishes
   later (202 + a status resource): the status operation to poll, the field, the values meaning done / failed, the
   interval and limit. Reads go through the runner too (operation-only: data stays in its system of record).
3. **The simulators behave like different vendors on purpose.** Each of the nine uses its own field names, codes,
   date formats, response envelope, paging style and error body — none uses the catalogue's names — so every binding
   proves the translation. (The SIS keeps the catalogue's names; it is the control case.)
4. **Simulator-only features stay invisible.** Fault injection (`X-Sim-Fault`, fault profiles), reset and the admin
   key are used only by tests; no platform component calls them.
5. **One conformance suite per operation, any system.** Each catalogue operation has test cases (a valid request, an
   invalid one, a refused one, a repeat with the same key, a late completion where it applies); running them through
   an organisation's binding proves that binding — against the simulator today and against the real system's
   binding when it arrives.

**Replacing a simulator** = a new binding + translation, the real host on the egress allow-list, its key in Vault.
No process, app, component or runner change. Code is needed only for a system that does not speak HTTP/JSON (SOAP,
files, SFTP) — one adapter component behind the same binding.

**The nine systems** (brief §7; operations marked + added where a lighthouse needs them):

| System | Holds | Reads | Writes (keyed) | For |
|---|---|---|---|---|
| Admissions & CRM | applicants, applications, enquiries, offers | GetApplication, SearchApplications, +GetEnquiry | UpdateApplicationStatus, CreateAdmissionOffer, +LogEnquiry | UNI-008 |
| Learning Management | courses (SIS ids), activities, assessments, submissions | GetCourse, GetLearningActivity, GetAssessmentResults, +ListSubmissions | +RecordAssessmentResult | at-risk, integrity |
| Finance & ERP | cost centres, budgets + commitments, fee accounts, supplier invoices, payments | GetBudget, CheckBudgetAvailability, GetInvoice, GetPaymentStatus, +GetFeeAccount | CreatePaymentRequest, +CommitBudget, +RecordFeePayment | L4, L5, UNI-008 |
| HRMS | employees, positions, leave, candidates, payroll entries | GetEmployee, GetLeaveBalance, GetCandidate, +SearchEmployees | CreateEmployeeRecord, +RequestLeave, +AddToPayroll | L6 |
| Procurement | suppliers, requisitions, purchase orders + lines, goods receipts, tenders | GetSupplier, GetPurchaseOrder, GetGoodsReceipt, +ListOpenPurchaseOrders | CreatePurchaseRequisition, +RecordGoodsReceipt | L4 |
| Research | grants, projects, publications, ethics applications | GetGrant, GetResearchProject, GetPublicationRecords, +GetEthicsApplication | CreateGrantApplication, +SubmitEthicsApplication | research |
| Document Management | official files + metadata (contracts, evidence, invoice PDFs) | SearchDocuments, GetDocument, GetDocumentMetadata | +StoreDocument | L2, L5 |
| Facilities & IT | rooms, assets, maintenance tickets, inventory, IT accounts + service requests | GetAsset, CheckRoomAvailability, +GetTicket | CreateMaintenanceRequest, CreateITServiceRequest, +ProvisionITAccount, +BookRoom | L6, grievances |
| Library | catalogue, holdings, loans, fines | SearchCatalogue, GetResourceAvailability, GetBorrowingRecord | +PlaceHold | assistant, clearance |

**Rules the systems enforce** (declared in the definition, so processes meet realistic refusals): Finance refuses a
payment request above the remaining budget and, above a set limit, without an approval reference; Procurement refuses
a goods receipt against a closed order; HRMS refuses leave beyond the balance; Facilities refuses a clashing room
booking; every system refuses a read-only client's writes (authorisation failure).

**Owner decisions (2026-12-06):**
- **Document Management is simulated** as a separate external store; the Knowledge library stays the governed index
  and may import from it.
- **Operation-only**: the nine are called through the catalogue when a process needs them; nothing is copied into
  platform records unless a process must search it (record-sync stays the SIS's).
- **Late completion**: some writes (e.g. ProvisionITAccount) answer *pending* and finish — or fail — after a
  configurable delay, so onboarding (L6) exercises waiting, retry and compensation.

**One synthetic population (T-04)**, reproducible from one seed: the SIS's students recur in Admissions, Finance fee
accounts, the LMS and the Library; HRMS staff recur in Finance cost centres and Research; supplier invoices match
purchase orders and goods receipts, with deliberate mismatches; amounts in the organisation's currency.

**Engine additions (generic, declared per system):** write checks, write effects on other rows, late completion,
a read-only client key, per-system response envelope / error body / paging style, and seeding from another system's
data. No per-system code.

**Catalogue entries** for the nine go where S4's are; moving the catalogue under the domain owner (change 1) is a
separate decision and S5 does not depend on it.

**Where each piece lives (built 2026-12-06).** One source — components `drivers/operation-runner/mappings/build_simulated.py`
— writes three files that cannot drift apart:

| Piece | Says | Lives in | Per environment? |
|---|---|---|---|
| catalogue (57 operations) | what an operation means, in catalogue field names | platform manifest `platform-adr0161-s5.json` (steward) | no |
| bindings | which system name performs it | the organisation's configuration package (university 0.12.0) | no |
| mapping (`MAPPING_JSON`) | how to reach and talk to that system | Settings → Components, per environment — never packaged (ADR-0158 rule 3) | **yes** |

So staging and development point the system names at the simulators, and production points the **same names** at the
real systems: no process, binding, catalogue or runner change. `test_conformance_s5.py` proves a mapping — every
operation, every outcome, late completion, every paging style; mutation-checked (a leaked vendor field, unconverted
units, refusals treated as temporary, missing late completion, wrong paging are each caught).

**Finding (2026-12-06) — egress hosts are fixed at certification.** A run's allowed hosts come only from the
component's certified manifest (`egress`, kernel `_egress_policy`). Pointing the runner at a real system's host today
therefore needs a new runner version (publish + certify) — no process change, but a release. To make it a configuration
step, an organisation's administrator would declare extra hosts for a connector-type component in its install,
recorded and audited, with the run token carrying them to the broker. That changes the run path (scheduler, run token,
broker) and needs the owner's decision; not built.

## Amendment A1 — the organisation chooses where a connector connects (Proposed, 2026-12-08)

**Owner direction (2026-12-08):** an organisation must not wait for a component release to connect one of its own
systems. Which systems an organisation connects to is that organisation's configuration, set in each of its
environments — not something a generic component carries.

**Today (read from the code).** The broker (`/v1/fetch`) allows a run only the hosts in its run token's `egress`,
and the run token's `egress` comes only from the component's certificate (`_egress_policy`). The Operation Runner's
certificate names `sim-systems`, so connecting the university's real ERP needs a new runner version, published and
certified, and every organisation's copy updated — and the generic runner would collect every organisation's private
hosts.

**Two gaps found while reading it (they exist today, for certified hosts too):**
- **Redirects are followed to any host.** The secrets service calls the system with `urllib.request.urlopen`, which
  follows a 30x to whatever address the answer names, carrying the injected key with it. An allowed host that answers
  with a redirect can send the call — and the key — somewhere that was never allowed, including inside the platform.
- **Internal addresses are not refused.** Nothing stops an allowed name from resolving to a platform-internal or
  private address (the kernel, Vault, the database, the cloud metadata address).

Organisation-chosen hosts make both matter more, so the guards below are part of this amendment.

### Decision

1. **The component opts in, once, at certification.** A connector-type component declares
   `egress: organisation` (instead of, or as well as, fixed hosts). The certifier reviews that the component sends
   data only to the configured systems (as the runner does: only to a mapping's `source_url`). Every other component
   keeps fixed hosts; nothing changes for it.
2. **The organisation lists the hosts, per environment.** A new governed record type
   `integration.connection_host` in the organisation's own tenant: `{component, host, scheme (https), port, writes
   (true/false), rate_per_min, reason, status: proposed → active | refused → retired}`. It is the organisation's
   configuration, like the mapping: it is never part of a package and is not promoted between environments — each
   environment lists its own (development and staging → the simulators, production → the real systems).
3. **Who may change it.**
   - Development and staging: an organisation administrator adds or retires a host directly (recorded: who, when).
   - **Production:** adding a host or raising `writes`/`rate_per_min` files a request that **another** organisation
     administrator approves — through the existing service workflow → case → Task Inbox, not a new page. Retiring a
     host takes effect at once (removing access is never held for approval).
4. **The run gets the union, and only for opted-in components.** When a run token is minted (scheduler, Run now,
   sandbox), the kernel adds this environment's `active` hosts for that component to the run's `egress` — only if
   the certificate says `egress: organisation`. The broker check itself is unchanged: host in the run's list, rate
   limit, `Idempotency-Key` for declared write hosts, key injected from Vault, every call audited.
5. **Audit says why a host was allowed.** `prov.egress` gains `allowed_by`: `certificate` or
   `organisation:<connection_host id>@<version>`.
6. **Guards, for every brokered call (certified hosts included):**
   - `https` only for organisation hosts; port 443 unless the record names another.
   - The name is resolved once per call and refused if any address is loopback, private (10/8, 172.16/12,
     192.168/16, fc00::/7), link-local (169.254/16, fe80::/10, which includes the cloud metadata address) or a
     platform service name; the call is made to the checked address.
   - **Redirects are not followed.** A 30x is returned to the component as the answer; the key is never sent to the
     address it names.
   - A small operator-run list of **platform test hosts** (today: `sim-systems`) may be listed by organisations in
     **development and staging only**; those are the only hosts allowed over plain `http` or on internal addresses.
7. **Taking a host away.** Retiring a host removes it from the next run token. A run already in progress keeps its
   allowance until it ends (runs are short; suspending the component stops it immediately, as today).

**What does not change:** the catalogue, bindings, mappings, keys (stored by name, injected by the broker), the
runner's code, and any component that does not opt in.

**Connecting a real system then becomes three organisation steps, in its own environment:** list the host
(approved by a second administrator in production), store the key, point the mapping at it. No component release.

### Rollout

| Slice | Work | Where first |
|---|---|---|
| A1.1 | Guards for all brokered calls: no redirects, internal-address refusal, platform test-host list (fixes the two gaps for today's certified hosts too) | staging, all tenants |
| A1.2 | `integration.connection_host` type (filed by airawatplatform, approved by airawatstandards); run-token union for `egress: organisation`; `allowed_by` in the audit; Operation Runner 0.4.0 opting in | university-dev, then university-staging |
| A1.3 | Settings → Components → *Connections* (list, add, retire, with the reason) in the generic Settings app | university-dev |
| A1.4 | Production approval through a case in the Task Inbox | university (production) when it exists |

**Tests:** a host not listed → 403, audited; a listed host → allowed, `allowed_by` names the record; a component
without the opt-in ignores organisation hosts; a redirect to another host → returned, not followed, key not sent; an
allowed name resolving to an internal address → refused; `sim-systems` listed in a production tenant → refused;
a retired host → refused from the next run; another organisation's hosts never reach this organisation's runs.

### Open questions for the owner

1. Should development and staging also need a second administrator's approval? (Proposed: no — they hold no real
   data and point at simulators.)
2. Should the platform (airawatstandards) be able to block a host for every organisation? (Proposed: only the
   platform test-host list and the internal-address rules; no central approval of each organisation's systems.)

## Rollout

| Slice | Work | Est. (days) |
|---|---|---|
| S1 | `sim-systems` service + SIS definition + seed; deployed to staging (own container, own state volume); reachable only via the broker's egress allow-list | 2 |
| S2 | Governed `education.student` / `education.enrolment` / `education.attendance` / `education.grade` types (T-01) + a `rest-connector` configuration reading SIS into them; searchable in the Data app with the university's roles | 1–2 |
| S3 | Operation interface (G-09/G-10) + SIS write operations through it; idempotency and retry tested with the fault profile | 2–3 |
| S4 | Operation catalogue (G-12), per-organisation bindings | 2 |
| S5 | Operation Runner 0.3.0 (translation, error mapping, late completion); the other nine systems as definitions in their own vendor formats (configuration, not code); shared synthetic population; conformance suite per operation | 4–5 |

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
