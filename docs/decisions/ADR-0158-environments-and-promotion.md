# ADR-0158 — Environments and promotion: development → staging → production

**Status:** Accepted (owner, 2026-12-03; rule 4 extended the same day: development drafts first)
**Date:** 2026-12-03
**Related:** ADR-0090 (conformance and certification), ADR-0092 (component configuration), ADR-0104 (lifecycle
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

6. **Staging produces evidence.** Tests run in staging against that version: the solution's scenarios (positive,
   negative and exception, from its `platform.service_spec` acceptance items), AI evaluations (Model Lab,
   ADR-0134), and conformance. Each run writes a `platform.test_report` naming the solution, the version, the
   certificate digest, the staging tenant, the results and the run's receipts.

7. **Promotion is a decision by the production organisation.** Promoting a version opens a case in the production
   tenant. A **release approver** sees the test reports in the Task Inbox and approves or rejects. Release approver
   is an organisation role that acts as the shared `platform.release-approver`. Approval is a signed
   `governance.decision`, recorded as `platform.promotion {solution, version, certificate digest, from: staging
   tenant, test reports, decision}`. No parallel approval page is built (the reuse-platform-mechanisms rule).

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

- Until E3 ships, promotion for the university is a manual, recorded step: install in staging, run the tests, then
  install in production. It is not enforced.

## Alternatives considered

- **Separate deployments only, no link.** Promotion would mean copying files between deployments, which leaves no
  signed trail and invites drift. Rejected.
- **A `staging` flag on the listing, network-wide.** One organisation's staging run would release the version to
  everyone. Promotion must be the deciding organisation's act. Rejected.
- **Promoting data or settings.** Production would inherit staging's synthetic records or system addresses.
  Rejected (rule 3).
