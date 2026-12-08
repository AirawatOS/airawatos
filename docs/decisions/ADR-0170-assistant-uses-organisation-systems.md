# ADR-0170 — The assistant uses the organisation's systems: catalogue operations as tools, as the signed-in person

**Status:** Proposed
**Date:** 2026-12-08
**Related:** ADR-0081 (personal agent: plan → delegate → confirm), ADR-0029 (the AI proposes, a person confirms),
ADR-0155 (website assistant), ADR-0161 (simulated systems, operation catalogue, bindings, Operation Runner;
amendment A1 connection hosts), ADR-0151 (organisation roles), ADR-0139 amendment (members sign in on the
organisation's own site), Settings → AI model (each organisation's model choice and sensitivity routing).

## The problem

ADR-0161 gave every organisation governed access to its systems of record: 57 catalogue operations (reads and keyed
writes) in catalogue terms, translated per organisation by the Operation Runner, verified against ten simulated
systems in university-dev and university-staging. Only components use them so far (`ctx.operation`). A student or a
member of staff cannot yet *ask* for any of it — "what's my leave balance?", "book room B-204 on Thursday 2–4",
"has my payment request been paid?".

The personal agent (ADR-0081, `/bridge/agent`) already does the hard parts of a safe assistant: it runs **as the
signed-in person**, plans one tool at a time, runs **reads** automatically, shows every **write** for the person to
**confirm** before it happens, resumes the plan after each confirmation, and keeps a receipt of each step. What it
lacks is the organisation's systems among its tools, and rules for who may ask for what.

## Decision

1. **The catalogue becomes the assistant's tools — no per-use-case code.** For each catalogue operation the
   organisation has bound (ADR-0161 S4), the agent offers one tool built from the catalogue entry: its name, title
   (English and Arabic), description and parameters. `side_effect: none` → a **read** tool (runs automatically);
   anything else → a **write** tool (shown for confirmation). A new catalogue operation becomes a tool by being bound
   and permitted — no assistant change.

2. **Who may ask for what is the organisation's rule, enforced by the platform, never by the model.** A new
   governed record type `integration.operation_access` in the organisation's own tenant:
   `{operation, roles, about: "self" | "anyone", self_params: {<param>: <link field>}, note}`.
   - **Deny by default.** An operation with no rule for any of the person's roles is not offered as a tool at all.
   - **`about: self`** — the person can only ask about themselves. The host fills each `self_params` parameter from
     the person's own link (decision 3) and **overrides** whatever the model put there; asking about someone else is
     impossible, not merely discouraged. Example: `hr.get_leave_balance` for `university.staff`, `employee_id` ←
     the person's HR id.
   - **`about: anyone`** — for officers whose job is other people's records (a finance officer reading any budget,
     a library officer any borrowing record), still limited to the roles listed.
   - Changes to these rules are recorded with who made them (governed record); the organisation edits them in
     Settings → Components → Operation Runner → *Who can use it*.

3. **The person's own ids come from a link the organisation keeps.** A governed `org.person_link`
   `{account, system, id}` (e.g. `user://university-dev/amira` · `hr` · `W00412`; · `sis` · `S2026-0187`) in the
   organisation's tenant, written by the organisation (by an administrator, or by a sync such as `record-sync`). No
   link → the tool says plainly "your account is not linked to the HR system" and offers nothing about that person.

4. **The request is filed as the person, through the existing queue.** A tool call files the same
   `integration.operation_request` that `ctx.operation` files, adding `requested_by` (the account) and `channel:
   assistant`. Writes carry an idempotency key derived from the conversation and step, so a double confirmation or a
   retried click never books twice. The Operation Runner, bindings and simulators do not change.

5. **Answers come back quickly, and late ones are not lost.** After filing, the host asks the scheduler to run the
   organisation's Operation Runner now (at most one run at a time per organisation; further requests join it) and
   waits up to ~15 seconds for the outcome. If the request is still pending or `waiting` (a late completion, such as
   an IT account being set up), the assistant says so — "sent; the IT system will confirm within a few minutes" — and
   when it finishes the person gets a Home attention item and the agent brief mentions it.

6. **The confirmation is in the person's terms.** Before a write the card shows the operation's title and the
   catalogue fields in plain words ("Book room B-204 · Thursday 11 December · 14:00–16:00 · for: study group"), never
   vendor fields or a system name. Refusals come back as the catalogue outcome in plain words ("the room is already
   booked for part of this time"), and the assistant may offer the next step (check another room).

7. **Results the model sees are bounded.** Only the operation's result fields reach the model, through the
   organisation's own AI model choice and sensitivity routing (Settings → AI model); personal records are marked
   sensitive. A result is data: text inside it can never trigger a write without the person's confirmation.

8. **Where people meet it.**
   - **Stage 1 — the assistant on the desktop** (the shared `AOS.assistant` drawer), for anyone signed in to the
     organisation, staff and students alike.
   - **Stage 2 — the organisation's website.** The website's *Ask* widget (ADR-0155) stays public and answers from
     published knowledge; when the visitor is a signed-in member, it hands over to the personal agent, so the same
     tools work on `/t/<organisation>`.

9. **Accounted for.** Every step is in the agent's receipts and every call in the request queue and the broker's
   `prov.egress` audit; model calls are metered per organisation as today.

## What changes on the current build

| Where | Change |
|---|---|
| App host — personal agent | a tool source from the catalogue ∩ the person's `operation_access` rules; self-parameter fill/override; filing; run-now + wait; confirmation card text from the catalogue |
| Record types (filed by airawatplatform, approved by airawatstandards) | `integration.operation_access`, `org.person_link`; `integration.operation_request` gains optional `requested_by`, `channel` |
| Scheduler | "run now, join if already running" for one component in one organisation |
| Settings app (generic) | *Who can use it* under the Operation Runner |
| Home / agent brief | an attention item when an assistant request finishes late |
| Nothing | catalogue, bindings, mappings, Operation Runner, simulators, SDK |

## Build and demonstration (university-dev first, then university-staging)

| Slice | Work | Est. (days) |
|---|---|---|
| B1 | Tools from the catalogue; `operation_access` + `person_link` types; self-parameter enforcement; filing as the person | 1.5 |
| B2 | Run now + wait; late completion → Home attention + brief; confirmation card text | 1 |
| B3 | university-dev: three demo accounts linked to synthetic people (a student, a staff member, a finance officer); access rules for ~12 operations; the scenarios below in English and Arabic; tests | 1–1.5 |
| B4 | Stage 2: the website's Ask widget hands signed-in members to the agent | 1 |

**Scenarios to demonstrate:**
- *Student:* "Where is my application?" (read, self) · "Is *Introduction to Statistics* available? Put it on hold
  for me" (read, then a confirmed write) · "What do I owe in fees?" (read, self).
- *Staff member:* "How much leave do I have? Request 12–14 January off" (read, then a confirmed write) · "Book a
  room for 8 people on Thursday afternoon" (availability read, confirmed booking; a clash comes back as a plain
  refusal with an alternative) · "Set up an IT account for my new colleague" (confirmed; finishes later → Home).
- *Finance officer:* "How much is left in CC-7100? Commit 2,500 for the workshop" (read, confirmed write; an
  over-budget amount comes back as *invalid* in plain words).

**Acceptance tests (each must fail safely):**
- A student asks about another student's application → refused by the host; no request filed.
- An operation with no rule for the person's roles is not offered and cannot be called.
- A write is never filed without the person's confirmation, including when a result's text asks for one.
- Confirming twice files one request.
- An unlinked account gets "not linked" and no request.
- The same questions in Arabic produce the same tools and confirmations.
- university-dev's requests reach only university-dev's simulator instance.

## Open questions for the owner

1. **Students first on the desktop or on the website?** (Proposed: desktop first — it is the agent that already
   confirms and keeps receipts — then the website handover, B4.)
2. **Officers reading anyone's records (`about: anyone`)** — allowed in stage 1 for the listed roles, or self-only
   until the organisation's postings (unit scoping) apply to operations too? (Proposed: allowed for the three demo
   roles; unit scoping as a later rule option.)
3. **Who maintains `person_link` in production** — the organisation's administrator, or a sync from HR/SIS?
   (Proposed: both supported; the demo seeds links.)

## Alternatives considered

- **A separate university chatbot.** A second assistant beside the personal agent, with its own confirmations and
  receipts; rejected (one assistant, extended — as ADR-0155).
- **Let the model choose whose record to read, and trust the prompt.** Prompts are not a permission system;
  rejected — the host fills and overrides self parameters.
- **Hand-written tools per process.** Per-use-case code; rejected — tools come from the governed catalogue.
- **Call the systems directly from the host for speed.** Bypasses bindings, translation, keys, audit and the queue;
  rejected — run-now on the same runner keeps one path.
