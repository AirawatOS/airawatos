# ADR-0172 — Information exchange networks: offers, scoped grants and shared reference registries

**Status:** Accepted (2026-12-10) — owner approved 2026-12-10; build started.
**Related:** ADR-0138 (network roles and capabilities), ADR-0140 (listings), ADR-0143 (the Networks app), ADR-0144
(participation credentials, local verification), ADR-0149 (interaction evidence), ADR-0151 (organisation roles),
ADR-0161 (systems, bindings, operations), ADR-0164 (specifications); network patch N34 (domain owners decide);
the network's Data Exchange (`data.offering`, `/v1/data-requests`, offering-scoped grants).
**First instance:** BM³S — Bharat Multi Modal Mobility Stack: the **BM³S Sandbox** network, governed by the **BM³S Consortium**, on staging (ids `bm3s`; `³` is shown, never used in ids).

## Context

The BM³S Consortium wants an open sandbox where organisations exchange mobility information: some make it available
(Mobility Information Providers, MIPs), some use it (Mobility Information Users, MIUs), many do both. The consortium
governs the sandbox and its standards; it does not prescribe use cases. Owner requirements (2026-12-10):

1. Joining is approved by the consortium's administrator.
2. **Joining the network does not open anyone's data.** A user still needs permission from each provider.
3. Permission is **narrow and checkable**: Chennai may want — and may be allowed — only Chennai data, for a stated
   period, for a stated purpose.
4. Jurisdictions, time periods and similar terms must be **standard across the network**, so an offer, a request and a
   grant mean the same thing to everyone: shared registries on the network.
5. No payments now; the terms of an offer are recorded, not settled.
6. Later: a confidential computing environment where one party's data and another's algorithm produce an agreed
   output for a third (separate ADR).

What exists today:

| Need | Exists | Gap |
|---|---|---|
| A network with roles, membership approval, members holding several roles | ADR-0138/0143, Networks app | — |
| The information types and their owner | governed record types; the domain owner decides (N34) | — |
| A provider says what it offers | `data.offering` (title, schema, `jurisdiction`, `access_mode` request/open/consent, refresh, sample) | global, not on a network; jurisdiction is free text |
| A user asks; the provider decides | `/v1/data-requests` → the provider's administrator approves → a signed grant pinned to the offered schema and bound to the requester | the request names a *component*, not an organisation; the decision is an API call, not a Task Inbox task; the grant covers the whole type |
| A grant limited in time | governed grants carry `valid_from` / `valid_to` | not on Data Exchange grants |
| A grant limited to rows (Chennai only, Jan–Mar) | — | **missing** |
| Shared reference lists everyone uses | shared types readable by every organisation (K-ib2) for the platform steward only | **missing for a network / domain owner** |
| Evidence of each exchange | receipts (ADR-0149) for listings | not for data reads |

## Decision

### 1. An information exchange network is an ordinary network, configured

No per-network code. A network becomes an information exchange network by configuration:
- **roles** that *provide* or *use* information types (ADR-0138) — for BM³S, **MIP** and **MIU**; one member may
  hold both;
- **membership approved by the network's administrator** (BM³S: the consortium's administrator);
- a **domain** owned by the network's governing organisation (BM³S: `mobility`, owned by the consortium), whose
  governed **information types** say what can be exchanged; new types are requested from and decided by the domain
  owner (N34).

### 2. Membership opens nothing

Being a member gives discovery only: a member sees the network's offers and the shared registries. **No information
is readable by another member without a grant from its provider.** This is the default and cannot be configured
away; "open" information is an offer whose access mode is *open* — the provider's choice, per offer.

### 3. Shared reference registries, owned by the domain owner

The domain owner publishes reference registries that every member reads and nobody else edits. They are governed record
types marked **shared on the network**: readable by every member, written only by the domain owner, versioned, never
deleted (retired instead). Offers, requests and grants refer to them **by code**. BM³S starts with:

| Registry | Contents | Source |
|---|---|---|
| **Jurisdictions** | country → state → district → city/ULB → zone, each with a stable code, name (en + regional), parent, boundary (GeoJSON), valid from/to | Local Government Directory (LGD) codes where they exist; network codes for city zones |
| **Zone systems** | named zone sets per city (e.g. Chennai traffic analysis zones v2024) with each zone's boundary and its jurisdiction | the planning authority that maintains them, published by the domain owner |
| **Time conventions** | time zone (IST), period forms (ISO 8601 intervals), resolutions (15 min, hour, day, month), day types (weekday, weekend, holiday) and the holiday calendar per state | ISO 8601 + published holiday lists |
| **Modes** | bus, metro, suburban rail, auto-rickshaw, taxi, two-wheeler, walk, cycle, … with codes | aligned to GTFS route types where they overlap |
| **Information types** | the governed types themselves (road network, traffic speed and flow, transit schedules, OD matrices, …), each mapping to an existing standard where one exists (GTFS / GTFS-Realtime, GBFS, DATEX II / OpenLR) | the domain owner |

A code that is not in the registry is refused wherever a registry code is expected.

### 4. An offer says what, where, when and on what terms

A provider publishes an **offer** on the network (the existing `data.offering`, moved onto a network and extended):
information type; **jurisdictions** (registry codes, at any level); **time coverage** (from/to, or rolling); **resolution**
(registry); refresh frequency; **access mode** — *request* (the default), *open*, or *consent*; **terms** — free text plus a
kind (*public interest*, *agreement*, *research*, *commercial — not settled here*); a sample. Only a member whose role
provides that information type may offer it.

### 5. A request names an organisation, a purpose and the slice it wants

A member whose role uses the information type requests access from the offer: **its organisation** (not a component),
the **purpose** (free text + a purpose kind), and the **slice** — jurisdictions, time window and resolution, each within
the offer's. The request goes to the provider as a **Task Inbox task** for the role the provider chose to decide data
requests (reuse: service workflow → case → task; ADR-0151 roles).

### 6. A grant is the provider's decision, and may be narrower than the request

The provider approves, narrows or refuses. An approval issues a **signed grant**:
grantee organisation, information type, **jurisdictions**, **time window of the data**, resolution, **purpose**,
**valid from/until** (when the grant itself may be used), the offer and terms it rests on, and who decided. Narrowing is
normal: "Chennai only", "2025 onward", "monthly, not daily". A refusal carries a reason. The provider can **revoke** a
grant at any time; revocation is immediate.

### 7. Every read is checked against the grant, at the provider

- **Provider on AirawatOS:** the kernel enforces the grant on every cross-organisation read: the type, and a **row
  condition** derived from the grant — the record's jurisdiction code is within the granted ones (a parent code covers
  its children), and its time falls within the granted window. Rows outside are not returned. Records of an
  information type must therefore carry a jurisdiction code and a time (the type's definition says which fields).
- **Provider outside AirawatOS:** the provider verifies the grant locally (signature, grantee, validity, not revoked —
  ADR-0144 decision 5) and applies the same slice; the participant SDK does it.
- An expired, revoked or out-of-slice read is refused with the reason.

### 8. Every exchange leaves evidence

Each grant decision and each read under a grant produces a receipt for both parties (ADR-0149): who read what slice,
when, under which grant. The provider sees who uses its information; the user can show what it relied on.

### 9. Confidential computation is a separate decision

The confidential computing environment (data from one party, an algorithm from another, an agreed output for a third,
neither input disclosed) builds on these grants — the data provider grants the computation, not the user — and is the
subject of its own ADR.

## Consequences

- Any information exchange network (mobility, health, agriculture) is set up with no code: roles, a domain, its
  information types and registries, offers, grants.
- "Joining doesn't open data" is enforced by the kernel (AirawatOS providers) and by local verification (others), not
  by convention.
- Information types must carry jurisdiction and time fields to be grantable by slice; types without them can be
  granted only whole.
- Build (each a spec change first, ADR-0164): network-shared registry types writable only by the domain owner (kernel
  + network); `data.offering` on a network with registry-coded jurisdictions and time coverage (network); organisation
  requests with purpose and slice, decided as a Task Inbox task (network + app host); grants with jurisdiction, data
  window, purpose and validity (network); the row condition at the kernel's cross-organisation read (kernel); receipts
  for reads (network); the Networks app screens for offers, requests and grants.

## Demonstration (BM³S sandbox, staging)

1. The consortium's administrator approves CUMTA (MIU), a simulated Chennai transit operator (MIP) and a simulated
   Bengaluru traffic provider (MIP).
2. CUMTA sees both providers' offers — and reading either is **refused** (no grant).
3. CUMTA requests Chennai traffic speeds, 2025–2026, 15-minute, purpose *network planning*. The Chennai provider grants
   **Chennai only, 2026 only, hourly** — narrower than asked.
4. CUMTA reads: only Chennai rows, only 2026, hourly. Asking for Bengaluru rows or 2025 is refused with the reason.
5. The provider revokes; CUMTA's next read is refused. Both sides hold receipts for every step.
