# ADR-0164 — Layers, specifications and pipelines

**Status:** Proposed (2026-12-05) — owner direction 2026-12-05; for approval.
**Related:** MDK standard (`Digital-Statecraft/mdk@0.1`, SPEC-0001…0005 — the kernel is its reference
implementation, `kernel/ARCHITECTURE.md`); `platform-spec/` (PLAT-0001…0004, OpenAPI per service);
`domain-spec/` (packs); `intelligence-spec/` (INT-0001…0004); `conformance/`; ADR-0158 (environments, promotion,
configuration packages), ADR-0160 (installed version), ADR-0162 (component engineering standard), ADR-0163 (each
organisation keeps its own copy).

## Context

AirawatOS has five kinds of thing that change, each owned by someone different and reaching a different set of
organisations when it changes — but only some of them have a specification, and none has an explicit pipeline or a
stated contract with the layers around it. On staging, platform changes are operator patches applied in place
(PORT-QUEUE); app-host routes have been added (patches 125–133) without a specification; a component cannot know what
its runtime profile guarantees; and a dependency is recorded, if at all, against a build ("needs app-host patch 133")
rather than a contract. ADR-0163 (per-organisation copies) only protects an organisation if the shared layers below
it keep their promises to every installed version.

## Decision

### 1. Six specification areas, five implementation layers

| Layer (implementation) | Specification | Governed by | Today |
|---|---|---|---|
| **Kernel** — registry, broker, record access, write rules | **MDK** (SPEC-0001 objects/refs, 0002 registry, 0003 provenance, 0004 components, 0005 recommendation/method) + the kernel API (`platform-spec/spec/openapi/kernel.json`) | platform steward (MDK: its standards body; local candidates in `kernel/mdk-candidates.md`) | strongest; staging carries unspecified kernel patches (K-op, K-ra, K-ib, K-ib2, K-rot) |
| **Platform services** — app host, scheduler, runtime manager, identity, secrets, filestore, network authority, workflow, decision, model gateway | **platform-spec**: PLAT-0001 (component host), PLAT-0002 (platform services), OpenAPI per service; **new: the app-host bridge spec** (`/bridge/*`) | platform steward | partial; `/bridge/*` largely unspecified |
| **Runtimes** — certified images components run in | **new: runtime spec** — per profile: language and version, libraries, broker address, environment it sets, confinement level, resource limits, network, user | platform steward | missing (implied by images + `runtime.profile`) |
| **Components** — apps, drivers, engines | **domain-spec**: record types, verbs/interfaces, events, packs — which components implement; plus the component contract (MDK SPEC-0004, ADR-0162) | domain owners (record types, verbs); platform steward (component contract) | good: governed, versioned record types |
| **Configurations** — services, roles, collections, rules, schedules, settings | the configuration **record types** (domain-spec / platform types) + **new: the configuration package spec** (format, seal, digest, contents, install semantics — ADR-0158 rule 3a made normative) | domain owners (records); platform steward (package) | records governed; package format only in ADR prose |
| *(cross-cutting)* **Intelligence** — model choice, routing, evaluation | **intelligence-spec** (INT-0001…0004) | platform steward + each organisation's choices | partial |

### 2. Every specification follows one lifecycle

`propose → review → approve (by its governor) → publish a version → implementations declare it → conformance proves it`.
- **Versioned and immutable**: a published spec version never changes. Changes are **additive** (minor version) or a
  **new major version published beside the old one**; a major version is retired only when no installed
  implementation or dependant still needs it.
- **Specification first**: a new platform route, a new runtime guarantee, a new record field is a spec change
  (approved) **before** its implementation. *(This reverses current practice — e.g. patch 133's `status` route.)*
- **Conformance is executable**: each spec version has a conformance suite (extending `conformance/`,
  `kernel/conformance/`), run in that layer's pipeline and at certification.

### 3. Dependencies point at specification versions, never at builds

Every implementation declares **what it implements** and **what it requires**, as spec versions:
```yaml
# a component's meta.yaml
implements: [domain/knowledge.ingest@1]
requires:
  kernel:   mdk@0.1, kernel-api@1.4          # broker features it calls
  platform: app-host-bridge/knowledge@1.1    # e.g. Knowledge 0.3.1 → the status action
  runtime:  documents@0.1                    # profile guarantees
  types:    [knowledge.document@0.5, knowledge.ingest_request@0.3]
```
Installing (or promoting) checks every `requires` against what the environment provides and **refuses** with the
missing item named. Certification checks `implements` against the conformance suite.

### 4. Compatibility contract between layers

- A lower layer (kernel, platform services, runtimes, record types) **supports every spec version still required by
  any installed component or configuration** in that environment. It may drop a version only after no installation
  requires it (the environment can list who still does).
- An upper layer may rely **only** on what it declared in `requires`.
- Supported window: a published major version is supported for at least the current and the previous major of its
  dependants, and for a stated minimum period; deprecations are announced to administrators with the date.
- Data migrations that a new version needs run **per organisation at that organisation's upgrade** (ADR-0163).

### 5. Five implementation pipelines

| Layer | Pipeline | Who decides when it reaches an organisation |
|---|---|---|
| Kernel, platform services | build once → conformance → **dev environment → staging environment → production environment** (the same build promoted; replaces in-place operator patches) | the platform operator, per environment, for everyone in it — hence §4 |
| Runtimes | build → certify (digest) → attest on each host (ADR-0095) → environment | the platform operator; components choose a profile version |
| Components | dev tenant build → certify → Marketplace listing (or organisation-only listing) | each organisation's administrator (ADR-0163) |
| Configurations | organisation dev → seal package → staging → certify → production (ADR-0158) | the organisation |
| Specifications | the lifecycle in §2 | the spec's governor |

The **component** and **configuration** pipelines meet in the configuration package, which names the exact component
versions (by digest) it was built and tested with; promotion copies those versions into the next environment's
store (ADR-0163).

### 6. The platform is a domain (amendment, owner direction 2026-12-05)

The platform needs no special participant types: **it is a domain like any other** (`platform.*`, `network.*`), and
the existing mechanisms — domain owners, component developers, certifiers with mandates (ADR-0150), participant types
as network configuration (ADR-0116) — apply to it unchanged.

| Need | Mechanism | Participant |
|---|---|---|
| Who writes the platform specifications — kernel API, platform services and the app-host bridge, the runtime spec, the configuration package format, the `platform.*` and `network.*` record types and interfaces (e.g. `platform.runtime_invoke`) | the **domain owner** of the `platform` (and `network`) domains — the same participant type as a ministry owning `hr` | **`airawatstandards`** — *new*; owns and versions the specs and their conformance suites; builds and publishes nothing |
| Who builds to them | **component developers** — a runtime, a platform service release or a platform app is a component that *implements a platform spec* (runtimes already declare `implements: platform.runtime_invoke@…`) | **`airawatplatform`** — *new*; the first platform provider; others may follow on equal terms |
| How platform software is trusted | **certification against platform-domain conformance**, by certifiers mandated by the platform's domain owner (ADR-0150) — as for any domain | certifiers holding a platform mandate |
| Who runs the network | the **steward** — membership, the catalogue, the certification process | `airawat` — owns **no** specifications and publishes **no** software (ADR-0094 already refuses authority-published software) |

What separates `airawatplatform` from `airawatdeveloper` is **which domain's specifications their components
implement**, and so who certifies them — not a special developer category.

**Optional, generic: restricted implementation.** Any domain owner may mark a spec as *implementable only by approved
providers* (e.g. `airawatstandards` for `platform.runtime_invoke`, so only approved providers may publish runtimes; a
health domain could do the same for clinical engines). Enforced at `/v1/certify` and `/v1/store/publish`: a component
declaring `implements` of a restricted spec is refused unless its publisher is on that spec's approved list. A setting
on the spec, not a platform special case.

**Why:** found 2026-12-05 — `runtime/documents` was published by `user://airawat/steward`; runtimes live under
`ds:airawatdeveloper:`; the launcher hard-codes that namespace; and the steward is listed as providing record types
(it owns the `network`/`platform` vocabulary today). The specification must not follow one implementation: with a
separate owner, a second platform provider can implement the same specs and pass the same conformance suites
(architecture note §9).

**Migration:**
1. `airawatstandards` joins the commons network as **domain owner** of `platform` and `network`; ownership of those
   record types and interfaces moves to it from the steward (the steward's `provide` loses `network.record_type` and
   `network.certified_component`).
2. `airawatplatform` joins as **component developer**, with a **named** publisher account (no shared or passwordless
   login).
3. `airawatstandards` publishes the runtime spec (ADR-0164 §1) as a platform-domain specification with its conformance
   suite; optionally marks `platform.runtime_invoke` as restricted to approved providers (approving `airawatplatform`).
4. Network patch: certify/publish check `implements` against restricted specs (only if step 3 restricts).
5. Launcher: resolve runtimes under the provider's namespace — `ds:airawatplatform:runtime/<profile>` (old
   `ds:airawatdeveloper:` accepted until each runtime is re-homed).
6. `runtime/standard` certified and published as `ds:airawatplatform:runtime/standard`; existing runtimes re-homed
   (`documents` first); platform apps later.

## Consequences

- An organisation's choice of versions (ADR-0163) becomes safe: the shared layers are bound to keep serving what it
  installed, and an upgrade it cannot support is refused at install, not discovered at run time.
- Two specs must be written before further work in their areas: the **runtime spec** (also the home for ADR-0162's
  confinement rules) and the **app-host bridge spec** (starting with the routes added by patches 125–133).
- Staging's operator patches become technical debt to reconcile into specs + released builds; new platform changes
  follow §2 and §5.
- More process per change; offset by conformance suites that run automatically in each pipeline.

## Open questions for the owner

1. Who is the **platform steward** in practice for platform-spec, runtime spec and bridge spec — the network
   authority's steward role, or a separate platform governance body?
2. Minimum **support window** for a major spec version (proposal: current + previous major, at least 6 months).
3. First pipeline to build for layers 1–3 on staging: proposal — a **release of the app host + kernel patches since
   the last image** as one versioned build, promoted dev → staging, replacing in-place patching from then on.
4. Should **record types** carry `requires` too (a type version needing a kernel feature, e.g. record access by role)?

## Alternatives considered

- **Specify only the kernel (MDK) and let the rest follow the code.** Rejected: the breakages seen this week —
  unspecified bridge routes, unknown runtime guarantees, builds as dependencies — all sit outside the kernel.
- **One monolithic platform version.** Rejected: runtimes, components and configurations change on different
  schedules and are owned by different parties.
