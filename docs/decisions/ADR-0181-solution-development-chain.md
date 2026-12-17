# ADR-0181 — From what you want to a running solution: requirements → specification → build → test → release

**Status:** Accepted (owner, 2026-12-15: "accept"; decisions below). Build: C1 first.
**Date:** 2026-12-15
**Related:**
- ADR-0109: service specifications (spec-author → spec-compile → `platform.service_spec`).
- ADR-0113: Studio projects and teams.
- ADR-0139: services belong to their organisation.
- ADR-0150: components as federated listings, and certification.
- ADR-0151: organisation roles and *acts as*.
- ADR-0163: each organisation keeps and upgrades its own installed copies.
- ADR-0164: specifications and pipelines.
- ADR-0178: self-service data onboarding.
- ADR-0179: mobile-ready apps.
- ADR-0180: the voice and proactive assistant.

The Property Tax solution (platform-spec PQ-412 … PQ-480) is the worked example.

## The problem

Between 10 and 15 December 2026 we built the Property Tax solution for three Punjab cities and the state department. It finds untaxed properties, sends inspectors with phones, issues notices, files them with the city's tax system (simulated mSeva), shows coverage by ward, zone and city, and lets the state compare the cities.

It needed:
- **sources:** survey and register files, and an outside API;
- **about 12 record types,** plus a shared code list;
- **two engines;**
- **two workflows,** with photo and location steps;
- **roles and mappings;**
- **two custom apps** and the generic Task Inbox;
- **dashboards and map layers;**
- **per-city settings;**
- **sharing across organisations;**
- **a release to four organisations.**

It took:
- **70 ops-log entries;**
- **13 hand-run setup scripts;**
- **16 changes to the platform;**
- **at least 14 publish → approve → install rounds;**
- **about a dozen defects found only on staging.**

**None of it went through Studio.**

What Studio offers today (read from the live code, 2026-12-15):
- **The Solution Expert** (authoring-engine `solution-expert`) proposes 3–6 actions of three kinds: reuse a Marketplace component, request a record type, or scaffold a driver, engine or skill. It cannot propose apps, workflows, roles, dashboards, assistant tools, sharing or a solution.
- **A generator** writes one component's `meta.yaml` and `run.py` in a single model call, cut off at about 60 seconds.
- **Spec authoring** (spec-author / spec-compile / spec-govern) exists for declarative services (ADR-0109).
- **No workflow editor:** workflows ship only as JSON files inside a solution.
- **No fixtures, simulators or end-to-end tests.**
- **Release** is per component. There is no view of each organisation's upgrades.
- **Git is push-only,** so the monorepo and Studio drift apart.
- **Two apps are both called "Studio":** Studio, for developers, with the Solution Expert; and Service Studio, for organisation administrators, with the Service Expert.

Studio helps with the smallest pieces. The work lies between them: knowing what is wanted, turning it into AirawatOS concepts, keeping code, configuration and tests consistent with it, and releasing it.

## Decision

A solution is developed as a **chain of five governed artifacts**. Each is produced and kept up to date by one **agent**, and approved by a person at the gates.

**Questions go up the chain** (to the person, through their Task Inbox). **Changes go down it** (as differences, never wholesale regeneration).

| Stage | Agent | Artifact (a versioned record) | Approved by |
|---|---|---|---|
| 1 | **Requirements agent:** talks with the person, in their language (ADR-0180 voice included) | `solution.requirements`: goals; users and their roles; what happens (stories); information needed and produced; reports and dashboards; rules and limits; per-organisation differences; acceptance criteria in plain words | The person who asked (the project's business owner) |
| 2 | **Specs agent:** knows AirawatOS concepts (the Solution Expert, extended) | `solution.spec` (the blueprint): sources; record types and code lists; processing (engines and triggers); workflows (states, steps, fields, who acts, routing, withdrawal); roles and *acts as*; screens and dashboards; settings per organisation; sharing; assistant help. Each item names the requirement(s) it serves | **The owner** (decision 2), plus domain owners for new or changed record types |
| 3 | **Build agent** | `solution.build`: the component sources, workflow declarations, screen and settings configuration, and record-type manifests. Each file names the spec item(s) it realises | Code review where the organisation wants one |
| 4 | **Test agent** | `solution.tests`: acceptance tests from the requirements; conformance tests from the spec; sample data; simulators for outside systems. Runs them in a sandbox organisation | Results gate stage 5 |
| 5 | **Release agent** | `solution.release`: versions of what changed; publish; one steward approval batch; each organisation's installed vs available, with **Upgrade** | The steward, then each organisation |

### Rules that make the chain work

1. **Everything is a record:** versioned, with who changed what and why. Not chat transcripts.
   - The conversation is kept, but **the artifact is the truth**.
   - Each artifact shows its version, its status (draft / proposed / approved) and what it was derived from.
2. **Traceability:** test → requirement, code → spec item, spec item → requirement. Studio can then answer two questions:
   - "Why does this exist?"
   - "What does changing this requirement touch?"
3. **Questions go up, through the Task Inbox:**
   - An agent answers from the artifact above it when it can.
   - When something is missing or ambiguous, it raises a `solution.question` that names the options it is choosing between and what is blocked. It goes to the agent above, and finally to the person as a Task Inbox task (the platform's own mechanism, never a side channel).
   - The answer updates the artifact it belongs to (usually the requirements), and the change flows down.
4. **Changes go down, as differences:**
   - A change to the requirements produces a **proposed** change to the spec, listing what it affects. Once approved, it produces changes to only the affected files, then to only the affected tests.
   - Each step is reviewable before the next.
   - Nothing is regenerated from scratch unless a person asks.
5. **People approve at the gates:** requirements (the business owner), specification (the owner), release (the steward and each organisation). Agents never pass a gate on their own.
6. **Generate first, write code last.**
   - **Fixed generators** turn spec items into their configuration, and the same spec always gives the same result: record-type manifests; workflow declarations (`platform.lifecycle`, run by the existing lifecycle engine); screens from a screen kit (list, detail, form, map, board, progress, comparison — mobile-ready per ADR-0179); settings screens; assistant tools from record types and workflow steps; and source connectors from templates (file import per ADR-0178; outside APIs on the mSeva Sync pattern, with a matching simulator).
   - **The language model writes code only for logic that is truly custom** (e.g. the gap-scoring rule), with its tests.
7. **Each agent is an agent skill** (Agent Studio), with its own tools and one job.
   - Agents share the artifacts, not one long conversation, so each stays small and can be improved or replaced on its own.
   - Each runs on a change, not continuously.
8. **Explain back:** the specs agent always explains the spec in plain language for approval. The person never has to read the blueprint's internals to approve it.
9. **Property Tax is the reference:**
   - its requirements and spec are written first;
   - every agent is tested by reproducing it in a fresh organisation.

## Naming (C1, 2026-12-15)

The network has a `studio` domain, which owns `studio.project`, and no `solution` domain. So the artifacts are
`studio.requirements`, `studio.question`, `studio.spec`, `studio.build`, `studio.tests` and `studio.release`, in the
existing domain. The `solution.*` names above describe the same records.

## What already exists and is reused

- **ADR-0109 spec authoring:** spec-author, spec-compile (which checks verbs against the governed set) and spec-govern. These are the base of the specs agent.
- **The Solution Expert and generator** (authoring-engine) are extended to cover the whole spec, and to code only custom logic.
- **Run-time pieces the generated configuration uses:** the lifecycle engine, Task Inbox and workflow steps with photo and location fields; governed record types and domain owners; organisation roles and *acts as*; Data Import; the simulated-systems service; Marketplace certification and publish.
- **Studio projects and teams** (ADR-0113) become the home of the five artifacts.

## What does not change

- **Governance:** record types are still approved by their domain owners, components are still certified, and organisations still install and upgrade their own copies (ADR-0163).
- **Agents' authority:** agents act within the developer's own rights. They never approve, publish or install by themselves.
- **Running solutions:** existing solutions keep working. The chain is how new and changed solutions are made.

## Build

Requirements first (owner decision 1).

| Slice | Work | Est. (days) |
|---|---|---|
| C1 | `solution.requirements` record type; the **requirements agent** (conversation → structured requirements, explained back; voice per ADR-0180); a Requirements tab in the Studio project; approval by the business owner; **Property Tax's requirements written as the reference** | 4–5 |
| C2 | `solution.question` record type; questions as Task Inbox tasks; answers update the requirements with version history | 2 |
| C3 | `solution.spec` record type (the blueprint format); the **specs agent** (extends ADR-0109 + the Solution Expert to the whole spec, with links to requirements); plain-language explanation; **approval by the owner**; Property Tax's spec as the reference | 6–7 |
| C4 | Change propagation for requirements → spec: a proposed spec difference with its impact list | 3 |
| C5 | **Build agent** with fixed generators: manifests, workflow declarations, the screen kit's first five screens, settings screens, assistant tools; links to spec items; code only for custom logic | 10–12 |
| C6 | **Test agent:** acceptance tests from requirements, conformance tests from spec, sample data, simulators, a scenario runner, build checks (closed-type fields, workflow references, phone layout) | 7–8 |
| C7 | **Release agent:** release the solution (versions, publish, one approval batch) and each organisation's installed vs available with Upgrade | 5–6 |
| C8 | Studio and Service Studio as one place with two modes; git import and sync (open question 2) | 5–6 |

**Acceptance for the whole:** rebuild Property Tax from its requirements in a fresh organisation, compared with 10–15 December. Target: about a day of people's time, no hand-run scripts, and one release.

## C5 design: the build agent (2026-12-17)

The owner asked for C5 ("start with B"). C4 already works end to end: on 2026-12-17 Tax Gap Finder's specification
moved from v1 to v2 for requirements v6, with 19 changes applied. Those 19 changes are C5's first real input.

**What "build" means here.** Each change in an approved specification becomes **build tasks** of three kinds:

| Kind | Produced by | Reviewed by | Example (spec v2) |
|---|---|---|---|
| **Configuration** | a fixed **generator** in code, so the same spec gives the same output byte for byte | the owner, as a list of records | SC6 map layers → `viz.layer` records for City Explorer; a workflow → a `platform.lifecycle` record; a new or changed record type → a manifest for the domain owner |
| **Code change** to an existing component | the build agent drafts it, with tests that run in the sandbox | code review (owner or team), then certification as usual | `tax-gap-engine` writes cell outlines and `tax.property_view`; City Explorer draws property outlines when zoomed in |
| **New component** | the build agent scaffolds it, with its meta, code and tests | code review, then the domain owner for any new record type | none in spec v2 |

Data-only steps (for example "run the scan again") are listed, not built.

**The artifact.** `studio.build` is a versioned record per specification version. It lists the tasks, each with:
- **what it is for:** the spec items it realises;
- **how it's made:** its kind and generator;
- **its outputs:** records or file changes, with digests;
- **its state:** planned → generated → reviewed → applied.

Nothing is installed or published by the agent (rule: agents never pass a gate). Applying configuration and publishing
code stay with people, and C7 later bundles them as a release.

**Slices:**
- **C5a:**
  - the `studio.build` record type;
  - the **build planner**, which reads the spec changes and the components' declared reads, writes and verbs, and proposes the task list. Code checks that every change is covered and every kind and generator is real;
  - the first **generators**: `viz.layer` (map screens), `platform.lifecycle` (workflows) and record-type manifests;
  - Studio **🔨 Build**: review the plan, run the generators, and see the generated records.
- **C5b:**
  - **code tasks:** the agent drafts the change to an existing component (sources from the certified package), plus tests;
  - the tests run in the sandbox;
  - the change is offered as a reviewable diff, a branch or patch, never applied silently.
- **C5c:** settings screens and assistant tools as generators; new-component scaffolds.

## Amendment: C5b is test-first (2026-12-17, Accepted — owner: "accept #72")

**Why:** the owner, after three code drafts of B2 (the gap scan writes `tax.property_view`): "then we should write the test
cases first before writing the code… Test Driven Development".

**What the three drafts showed:**
- Every draft drifted from definitions that lived only in the task's prose:
  - "not in the register" means `in_mseva` false;
  - ward is "unknown" when missing;
  - no `created_at` in a closed record type.
- The third draft's tests all failed, and the agent could not know, because C5b-1 compiles code but never runs it.

**The rule.** A code task is built in two steps, and **people approve the tests before any code is drafted**:
1. **Tests first.** The build agent drafts only tests, from:
   - the task's text;
   - the specification items it realises;
   - the acceptance criteria of the requirements those items serve.

   They are plain test files in the component's existing style, each runnable as `python3 test_<name>.py`, and they
   include a check against the governed record types the code writes. The code checks that they run, use the
   component's real functions, and name every item the task realises.
2. **People review and approve the tests** in Studio (edit directly, or ask for a change). The approved tests are saved in
   the build plan with their fingerprint.
3. **Red:** the approved tests run against the current code in the sandbox runtime, and must fail. A test that already
   passes tests nothing new, and the reviewer is told so.
4. **Code:** the agent drafts the change. Its check runs the approved tests and all the component's existing tests in
   the sandbox runtime. Failures go back to the agent as repairs. A person sees the draft only when everything passes
   (green).
5. **Approved tests are fixed:** any edit to them in a code draft is refused. Changing a test goes back to step 2.
6. People review the green draft and put it in the component's draft. Certification and publishing are unchanged.

**Where tests run:** only in the sandbox runtime that already runs drafts (scheduler → runtime manager, development
organisation, dev token). The runtime gains a test mode: it runs the component's `test_*.py` files and returns, per
file, passed or failed with the output. Model-written code never runs in the app-host or in an engine.

**Slices (about 3 days):**
- **T1:** the sandbox test mode (runtime manager and scheduler), returning results per file.
- **T2:** the `test-draft` agent and its checks; **Approve tests** in Studio, recorded in `studio.build` (task fields
  `tests` and `tests_digest`; a minor version of the record type).
- **T3:** the code check runs the tests (red before, green after), and refuses edits to approved tests.

C6 (the test agent) partly comes forward into this: acceptance tests per code task now. Whole-solution tests, sample
data and simulators stay in C6.

**B2 meanwhile:** hand-finished from the second draft (owner, 2026-12-17), so the map work is not held for three days. B8
(City Explorer) is the first task through the test-first flow.

## Amendment: people edit directly too (2026-12-17, Accepted — owner: "accept #71")

**Why:** the owner asked "is there a reason why you have restricted this only to the AI agent? Should we allow users
with permission to edit directly as well?" There was no reason. The agent path was built first, and direct editing was
never added. Today a person can edit component code in Studio, but can change requirements, a specification or a build
plan only by asking an agent, or by ticking and unticking its proposals.

**The rule changes.** It was: agents draft, people approve. It becomes: **people and agents both draft, the same checks
apply to both, and people approve.**

**One path for every edit, whoever makes it:**
1. **Edit an item:**
   - a form with that item's fields: a story's as / want / so that and acceptance; a screen's app, kind and fields; a
     task's kind, component and change;
   - **Edit as text (JSON)** for anything the form does not cover;
   - **add** and **remove** items too.
2. **The same code checks** that agents face run on the edit, without an agent:
   - ids are unique and stable;
   - every link names a real item (`serves`, `realises`, acceptance ids);
   - a configuration task's generator accepts its input;
   - a non-personal record type holds no personal fields.

   Problems show inline. A draft with problems can be saved, but **Send for approval** stays disabled until they are fixed.
3. **A new version, never an edit in place.** Saving makes the next version. Its change list says who made each change
   ("edited by devrick", "proposed by the specs agent"). An approved version is never changed.
4. **Drift is still flagged down the chain:**
   - changed requirements mark the specification as out of date;
   - a changed specification marks the build plan.

   An agent can then propose the follow-on changes, or a person can make them.

**Who may edit what.** Defaults, set per project on the Team page:

| Artifact | Edit | Approve |
|---|---|---|
| Requirements | the business owner, and the people they name | the business owner |
| Specification | the project lead, and team members marked designer | the business owner |
| Build plan | the project lead, and team members marked developer | the project lead |
| Code | project members (as today) | certification and the Marketplace review (as today) |

**Not changed:**
- Approvals stay in the Task Inbox.
- Agents still never pass a gate.
- A person's edit is never silently overwritten by an agent run: an agent proposes against the latest version, and the
  proposal is reviewed like any other.

**Build (about 2–3 days):**
- **E1:** the checks run without an agent, as authoring-engine verbs (`requirements-check`, `spec-check`,
  `build-check`). They are the same functions the agents' checks call.
- **E2:** one generic item editor in Studio, driven by each section's fields. Requirements, specification and build
  plan all use it. Saving records `edited_by` in the version's change list.
- **E3:** the edit roles on the Team page (designer, developer, and the names on requirements), enforced in Studio and
  by the app-host write check for the `studio.*` record types.

## Acceptance tests

1. **Requirements are recorded and approved.** A person describes a solution in English, Hindi or Punjabi. The requirements agent produces structured requirements with acceptance criteria, explains them back, and the business owner approves them. Each change is versioned with who made it and why.
2. **Questions reach the person and are answered once.** The specs agent hits an ambiguity ("does a notice need an approver?") and raises a question naming the options. The person gets it in the Task Inbox. The answer updates the requirements, and the spec change appears as a proposed difference.
3. **Every spec item traces back.** Each spec item names a requirement; an item that serves none is flagged.
4. **Only the owner approves the spec.** Nothing is built from an unapproved spec.
5. **Builds are repeatable.** The same spec gives the same generated configuration, byte for byte. Hand-written code exists only where the spec marks custom logic.
6. **Changes touch only what they must.** A requirement change ends in a release that touches only the affected components, with the tests for exactly those.
7. **Property Tax reproduces.** The reference requirements reproduce it in a fresh organisation, and its acceptance tests pass there.

## Owner decisions (2026-12-15)

1. **Requirements first:** build C1–C2 (recording and approving requirements, and questions) before any generation.
2. **The owner approves specifications** (stage 2's gate) for now. A per-organisation "solution architect" role can take this over later.

## Open questions

1. **Who approves requirements** when the person asking is not the business owner: the project's business owner (proposed), or the organisation's administrator?
2. **Where code lives:** the monorepo stays the source of truth with Studio syncing to it (proposed), or Studio becomes the source.
3. **Studio and Service Studio:** merge into one place with simple and developer modes (proposed, C8), or keep both?
4. **Which model** runs each agent, chosen in Settings → AI Models per task (ADR-0180 precedent).

## Alternatives considered

- **One big agent that does everything from a chat.** Fast to demo, but nothing is recorded or approvable, changes regenerate everything, and failures are hard to trace. Rejected.
- **A better generator only** (more component kinds). Helps with code, but Property Tax's cost was mostly workflows, configuration, testing and release. Rejected as insufficient.
- **A blueprint without requirements.** Loses why things exist, and the acceptance tests that come from the requirements. Rejected: requirements come first (owner).
