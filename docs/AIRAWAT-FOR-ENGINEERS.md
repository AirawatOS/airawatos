# Airawat for engineers

**Draft v0.2 · 30 November 2026.** The technical companion to [Airawat in plain words](PRIMER.md). Read the
primer first; this document maps its plain-language ideas onto the system's actual parts.

AirawatOS helps public institutions **serve, work, decide and coordinate as one**, on two foundations — **Zero
Trust** and **AI any organisation can use without code** — built as five layers with two bands across them. The
canonical architecture view is [ontology §1.1](ontology.md); the [introduction](introduction-to-airawat.md) explains
it at length.
Definitions: [Glossary](specs/GLOSSARY.md). Normative rules: [Specifications](specs/README.md).

---

## 1. Plain words → system terms

| Primer says | System term | Where it's specified |
|---|---|---|
| shared register | **Kernel** (registry + broker) | REGISTRY |
| login pass | **token** (identity only: iss, sub, tenant, aud, exp) | FOUNDATIONS FND-1 |
| data-sharing permission | **CapabilityGrant** | NETWORK NET-9, ADR-0127 |
| authorised officer | **RoleAssignment** (platform / tenant / network scope) | FOUNDATIONS §3, ADR-0122 |
| your permission | **Consent** | ACCOUNT DEBT-A7, ADR-0125 |
| the two permissions | **two-key rule** (grant + consent for personal data) | FOUNDATIONS §3 |
| reasons on file | **decision record** | DECISION |
| tamper-proof log | **audit chain** (hash-chained, signed) | REGISTRY REG-12 |
| your agency's space | **tenant** | PLATFORM |
| shared space for agencies | **Network** (e.g. Urban Network) | NETWORK |
| the agency that starts a shared space | **governing tenant / Network host** | NETWORK NET-2, ADR-0128 |
| register as a member / member ID | **participant registration / participant ID** (role, keys, conformance status) | PARTICIPANT PTC-1, FEDERATION |
| pass the checks for your role | **per-role conformance before activation** | PARTICIPANT PTC-11 |
| three ways to join | **member modes**: hosted tenant · own AirawatOS installation · own system + SDK | ADR-0128 |
| set up Airawat (with connection built in) | **participant node** (an installation joining remote Networks) | PLATFORM, FEDERATION |
| connection kit | **Participant SDK** | PARTICIPANT PTC-12 |
| account address (`meera@metro`) | **account handle** | ACCOUNT ACC-2 |
| document locker | **wallet** | ACCOUNT ACC-6, ACC-W1–ACC-W4 |
| tools and models | **components**: drivers, connectors, engines, apps | COMPONENT |
| approved AI providers | **capability gateway** + provider catalog | PLATFORM PLT-16–PLT-21 |
| self-declared | **self-asserted fact** (wallet-signed, labelled) | POLICY POL-2 |
| challenge a decision | **contest** | DECISION DEC-11 |
| budget for relief | **funding envelope** | OFFERINGS OFF-6 |
| payment system | **payment rail** (records only; money moves on rails) | OFFERINGS OFF-8 |
| serve · work · decide · coordinate | the **four use cases**: unified service delivery · execution workbench · decision intelligence · trusted ecosystems | ontology §1.1 |
| trust nobody by default | **Zero Trust**: authenticated, tenant-scoped reads; brokered writes within certified permissions; no organisation-wide service logins; signed consequential acts | FOUNDATIONS, ontology §1.1 |
| AI for everyone, no programmers | studios + hosted models via the **model gateway**; the AI proposes, a person decides | ADR-0029, ADR-0155 |
| the building: five floors, two lifts | the **architecture layers** (Infrastructure, Data, Platform, Intelligence and action, Access) and the **Network** and **Components and Marketplace** bands | ontology §1.1; §2 below |
| set up a service without programmers | **Service Studio** → a service definition run by the shared **Declarative Service** | ADR-0139 amendment |
| the office's own website | `/t/<org>` public pages; read today via `<org>-public`, target: **declared public data** | ADR-0156 |
| the assistant | **converse engine** (website assistant, form help, voice) | ADR-0155 |
| the right officer picks it up | case step addressed to a role; **pick up / release / reassign**; step done under the officer's own role | ADR-0152, ADR-0147 amendment |
| an organisation registers itself | commons **Tenant application** → approved → tenant + administrator (temporary password, must reset) | ADR-0141 amendment |
| the shared catalogue | the **Marketplace**: publisher-signed listings (`network.certified_component`), certificates, installs | ADR-0150 |
| sense and check | records carry `prov`, `confidence` and freshness | ADR-0041, ADR-0157 |
| fill in gaps · predict · find hotspots | interpolation and model **engines**; `planning.hotspot` (proposed) | ADR-0157 |
| build, repair or move | `asset.item`, `asset.location` (proposed); dispatches and works | ADR-0157 |
| fast loop · slow loop | **operational** loop (dispatch, hours) · **capital** loop (proposal → project → works, years) | ADR-0157, ADR-0071 |

---

## 2. The layers

There are two views of layers, and they answer different questions.

### 2.1 The architecture layers (what the platform is made of)

The canonical view (ontology §1.1): five layers, two bands across them, two foundations under everything, and the
four use cases on top. Where each lives in the system:

| Layer / band | What it is in the system |
|---|---|
| **Infrastructure** | Postgres (with `pg_stat_statements`), Vault, containers, the TLS edge; stores by workload (ADR-0154) |
| **Data** | the Kernel **registry**: governed, bitemporal, attributed record versions with `prov` and confidence; blob storage (Kernel-only); schemas from the governed vocabulary |
| **Platform** | Kernel authorisation and **broker**; the **identity** service (realms, tokens); the **App Host** (sessions, `/bridge/*`, public pages); scheduler, runtime manager, event relay, **model gateway**; cases, workflows and Tasks (`platform.workflow`, `platform.task`, lifecycle engine) |
| **Intelligence and action** | components: drivers, interpolation and model engines, hotspot engines, advisors; the **decision service** (`governance.decision`); project, finance, fund-flow and works engines (the city loop, §3) |
| **Access** | `/t/<org>` pages and member sign-up; apps (sandboxed, served by the App Host); the **converse engine**; the embed **Client SDK**; APIs |
| **Network** band | the **Network service**: the commons, the governed vocabulary (record types, roles, interfaces), the directory and keys, memberships and network roles, participation credentials and status lists, listings, custodians (ADR-0138 to ADR-0149) |
| **Components and Marketplace** band | `components/` (drivers, connectors, engines, models, apps, skills, **solutions**); Service Studio and the other studios; publisher listings, certificates and installs (ADR-0150) |
| *Foundation:* Zero Trust | the request path in §2.2 — every layer verifies for itself |
| *Foundation:* AI without code | the model gateway (platform-hosted models, sensitive conversations routed in-house), the converse engine, the studios |

### 2.2 The request path (how every request is checked)

Every request passes through these layers. Each verifies for itself; none trusts that "upstream already
checked". This is the Zero Trust foundation in practice.

```text
 INTERNET
   |   security group: 80/443 only
 +----------------------------------------------------------------+
 | PERIMETER      TLS edge -> nginx (App Host, public pages only)  |
 +----------------------------------------------------------------+
 | APPS / DOORS   resident apps, agency portals, dashboards        |
 |                (Client SDK); App Host = messenger + sessions     |
 +----------------------------------------------------------------+
 | IDENTITY       login -> token (identity only); audience-bound;  |
 |                external issuers scoped to their own tenant      |
 +----------------------------------------------------------------+
 | DECISION       identity + RECORDED roles / grants / consent     |
 |                -> allow/deny + decision record; fails closed    |
 +----------------------------------------------------------------+
 | GOVERNANCE     Platform (tenants, policy, providers) · Network  |
 |                (members, grants, marketplace) · Offerings ·     |
 |                Policy                                           |
 +----------------------------------------------------------------+
 | SERVICES       capability gateways (notify, model, payment,     |
 |                proofing); scheduler, automation; every internal |
 |                endpoint requires an audience-bound service token|
 +----------------------------------------------------------------+
 | KERNEL         registry (versions, signatures, provenance,      |
 |                bitemporal history) + broker (component access); |
 |                the only door to facts and files; domain-blind   |
 +----------------------------------------------------------------+
 | STORAGE        Postgres (least-privilege role per service),     |
 |                blob storage (Kernel-only), Vault (secrets, keys)|
 +----------------------------------------------------------------+
```

---

## 3. The city loop in system terms

The Intelligence-and-action layer, as the primer's ten steps (ADR-0157):

| Step | System today | Proposed (ADR-0157) |
|---|---|---|
| Sense and check | ~50 drivers; `prov` + `confidence` on records; coverage-qa | freshness on every source; stages flag stale or low-confidence inputs |
| Interpolate | station-interpolation, cell-indexer, ward H3 map | uncertainty carried forward |
| Predict | flood-risk, weather-forecast, PM2.5 model, crowd flow | every prediction scored against observation |
| Find hotspots | hotspot-detection, heat-hotspot, water-hotspots, gap engines, quality of life | `planning.hotspot`: current or predicted, horizon, evidence |
| Recommend, decide | flood-advisor, air-diagnosis, city-intelligence, evidence-gap recommender; decision service | approved → **dispatch** (operational) or **proposal** (capital) |
| Plan and fund | proposal drafter, project engine, finance engine (`finance.post`), fund-flow, funding engines | proposals cite hotspots |
| Execute | public-expenditure works types; Tasks; field reports | `works.*` gain `project`; bills charge the project budget; dispatch tasks |
| Assets | `geo.road`, `geo.road_segment` only | `asset.item`, `asset.location`, condition and maintenance |
| Serve | services, website, assistant; water and waste consoles | asset operations logged against the hotspot; requests on assets |
| Measure | effectiveness engine, results ledger, Service Intelligence | outcome recorded against the hotspot |

Packaging: three certified solutions — City Intelligence, City Operations, City Works and Finance — generic, on
officer roles and Tasks, with signed consequential acts.

---

## 4. One request, traced

The Disaster Authority's flood-risk engine reads the Neighbouring Municipality's drain levels:

```text
 engine (component)
   | run token = manifest declaration ∩ runner's authority
   v
 Kernel broker
   | verify run token
   | look up CapabilityGrant: Disaster Authority may READ drains.reading
   |   from Neighbouring Municipality in this Network? recorded via the
   |   governance path (provenance), live, in scope?
   v
 allow -> records returned; access recorded (decision record / aggregate per DEC-10)
 deny  -> refused; refusal recorded
   |
   v
 engine output written as a new record, with provenance:
   inputs (pinned versions), model id + version, who ran it
```

An administrative action follows the same pattern through the Network service: App Host forwards the user's
token → Network service verifies it and checks the recorded role → writes via its own service identity,
noting who it acts for → Kernel verifies, stores the signed version, appends to the audit chain.

---

## 5. Federation: hosting and joining Networks

Every AirawatOS installation is both a **Network host** and a **participant node** (ADR-0128):

```text
     INSTALLATION A (e.g. state)                    INSTALLATION B (e.g. a city)
 +-----------------------------------+          +-----------------------------------+
 | tenant: Urban Dept                |          | tenant: City Corp                 |
 |   governs METRO URBAN NETWORK  ---+-- hosts  |   governs CITY SERVICES NETWORK --+-- hosts
 |   (registry, directory, grants)   |          |                                   |
 | tenant: Water Board -> member     |          | tenant: Ward Office -> member of  |
 |   of Metro (mode 1, hosted)       |          |   Metro from B (mode 2)           |
 +-----------------------------------+          +-----------------------------------+
                 ^
                 |  mode 3: own system + Participant SDK (e.g. a transport company)
```

- **Hosting:** any tenant holding `network.creator` creates a Network and becomes its governing tenant; the
  Network's registry, directory and grant decisions live on that installation. An installation hosts zero
  or more Networks.
- **Joining:** register in the hosting Network's registry (participant ID, roles, public keys), then pass the
  conformance suite for each role before activation. A Network never creates tenants, logins or participant
  systems — with one exception: the **commons** approves a *Tenant* application by creating the tenant, its
  administrator (create-only, temporary password, must reset) and its read-only public login (ADR-0141 amendment).
- **The commons:** the network every organisation joins first; it holds the vocabulary, the directory and keys,
  and the Marketplace. Domain networks (for example eShram) add their own roles and policy; members hold signed
  participation credentials and verify each other locally (ADR-0144).
- **Cross-installation trust:** requests are signed with registered participant keys; each installation's
  home issuer is trusted only for its own participants (FEDERATION; FND-15). The directory of Networks / root
  of trust is deferred (FEDERATION FED8).

---

## 6. Components

- **Kinds:** drivers (ingest from sensors/systems), connectors (outside services), engines (analysis),
  apps (presentation), skills.
- **Manifest:** declares reads, writes, files, egress hosts, named secrets, required capabilities,
  resources. A component never exceeds it.
- **Run token:** declaration ∩ the authority of whoever ran or scheduled it.
- **Isolation:** no network unless declared; quotas; no platform credentials; secrets delivered by name.
- **Private lane:** build and run inside your own tenant with the right role; no certification.
- **Sharing:** always via certification; installing admin consents to declared access; marketplace listing
  needs the Network's contribute grant and listing checks.
- **Solutions:** a pinned graph of components, installed in one step from the Marketplace (installing fans out to
  every member). A studio-built service is a definition run by a shared engine (Declarative Service), so an
  organisation adds services without code.
- **Marketplace (target, ADR-0150):** the publisher owns and signs each listing; certifiers sign certificates
  bound to a package digest, under mandates; marketplaces present; the installer checks against its own policy.

---

## 7. Keys and secrets

| Key / secret | Purpose | Where |
|---|---|---|
| Identity issuer key | signs tokens | Vault transit |
| Kernel signing key | signs record versions | Vault transit |
| Audit key | signs the audit chain | Vault |
| Participant keys | sign credentials and messages | per participant |
| Network keys | sign each network's policy, status list and participation credentials | Vault, one per network |
| Organisation keys (hosted) | sign an organisation's listings, offers and acts | App Host files today; target Vault, plus the acting official's key on consequential acts (ADR-0147) |
| Service principal passwords | mint short-lived service tokens | Vault (kv) |
| Database role passwords | least-privilege DB access per service | Vault (kv) |
| Run tokens | component credentials | issued once; to be stored as hashes only |

Target for "secret zero": Vault unlocked by the server's cloud identity, never a stored root token.

---

## 8. Where to go next

- Rules: [Specifications index](specs/README.md)
- Gaps between rules and code: `docs/consolidation/DEBT-REGISTER.md`
- Tests: `docs/conformance/PLAN.md`
- Running it: `docs/operator/OPERATOR-GUIDE.md`, `docs/operator/INSTALLER.md`
- The architecture view: [ontology §1.1](ontology.md) · the city loop: ADR-0157 · public data: ADR-0156
