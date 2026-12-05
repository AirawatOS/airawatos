# ADR-0165 — Assurance: evidence for every layer, and certification that checks it

**Status:** Proposed (2026-12-05) — owner direction 2026-12-05; for approval.
**Related:** ADR-0162 (component engineering standard), ADR-0164 (layers, specifications, pipelines — §2 "conformance
is executable", §6 the platform is a domain), ADR-0163 (each organisation keeps its own copy), ADR-0150 (certifiers
and mandates), ADR-0158 (environments, configuration packages); `conformance/` + `docs/conformance/PLAN.md`,
`perf/` + `docs/performance/PERFORMANCE-BUDGETS.md`, `verify/` (`make verify`).

## Context

The platform layer already has the pieces of an assurance system: a black-box conformance suite whose cases are tied
to spec requirements (F1…, R1…) with expected failures that cite their debt item; a load harness measured against
written budgets; and verification nets (`make verify`) for banned patterns, route inventory, secret and vulnerability
scans, and a fresh install. None of this reaches the layers above it, and none of it gates anything:

- **Component certification checks no behaviour.** `/v1/certify` checks the signature, the digest and the declared
  permissions. A review on 2026-12-05 (components PR #26) found, in three certified, running knowledge engines: a cap
  that could overwrite a document's existing version, a cap that could reset an approved rule to "proposed", sections
  silently never made searchable, and every chunk downloaded once per document. All three certified cleanly.
- **The runtime and the SDK have no specification.** Every component depends on what they guarantee; nothing states
  it, so nothing tests it. The runtime's confinement (user, network, limits) was found by inspection, not by a test.
- **No performance evidence exists below the platform.** Budgets exist for platform operations only.
- **Staging bypasses the platform's own suite**: in-place operator patches never pass `make verify`.
- **Two lines of one component diverged** (rule-extract: the repository's 0.1.1, staging's Studio 0.1.7), each
  missing the other's fixes, with nothing to notice it — certification does not record what was tested, from where.

## Decision

### 1. Certification certifies evidence, not just identity

A certificate attests that **an evidence bundle**, produced by the pipeline for **this exact build**, met the
requirements of **the spec versions the build declares**. The signature and digest remain; they are no longer
sufficient. A certifier with a mandate for the spec's domain (ADR-0150) checks the bundle; for the `platform` and
`network` domains, the mandate comes from `airawatstandards` (ADR-0164 §6).

### 2. Every requirement has an id; every test names the requirements it proves

- A spec requirement carries a stable id: `<spec>@<major>/<id>` — e.g. `knowledge.ingest@1/KI-07`,
  `runtime.standard@0/RT-03`, `sdk.aos@0/Q-02`. The existing conformance ids (F1…, R1…) become
  `foundations@0.1/F1`, etc.; nothing is renumbered.
- Every test case declares `proves: [<requirement id>, …]`. Coverage is computed, not claimed: a requirement no test
  proves is listed in the bundle as **uncovered**.
- A requirement may be marked **untestable-yet** with a reason and a debt id — visible, not silent (as XFAIL is today).

### 3. Five kinds of evidence

| Kind | Proves | How it is produced | Written by |
|---|---|---|---|
| **Conformance** | the implementation does what the spec says, at its interface | black-box cases from the spec's requirement ids, run against a live instance | the **spec's owner** (the test kit ships with the spec) |
| **Function** | its own logic is right, including failure and recovery | unit tests against the SDK's in-memory platform; real-data cases; for AI components, an evaluation set with a stated quality bar (UNI-009 style) | the developer |
| **Performance** | it is efficient at the sizes it will meet | the spec's **load profile** (e.g. 10,000 documents, 200,000 chunks), run in the certified runtime; time, memory, platform calls and **bytes read** against the spec's budgets | spec owner (profile + budgets); pipeline (measurement) |
| **Security** | it cannot do more than it declares | static nets (banned patterns, dependencies, secrets); **negative confinement tests** — it cannot read another organisation's records, reach an undeclared host, or see the runtime's secrets; declared permissions = permissions used | spec owner (negative tests); pipeline (scans) |
| **Operations** | it keeps working where installed | every run reports an outcome (exit code: 0 ok, 1 retry, 2 permanent — ADR-0162 C4) and its counts; drift from the bundle's figures raises an alert | the platform (collected), each organisation (acted on) |

### 4. Test kits belong to the spec, so every implementation passes the same bar

A domain spec version ships a **test kit**: its conformance cases, its load profile and budgets, and its negative
security cases. Any implementation — from any developer — runs the same kit. This keeps the bar from depending on
each developer's diligence, and lets a second provider prove equivalence (ADR-0164 §6). Kits are versioned with the
spec and immutable once published (ADR-0164 §2).

### 5. What each layer presents

| Layer | Spec (new where marked) | Its kit must cover, at least |
|---|---|---|
| Kernel, platform services | MDK, platform-spec, OpenAPI; **app-host bridge spec** (new) | today's conformance suite + `perf/` budgets + `make verify` nets, unchanged in substance |
| Runtimes | **runtime spec** (new, ADR-0164 §1) | contents (language, libraries, SDK version); confinement as negative tests (user, writable paths, network reach, secrets, Docker socket); resource limits enforced |
| SDK | **SDK spec** (new) — the contract components code against | each call's semantics: paging completeness, filter grammar = kernel's, update touches only named fields, exit codes, provenance; the in-memory platform behaves as the broker does |
| Components | the domain specs they implement + the component contract (ADR-0162) | the spec's kit + the developer's function tests + the load profile |
| Configurations | configuration record types + package spec (ADR-0158) | package integrity; every named component version present and certified; configuration-level scenario tests (e.g. a service's workflow end to end in the staging environment) |

### 6. The evidence bundle

Produced by the pipeline, never assembled by hand; stored with the certificate, content-addressed:

```yaml
build:      { component: ds:airawatdeveloper:engine/doc-chunk-version, version: 0.2.0, digest: sha2-256:…, source: <repo>@<commit> }
tested_in:  { runtime: ds:airawatplatform:runtime/standard@0.1.1, sdk: aos@0.1.0a4, kernel_api: 1.4 }
specs:      [knowledge.ingest@1]
results:    { conformance: {pass: 23, fail: 0, xfail: 1, uncovered: [KI-11]},
              function: {pass: 10, fail: 0}, security: {pass: 6, fail: 0}, scans: {gitleaks: clean, trivy: clean} }
performance: { profile: knowledge.ingest@1/large, wall_s: 41, peak_mb: 180, platform_calls: 412, bytes_read: 3.1e7,
               budgets_met: true }
lineage:    { previous: 0.1.3@sha2-256:…, from_source_of_previous: true }
```

`lineage` makes divergence visible: a version built from a source that is not a descendant of the version it
replaces is flagged for the certifier (the rule-extract case).

### 7. Gates

- **Certify** (`/v1/certify`): refuses a build with no bundle, a failing result, an uncovered requirement not marked
  untestable-yet, a budget not met, or a bundle for a different digest or spec version. Introduced in **warn** mode
  (certifies, records the shortfall on the listing), then **enforce** — per domain, when its kit exists.
- **Install / promote** (ADR-0163, ADR-0164 §3): the organisation's administrator sees the bundle summary before
  installing; promotion to staging and production re-runs the configuration-level scenarios.
- **Platform**: a platform release is a build that passed `make verify` + conformance + `perf/` in the dev environment
  and is promoted unchanged (ADR-0164 §5). In-place patching ends there.

## Consequences

- Certification becomes meaningful to an organisation choosing what to install, and comparable across providers.
- More work per release; offset by kits written once per spec version and run automatically.
- Spec owners take on test-kit authorship — `airawatstandards` for platform, runtime and SDK; each domain owner for
  its domain. Developers write function tests only.
- Existing certified components keep their certificates; their listings show "no evidence bundle" until re-certified.
- Gaps found by kits are visible on listings (xfail, untestable-yet), which may be uncomfortable — and is the point.

## Migration

1. **Specs first:** SDK spec and runtime spec (`runtime.standard`), with requirement ids — seeded from today's SDK
   self-tests (`selftest_standard.py`, 21 checks) and the confinement findings.
2. **First domain kit:** `knowledge.ingest@1` (doc-ingest, doc-chunk-version, embed-chunks, rule-extract), with a
   load profile — the engines reviewed in PR #26 are its first implementations.
3. **Bundle producer:** a pipeline step in the components CI that runs kit + function tests + load profile in the
   certified runtime and writes the bundle.
4. **`/v1/certify` reads bundles** in warn mode (network change; platform-spec change first, per ADR-0164 §2).
5. **Enforce** per domain as its kit lands; platform layers enforce when staging stops in-place patching.

## Open questions for the owner

1. **Who runs the kits at certification** — the certifier re-runs them (stronger, slower), or verifies a bundle the
   developer's pipeline produced and signed (faster; needs trusted pipelines)?
2. **Performance budgets**: per spec (one bar for all), or per organisation's declared scale (a university vs a
   metropolis)?
3. **AI quality bars** (evaluation sets): part of the domain kit, or set by each organisation for its own use?
4. **Re-certification on platform change**: when the runtime or SDK changes, do installed components re-run their kits
   automatically?

## Alternatives considered

- **Leave testing to developers, certify identity only (today).** Rejected: three running engines certified with
  data-loss defects.
- **A central test team per component.** Rejected: does not scale across providers; the spec owner is the right author
  of the bar, the developer of the function tests.
- **Production monitoring alone.** Rejected as the only measure: it finds problems after an organisation is affected;
  kept as the fifth evidence kind.
