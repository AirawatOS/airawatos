# ADR-0176 — Delegated authority: role grants as signed credentials the network can verify

**Status:** Accepted (owner, 2026-12-11) — open questions decided the same day (below); D1 and D2 built on staging.
Amendment 1 (three ways to release a component) accepted the same day.
**Date:** 2026-12-11
**Related:** ADR-0144 (participation credentials, organisation keys in the directory, status lists, local
verification), ADR-0147 (mandates and intake grants), ADR-0150 (publishers, certifiers, listings), ADR-0151
(organisation roles, shared roles, role mapping), ADR-0113 (Studio roles), ADR-0163 rule 6 (no borrowed identities),
ADR-0158 (environments), N34 (domain owners decide), PQ-354 (the Studio tutorial as `yash`).

## The problem

An organisation's administrator gives a person a role — `yash` in `airawatdeveloper` holds `studio.project-manager`
— and that person then acts on the network: files a record type for its domain owner, publishes a component, asks for
a Marketplace listing. Today (checked in the code, 2026-12-11):

- **The grant is not verifiable outside the organisation.** A role grant is a plain `governance.role_grant` record in
  the organisation's registry. The network cannot tell who issued it, or whether it still stands.
- **So the platform borrows identities instead.** Studio files record-type and interface requests **as the steward**
  ("on behalf of yash"), and publishes components, runs project tests and publishes projects **as `devrick`** —
  whoever clicks. 17 code paths do this. The network records the wrong actor, checks the wrong person's rights (the
  steward's are wide), and every developer's publishing depends on one demo account. This breaks ADR-0163 rule 6.

Owner direction (2026-12-11): *the tenant administrator issues grants to the user; the user uses those grants to
publish; the network and the Marketplace verify that the grants were issued by the tenant administrator, and allow or
refuse the action.*

## Decision

### 1. A grant is a signed credential

When an organisation's administrator grants a role (Org Setup, Studio *Team & roles*, the assistant), the organisation
issues a **grant credential**, signed with the **organisation's key** (the key ADR-0144 publishes in the directory):

| Field | Meaning |
|---|---|
| `issuer` | the organisation (its directory identifier) |
| `subject` | the person, `user://<organisation>/<name>` |
| `role` | the role granted (shared `<domain>.<role>`, or the organisation's own role mapped to one — ADR-0151) |
| `scope` | optional: projects, domains, org units, jurisdiction |
| `granted_by` | the administrator who granted it, and when |
| `valid_from`, `valid_until` | short-lived (30 days), **renewed automatically** while the grant stands |
| `status` | an entry in the organisation's **grant status list** (ADR-0144 §4) |

- **Only an administrator of that organisation can cause the organisation's key to sign a grant.** The administrator's
  own authority is the organisation's administrator role from its identity provider — the root of the chain.
- Withdrawing a role marks the credential **revoked** on the status list at once; renewal stops.
- The `governance.role_grant` record stays the organisation's working copy; the credential is what others verify.
- Organisations hosted by the platform have their key held for them (as hosted signing does today); an organisation
  that runs its own systems signs with its own.

### 2. The person acts as themselves and presents the grant

Every act on the network or the Marketplace carries:

1. **the person's own sign-in token** (issued by the identity service, naming them), and
2. **the grant credential(s)** the act relies on.

For people using the platform's apps, the app-host attaches both from the person's session automatically — the person
does nothing extra. **The host never signs in as anyone else** to do it.

### 3. The network verifies the chain, then applies its rules

For each act, the network (and the Marketplace, and any member verifying locally — ADR-0144 §5) checks:

1. the token is valid and names the person;
2. the grant names the same person, is signed by the organisation's key (directory snapshot), is within its dates,
   and is not revoked (status list);
3. the organisation's **participation credential** allows it to do this kind of thing on this network (ADR-0144);
4. the **network's published rules** allow that role, in that kind of organisation, to do this act.

The rules are published data (extending the network policy, ADR-0144 §3), for example:

| Act | Role needed (granted by the organisation) | Organisation must be | Then |
|---|---|---|---|
| Publish a component into one's own sandbox | `studio.developer` (or any Studio role) | the component's home, development | allowed |
| File a record type / interface / role request | `studio.project-manager`, `studio.product-manager`, `studio.business-analyst`, or administrator | a member | the **domain owner decides** (N34) |
| Ask for a Marketplace listing | `studio.project-manager`, `studio.product-manager`, or administrator | a **publisher** — not a development organisation (ADR-0163) | the organisation's administrator decides, then the listing is signed by the organisation |
| Certify | a certifier role under a **mandate** (ADR-0147, ADR-0150) | an accredited certifier | allowed within the mandate |

A failed check is refused with the reason ("this grant was withdrawn on …", "a development organisation cannot list on
the Marketplace").

### 4. What is recorded

Every act records **the person**, **the grant it relied on** (id, issuing organisation, the administrator who granted
it) and the result. "Who did this, and on whose authority?" has one answer, from the record alone.

### 5. Live checks for high-impact acts

Listing on the Marketplace, certifying and decisions by a domain owner are marked *live* in the policy (ADR-0144 §6):
the verifier also asks the organisation's status endpoint at the time of the act, so a just-withdrawn grant cannot be
used even before the cached status list refreshes.

### 6. No borrowed identities

All 17 paths that sign in as the steward or as `devrick` change:

- **Acts** (record-type and interface requests, component publish, project test and publish, document publish,
  contributions) run as the signed-in person with their grant (§2).
- **Reads** the host needs for itself (catalogue, bindings, aliases, specs) use the host's **own read-only service
  account**, never a person's or the steward's.
- The demo account `devrick` becomes an ordinary developer; nothing depends on it.

## What does not change

- Domain owners still decide vocabulary (N34); organisations' administrators still decide Marketplace requests; certifiers
  still certify under mandates. This ADR changes **how authority is proven**, not who holds it.
- Inside an organisation, the app-host keeps checking roles as today; the signed grant is for acts that leave the
  organisation.

## Build

| Stage | What | Where | Days |
|---|---|---|---|
| D1 | Grant credentials: issue on grant (organisation key), renew, revoke + organisation status list; a sweep issues credentials for every current grant | staging | 3 |
| D2 | App-host: act as the signed-in person — attach token + grant; remove the steward/`devrick` sign-ins from acts; host read-only service account for reads | staging | 3–4 |
| D3 | Network + Marketplace: verify the chain (§3) and record the grant (§4); published rules table; refusals with reasons | staging | 3 |
| D4 | Live checks for listing, certifying and domain-owner decisions (§5) | staging | 1–2 |
| D5 | Proof: as `yash` — publish a component, file a record type, request a listing (refused: development organisation) — each recorded as yash with the grant | staging | 1 |

## Acceptance tests (each must fail safely)

- A person without the grant is refused; with it, allowed — and the record names them and the grant.
- A grant signed by another organisation's key, a forged or altered grant, an expired grant, or a revoked one: refused.
- Withdrawing a role in Org Setup stops the next act at once for live acts, and within the status list's refresh for others.
- ~~A development organisation cannot obtain a Marketplace listing, whatever roles its people hold.~~ Superseded by
  Amendment 1 (B): a development organisation may submit; its *builds* never run outside its sandbox, and installers get
  their own copies of the certified version.
- No code path signs in as the steward or as any person other than the one acting; `devrick` can be removed without
  breaking anyone else's publishing.

## Owner decisions (2026-12-11)

All three as proposed: grants live 30 days and renew automatically; roles held only in the identity provider get
grant credentials in the D1 sweep; the platform holds hosted organisations' keys for now, with the option to bring
one's own.

## Questions as asked

1. **Grant lifetime:** 30 days with automatic renewal (proposed)?
2. **Roles held only in the identity provider** (set up before Org Setup existed): issue grant credentials for them in
   the D1 sweep (proposed), or require the administrator to re-grant?
3. **Hosted organisations' keys:** the platform holds them (as for hosted signing) — acceptable for now, with the option
   to bring one's own key?

## Alternatives considered

- **The network reads the organisation's registry to check grants.** Rejected: it needs network access into every
  organisation, does not work offline, and gives no portable proof.
- **Keep borrowing identities, but label "on behalf of".** Rejected: the network still checks the wrong person's rights,
  and the label is only as trustworthy as the host that wrote it.
- **Put roles in the person's sign-in token only.** Kept for use inside the organisation, but not enough for the network:
  it proves what the identity provider says, not what the organisation's administrator granted, and cannot be scoped or
  revoked independently.

## Amendment 1 — three ways to release a component (Accepted, owner 2026-12-11)

**Owner direction (2026-12-11):** *1. A developer should be able to build and deploy locally without any restrictions.
2. A developer can certify the app and share it with others without publishing to the Marketplace. 3. A developer can
choose to publish to the Marketplace, which mandates certification.*

Today every Studio "Publish" goes to the network to be **certified** (checked and signed by the network) even when
the component is only installed in the developer's own development sandbox (verified 2026-12-11: yash's sandbox publish
ran two network publisher checks). That makes the network a gate on private work it has no stake in. The amendment
separates three steps, each with exactly the trust it needs:

| Step | What happens | Who signs | Who may | Who decides | Network involved |
|---|---|---|---|---|---|
| **1. Build and run locally** | Install the build in the developer's **own development organisation** and run it | the **organisation's own key** (an install record: which bundle, by whom) — no certification | anyone with a Studio role in that organisation (checked by the app-host, as today) | nobody — no approval | **no** |
| **2. Certify and share** | The network runs the certification checks and signs a certificate; the developer then **shares** the certified version directly with named organisations (no Marketplace listing) | the **network** (certificate) | a Studio role, presenting their grant (§2) | each **receiving organisation's administrator** decides to install it (install-as-grant: they see what it reads and writes) | yes |
| **3. Publish to the Marketplace** | Submit a **certified** version for a Marketplace listing | the network (certificate) and, once approved, the **organisation's key** (the listing) | any Studio role, presenting their grant (A) | the developer's **organisation's administrator**, then the **network's reviewer** (C) | yes |

### Step 1 — local, without gates

- **No certification, no approvals, no network.** The platform still runs the certification checks and shows the
  results as **advice** (so step 2 holds no surprises), but nothing is refused because of them.
- **The sandbox boundary stays.** A local install runs only inside its own development organisation, with the reach the
  kernel already confines development runs to (no other organisation's data, no Marketplace, no sharing). This
  boundary is what makes dropping the gates safe; "without restrictions" means *no gates*, not *no boundary*.
- The kernel accepts a local install **only** when the install record is signed by the organisation's own key (D1) and
  the target is that same organisation's development tenant. Any other target needs a network certificate.
- Record types and roles the developer drafts stay development drafts (ADR-0106, N27) — usable locally, never shared.

### Step 2 — certify and share

- **Certification is the network's** (one set of checks, one signature, one meaning: *these declarations were checked
  and this exact bundle is bound to them*). The checks are the same code in steps 1 and 2.
- **Sharing is a direct offer** to named organisations — no listing, no public catalogue. The receiving organisation's
  administrator sees the declared reads, writes, outbound hosts and secrets, and installs (or ignores) it. The share,
  the install and any withdrawal are recorded with the person and the grant (§4).
- A shared component can use only **governed** record types and roles (development drafts must first be proposed to
  their domain owner and approved).

### Step 3 — publish to the Marketplace

- A Marketplace listing **requires a valid network certificate** for that exact version; an uncertified version cannot
  be submitted.
- Submitting is a request (§3 rules table); the listing, once approved, is signed by the organisation (§3) and recorded (§4).

### Owner decisions (2026-12-11): A — any Studio role; B — development organisations may submit; C — the organisation's administrator, then the network's reviewer

The questions as asked:

- **A. Who may share and who may submit to the Marketplace?** Proposed: *certify and share* — any Studio role;
  *submit to the Marketplace* — any Studio role may submit, but see C.
- **B. Development organisations and the Marketplace.** The accepted §3 table and acceptance test (from ADR-0163) say a
  development organisation can never obtain a listing. Direction 3 says a developer can choose to publish.
  Proposed: a developer in a development organisation **may submit**; on approval the listing names the **publishing
  organisation** that owns it, and installing organisations get their own copies (ADR-0163 per-organisation copies) —
  i.e. ADR-0163's rule becomes "development *builds* never run outside the sandbox", not "development organisations never
  publish". Alternative: keep ADR-0163 as is — the developer submits, and the listing moves to a publisher organisation
  their organisation belongs to.
- **C. Who approves a Marketplace listing?** Proposed: first the **developer's own organisation's administrator**
  (consent to publish in its name), then the **network's reviewer** (standards body) for the listing.

### Build (replaces the D3 row's Marketplace part)

| Stage | What |
|---|---|
| D3a | Network: rules as data; verify the chain on requests (record type, interface, role, domain) and on certification; refusals with reasons |
| D3b | Step 1: organisation-signed local installs (kernel accepts them for the same development organisation only); Studio "Publish" becomes "Run in my sandbox" (no network) |
| D3c | Step 2: "Certify" and "Share with…" (direct offers; the receiving administrator installs) |
| D3d | Step 3: Marketplace submission requires a certificate; approvals per C |
