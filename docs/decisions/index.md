# Decisions (ADRs) — AirawatOS

Architecture Decision Records **authored natively for AirawatOS** — the *why* behind the shape of the
system. Each records a decision, its context, and its consequences at a point in time. Superseded and
historical records are kept, not deleted: the history is part of the system's reconstructability.

This is the **go-forward decision record**. It lives alongside the reference implementation
(`Airawat/`), not in the legacy AirOS repo. New ADRs are authored here.

## AirawatOS-native ADRs

| # | Decision | Status |
|---|---|---|
| 0062 | [Component invocation, lifecycle & triggering](ADR-0062-component-invocation-lifecycle-and-triggering.md) | Proposed |
| 0063 | [Govern the control-plane verbs](ADR-0063-govern-the-control-plane-verbs.md) | Proposed |
| 0064 | [Solution-driven activation (Packs)](ADR-0064-solution-driven-activation.md) | Proposed |
| 0065 | [Airawat Stack ontology (5 layers · 4 atoms · 3 templates)](ADR-0065-airawat-stack-ontology.md) | Proposed · supersedes 0055 |
| 0066 | [National guidelines & rules as shared network assets](ADR-0066-shared-network-assets.md) | Proposed |
| 0067 | [Civic service federation: network service directory + interaction protocol](ADR-0067-civic-service-federation.md) | Proposed |
| 0068 | [Pluggable identity providers + auth-method assurance tiers](ADR-0068-pluggable-identity-and-assurance-tiers.md) | Proposed |
| 0069 | [The welfare spine: a goal-anchored objective function over the city](ADR-0069-welfare-spine-the-objective-function.md) | Proposed |
| 0070 | [Uncertainty propagation & the publishability gate](ADR-0070-uncertainty-and-publishability.md) | Proposed |
| 0071 | [From recommendation to funded project](ADR-0071-recommendation-to-funded-project.md) | Proposed |
| 0072 | [Federated program funding: the information-gates-money loop](ADR-0072-federated-program-funding.md) | Proposed |
| 0073 | [Air Intelligence: a reproducible PM2.5 nowcast/forecast on the H3 baseline](ADR-0073-air-intelligence-pm25-modelling.md) | Proposed |
| 0074 | [Operator-configurable platform services](ADR-0074-operator-configurable-platform-services.md) | Proposed |
| 0075 | [Solutions contribute into shared apps; Setup is unified](ADR-0075-solution-contributions-and-unified-setup.md) | Proposed |
| 0076 | [The Solution anatomy, and process-first, form-anchored authoring](ADR-0076-solution-anatomy-and-document-first-authoring.md) | Proposed |
| 0077 | [The media plane: the broker is the only door for *authority*](ADR-0077-camera-media-plane.md) | Proposed |
| 0082 | [Offline-first capture & edge trust (connectivity tiers)](ADR-0082-offline-first-capture-and-edge-trust.md) | Proposed |
| 0101 | [Governed verb binding: the app-host is a domain-blind dispatcher](ADR-0101-governed-verb-binding-domain-blind-host.md) | Accepted (live 0.2.47) |
| 0129 | [Every organisation can spawn networks; vendors and partners are participants](ADR-0129-organisations-spawn-partner-networks.md) | Proposed |
| 0138 | [Network roles and capabilities](ADR-0138-network-roles-and-capabilities.md) | Proposed |
| 0139 | [Services on a network](ADR-0139-services-on-a-network.md) | Proposed |
| 0140 | [Listings on a network](ADR-0140-listings-on-a-network.md) | Proposed |
| 0141 | [The commons network: operators, domain owners, component publishers and tenants](ADR-0141-the-commons-network.md) | Proposed |
| 0142 | [Cell panel, governed indices and investment-impact analysis](ADR-0142-cell-panel-indices-and-impact.md) | Proposed |
| 0143 | [The Networks app: one place to run, and take part in, networks](ADR-0143-the-networks-app.md) | Proposed |
| 0144 | [Participation credentials and local verification: the network is not the intermediary](ADR-0144-participation-credentials-and-local-verification.md) | Proposed |
| 0145 | [Portable credentials and wallets: the person chooses where their records live](ADR-0145-portable-credentials-and-wallets.md) | Proposed |
| 0146 | [Responses and offers go between the parties: the network keeps receipts, not contents](ADR-0146-responses-and-offers-between-the-parties.md) | Proposed |
| 0147 | [Institutional mandates and the authority directory: who is authorised to do what, and who said so](ADR-0147-institutional-mandates-and-the-authority-directory.md) | Proposed |
| 0148 | [Delegation and authorisation: proof that a person authorised what was done in their name](ADR-0148-delegation-and-authorisation.md) | Proposed |
| 0149 | [The interaction lifecycle and evidence: generic primitives, acknowledgements, and a receipt policy](ADR-0149-interaction-lifecycle-and-evidence.md) | Proposed |
| 0150 | [Components and solutions: publishers list, certifiers attest, marketplaces present](ADR-0150-components-publishers-certifiers-and-marketplaces.md) | Accepted |
| 0151 | [Organisation roles and shared roles: who defines a role, and who decides](ADR-0151-organisation-roles-and-shared-roles.md) | Proposed |
| 0152 | [Work allocation, absence and delegation: who does a role's work, and who stands in](ADR-0152-work-allocation-absence-and-delegation.md) | Proposed |
| 0153 | [Organisation and Settings: two administration apps, one place for people and roles](ADR-0153-organisation-and-settings-two-administration-apps.md) | Proposed |
| 0154 | [Data stores by workload: Postgres for records of record, the right tool for each other kind of data](ADR-0154-data-stores-by-workload.md) | Proposed |
| 0155 | [The website assistant: help people find, understand and apply for an organisation's services](ADR-0155-website-assistant.md) | Proposed |
| 0156 | [Declared public data, enforced by the kernel](ADR-0156-declared-public-data.md) | Proposed |
| 0157 | [The city loop: from checked data, to predicted hotspots, to decisions, to assets that act, to measured outcomes](ADR-0157-the-city-loop.md) | Proposed |
| 0158 | [Environments and promotion: development → staging → production](ADR-0158-environments-and-promotion.md) | Accepted |
| 0159 | [Knowledge collections and audiences: who may read which knowledge](ADR-0159-knowledge-collections-and-audiences.md) | Accepted |
| 0160 | [Runs use the installed version, not the latest certified one](ADR-0160-runs-use-the-installed-version.md) | Accepted |
| 0161 | [Simulated enterprise systems and governed operations](ADR-0161-simulated-enterprise-systems-and-operations.md) | Accepted |
| 0162 | [Component Engineering Standard](ADR-0162-component-engineering-standard.md) | Proposed |
| 0163 | [Each organisation keeps its own copy; development is local; promotion copies packages](ADR-0163-each-organisation-keeps-its-own-copy.md) | Proposed |
| 0164 | [Layers, specifications and pipelines](ADR-0164-layers-specifications-and-pipelines.md) | Proposed |
| 0178 | [Self-service data onboarding](ADR-0178-self-service-data-onboarding.md) | Proposed |
| 0179 | [Mobile-ready apps: every AirawatOS app works on a phone](ADR-0179-mobile-ready-apps.md) | Accepted |
| 0180 | [Voice and a proactive personal assistant](ADR-0180-voice-and-proactive-assistant.md) | Accepted |
| 0181 | [From what you want to a running solution: requirements → specification → build → test → release](ADR-0181-solution-development-chain.md) | Accepted |
| 0189 | [Field visitors: staff, partner organisations and verified volunteers](ADR-0189-field-visitors.md) | Accepted |
| 0191 | [Air Intelligence decision levels: where, why, what next, what to do, and did it work](ADR-0191-air-intelligence-decision-levels.md) | Proposed |

## Migration backlog — legacy AirOS ADRs to rewrite for AirawatOS

ADRs **0001–0061** were authored for the earlier **AirOS** system and live in the AirOS repo
(`AirOS/decisions/`). Many decisions still hold, but the framing, vocabulary, and boundaries are
AirOS-era and must be **revisited and rewritten for AirawatOS**, one at a time. Numbering is continued
unbroken (0062+) so cross-references stay stable as the back-catalog is migrated in under its own numbers.

Rewrite priority is driven by what the current build depends on. The load-bearing ones for the
invocation/lifecycle/trigger work (ADR-0062) are:

- **ADR-0030** — Component SDK + broker (the only I/O surface)
- **ADR-0045** — Solution declaration (roles, interactions, tasks, workflows, triggers, decisions)
- **ADR-0050** — Solution execution engine (runs declarations; single writer of case state)
- **ADR-0058** — Interaction contracts (`platform.runtime_invoke` as a first-class verb)
- **ADR-0052** — Authenticated & attributed registry writes
- **ADR-0056** — Decided change-request pattern
- **ADR-0016** — Marketplace certification & signed provenance
- **ADR-0060** — L0–L4 representation ladder & City Baseline
- **ADR-0067** — Civic service federation (network service directory + Beckn-adapted interaction protocol)

Loose decision notes already in `Airawat/network/decisions/` (onboarding-composition,
runtimes-are-certified-components, operators-and-tenant-portability) are to be **folded into this numbered
series** as they are formalized.

> When migrating a legacy ADR: read the AirOS original, rewrite it in AirawatOS terms, place it here under
> its **same number**, and mark the AirOS original *Superseded by AirawatOS ADR-NNNN*.
