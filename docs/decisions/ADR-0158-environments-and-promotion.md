# ADR-0158 — Environments and promotion: development → staging → production

**Status:** Accepted (owner, 2026-12-03; amended the same day: rule 4 development drafts first; rules 6–7 certifiers attest staging evidence, production release policy; rule 3a organisation configuration package)
**Date:** 2026-12-03
**Related:** ADR-0090 (conformance and certification), ADR-0147 (mandates), ADR-0150 (publishers, certifiers, marketplaces), ADR-0092 (component configuration), ADR-0104 (lifecycle
hooks), ADR-0109 (service specification), ADR-0134 (Model Lab), ADR-0139 (services belong to their organisation),
ADR-0150 (components and solutions as listings), ADR-0151 (roles), the university tenant programme
(`docs/plans/university-tenant/`).

## Context

An organisation's software and configuration should be **built in development, tested and certified in staging, and
only then deployed to production** (owner, 2026-12-03, for the university tenant — and generally).

Today the platform knows two environments. A tenant record's `environment` is `development` or, by default,
`production`:

- `development`: Studio, a quarantined vocabulary approved automatically (devgov), dev-confined run tokens, a
  development-site banner, sandbox-only installs from a certificate (PQ-163/164);
- everything else is `production`: governed vocabulary only, Marketplace listings only.

There is no staging environment and no link between an organisation's environments. Once the steward approves a
listing, **every** production tenant can install that version at once, whether or not anyone tested it anywhere.

## Decision

1. **Three environment values.** A tenant's `environment` is `development`, `staging` or `production`.
   **Staging follows production rules** (governed vocabulary only, certified components, no Studio authoring, no
   quarantined types), so passing there means something. It also: shows a "Staging" banner on its desktop and site;
   is not listed in public directories or join pages; holds synthetic data only; and its egress may be limited to
   declared simulated systems.

2. **Environments of one organisation are linked.** The production tenant's record declares its pipeline:
   `pipeline: {development: "<org>-dev", staging: "<org>-staging"}`. Each linked tenant points back with
   `environment_of: "<org>"`. The network signs these like any tenant field. Tenants without a pipeline behave
   exactly as today.

3. **What moves is a versioned solution; data never moves.** Components, and the organisation's own configuration,
   are packaged as solutions. The configuration package is a solution with contributions (ADR-0150): its offerings,
   lifecycles, org roles and `acts_as` mappings, policies and rules, subscriptions, schedules and workspaces.
   Each environment keeps its own data (seeded by the solution's `setup:` runs) and its own secrets and settings,
   including Settings → AI (`intelligence.model_choice`). Settings are environment-specific, so nothing points
   production at a staging system by accident.

   **3a. The organisation configuration package** (amended 2026-12-03, owner-approved; found while packaging the
   university). The existing solution "contributions" path cannot carry an organisation's configuration through its
   pipeline: compose writes the contributions under a hard-coded developer tenant (P1); install reads them with a
   demo developer's sign-in that no longer works (P2); contributions sit beside the package, overwritten under a
   fixed id, so what staging tested and what production installs can differ (P3); and a listing can only be hidden
   from the storefront, not restricted at install (P4). So an organisation's configuration moves as its own kind
   of package:
   - **Capture.** In the development tenant, the organisation's own configuration records of chosen types (first:
     organisation units, organisation roles with `acts_as`, the organisation profile; later: offerings, lifecycles,
     rules, subscriptions, schedules, workspaces) are captured. Tenant-specific parts become the `$tenant`
     placeholder: record ids `ds:<dev>:…`, organisation role names `<dev>.<name>`, references such as `parent`.
     Environment-specific settings (Settings → AI, secrets, data) are never captured.
   - **Seal.** The captured records are published to the network as a **configuration package**
     `{organisation, version, digest, records}`. The network computes the digest over the canonical records,
     countersigns the package, and keeps it immutable: a version cannot be republished with different content.
     Only an administrator of the organisation's development tenant may publish.
   - **Private to the pipeline.** The network hands a package's records only to tenants in that organisation's
     pipeline (development, staging, production). No other organisation can resolve or install it.
   - **Install.** An administrator of the staging or production tenant installs a version. The records are taken
     from the sealed package (digest checked), `$tenant` becomes the installing tenant, and each record is written
     with that administrator's own token. The tenant keeps an install record `{package, version, digest, written,
     failed}`, which the staging certifications (rule 6) and the promotion decision (rule 7) point to.
   - The component-solution contributions path is unchanged by this. P1 and P2 for component solutions are
     recorded as debt and fixed separately.

4. **Shared vocabulary is the same in every environment, and development drafts it first** (owner, 2026-12-03:
   *the dev team defines and builds schemas and components before proposing them to the domain owner*).
   Record types and roles shared across organisations (for example `education.*`) are governed once, by the
   domain's owner, and are identical in all three environments. A development tenant:
   - **drafts** record types *and roles* in its sandbox vocabulary, approved automatically. A draft may use a
     domain that is not governed yet: only the naming rule is checked for the domain. Every other lint (kind,
     measure, collision, house rules) runs exactly as in production, so a draft that passes will pass review;
   - **builds and certifies** components against its drafts (development certification counts the tenant's draft
     types and roles), runs them in the sandbox, and composes solutions;
   - **proposes** when ready: the same request with `propose: true` files a real pending request, attributed to
     the developer and their tenant, for the domain owner (or the standards body) to decide in the Task Inbox. A
     new domain is still created by the standards body.

   The sandbox vocabulary is durable (it survives restarts). It is visible only inside its own tenant. Staging
   refuses draft types and roles (rule 1), so only governed vocabulary leaves development.

5. **Candidate, then released.** Publishing from development certifies a version as today. The steward's listing
   approval now makes it a **candidate**. Staging tenants may install candidates; production tenants may not.

6. **Staging produces evidence; certifiers attest it** (amended 2026-12-03, with ADR-0150). Tests run in staging
   against that version: the solution's scenarios (positive, negative and exception, from its
   `platform.service_spec` acceptance items), AI evaluations (Model Lab, ADR-0134), and conformance. Each run writes a
   `platform.test_report` naming the solution, the version, the certificate digest, the staging tenant, the results
   and the run's receipts. **A certifier then attests the reports.** Certifiers are commons participants of type
   *certifier* (ADR-0150 decision 2). Each certifies only under a **mandate** granted by whoever owns what is
   being certified:

   | Certification | Mandate granted by | Typical certifier |
   |---|---|---|
   | Platform conformance | the standards body | the steward (the first, bootstrapped), accredited labs |
   | Domain conformance (e.g. `education.*`) | the domain owner (the standards body while the domain has none) | an agency the domain owner accredits |
   | Fitness for the organisation's purpose | the production organisation | the organisation's own QA team, or an agency it engages |
   | Regulatory, security | a regulator / the standards body | later |

   A certification states the subject (component or solution, version, package digest), the level, the mandate it
   relies on, the method, the clauses, the result (pass, partial, fail), the evidence (the test reports) and its
   validity. Certifications have a status (active, suspended, revoked). In the first build the network countersigns
   each one and records the certifier and mandate. Each certifier signing with its own key comes with ADR-0150's later
   slices.

   **Staging is not itself a certifier.** Staging is the organisation's environment: its configuration, data and
   settings. A certifier works in it, may work for many organisations, and holds its own mandate.

7. **Promotion is a decision by the production organisation, under its own policy.** The production tenant declares a
   **release policy**: which certifications a version must carry (for example *platform conformance + fitness for
   purpose*, or also *domain conformance* for `education.*`). Promoting a version opens a case in the production
   tenant. A **release approver** sees the certifications and their test reports in the Task Inbox and approves or
   rejects. Release approver is an organisation role that acts as the shared `platform.release-approver`. Approval is
   refused while the policy is not met. It is a signed `governance.decision`, recorded as `platform.promotion
   {solution, version, digest, from: staging tenant, certifications, decision}`. No parallel approval page is built
   (the reuse-platform-mechanisms rule).

8. **Production installs only what was promoted.** For a tenant with a pipeline, the kernel's install path refuses
   any version without a valid `platform.promotion` for that exact version and certificate digest. Tenants without
   a pipeline are unchanged.

9. **Rollback is reinstalling an earlier promoted version.** Promotions are never deleted. Upgrades and rollbacks use
   the existing `on_upgrade` hooks (ADR-0104).

10. **Same design across deployments.** Today all three environments live on one deployment. Certificates and
    signed promotion decisions are verifiable from the network, so development, staging and production can later
    run on separate deployments without changing these rules.

## Consequences

- An organisation gets a repeatable, auditable release path. Every production change traces to a promotion, then to
  its test reports, then to a certificate, then to its source.
- Other organisations see no change until they declare a pipeline.
- New generic work, built in slices:

  | Slice | Work | Est. (days) |
  |---|---|---|
  | E1 | `staging` value; banner; hidden from public directories; quarantined types refused; development drafts (durable sandbox types + roles, drafts in a not-yet-governed domain, certification counts drafts, `propose: true`) | 2 |
  | E2 | pipeline link fields; candidate listing state; staging may install candidates | 1 |
  | E3 | `platform.promotion` through case → Task Inbox → signed decision; kernel install gate | 2 |
  | E4 | `platform.test_report` written by the scenario runner and Model Lab (with gap G-27) | with G-27 |
  | P1 | Rule 3a: configuration packages — capture in development, seal (digest, countersigned, immutable), resolve only within the pipeline, install with an install record | 2–3 |
  | C1 | ADR-0150 first slice: commons participant type *certifier*; mandates (grant / list / revoke, by level); certifications (issue / list / revoke, network-countersigned); the steward recorded as the first platform-conformance certifier | 2 |

- Until E3 ships, promotion for the university is a manual, recorded step: install in staging, run the tests, then
  install in production. It is not enforced.

## Alternatives considered

- **Separate deployments only, no link.** Promotion would mean copying files between deployments, which leaves no
  signed trail and invites drift. Rejected.
- **A `staging` flag on the listing, network-wide.** One organisation's staging run would release the version to
  everyone. Promotion must be the deciding organisation's act. Rejected.
- **Promoting data or settings.** Production would inherit staging's synthetic records or system addresses.
  Rejected (rule 3).
