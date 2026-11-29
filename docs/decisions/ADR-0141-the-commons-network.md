# ADR-0141 — The commons network: operators, domain owners, component publishers and tenants

**Status:** Proposed
**Date:** 2026-11-23 (amended 2026-11-29: registering an organisation from the home page)
**Related:** ADR-0038 (the network as standards body), ADR-0094 (component stewardship), ADR-0106 (development and
production governance), ADR-0116 (participants and membership), ADR-0129 (organisations run networks), ADR-0137
(participants without AirawatOS), ADR-0138 (network roles and capabilities).

## The problem

AirawatOS began with one network: Airawat governed it, cities joined it, and "Join" meant joining that network. Since
ADR-0129 every tenant can run its own networks — the Ministry of Labour runs eShram, a city may run one for its water
services — and organisations outside AirawatOS can take part in them. "The network" no longer names one thing, and
three questions have no clear owner:

- **Who may host AirawatOS?** Tenants already choose a host operator when they join, but how an operator becomes one
  that tenants may choose is not defined.
- **Who decides what a record type means?** Schemas, credential types and listing types live in one catalogue, but
  anyone who can publish can publish into any domain.
- **Where do shared things live?** The component marketplace, the governed vocabulary and the directory of
  organisations and keys are shared by every network, yet nothing says who runs them or how one takes part.

## Decision

1. **The commons is a network, run by the Airawat steward.** It is the one network about the platform itself — who may
   host it, define its vocabulary and publish components — not about citizens or services. It uses the same mechanism
   as every network (membership, roles, approval — ADR-0138). It is not a root that other networks hang from: eShram and
   every other network are independent of it and use only its vocabulary and directory.

2. **The commons holds what everyone shares:**
   - the **governed catalogue** — record types, credential types, listing types and interfaces: what makes networks
     interoperable;
   - the **component marketplace** and certification: what makes components reusable by every tenant and network;
   - the **directory** of operators, tenants and their keys: the trust anchor.

3. **Roles on the commons network:**

   | Role | May do |
   |---|---|
   | **Operator** | host tenants — start them, run them, keep their data |
   | **Domain owner** | own the record types in a domain: publish and version them, review requests for new types and fields |
   | **Component publisher** | publish certified components to the marketplace |
   | **Tenant** | use the catalogue, marketplace and directory; run its own networks |
   | **Steward** | run the commons: approve roles, run the catalogue and certification |

4. **Operators.** An organisation that wants to host AirawatOS installs it on its own infrastructure, registers on the
   commons network (its domain and keys, proving the domain is its own), and passes certification — the conformance
   suite run against its installation (security, isolation, the core services). The steward then approves it in the
   Operator role, and it is listed for organisations choosing where to be hosted, with what they need to choose: region,
   where data is kept, support. An operator that fails re-certification or leaves is delisted; its tenants can move.

5. **Tenants choose where they are hosted.** An organisation joining AirawatOS picks an operator from the list; on
   approval its tenant is started on that operator's installation and registered in the directory with its keys. The
   commons itself runs no tenant workloads.

6. **Domain owners.** An organisation claims a domain — a prefix of record types such as `hr`, `health` or `water`, or
   part of one such as `hr.platform_work` — and shows its mandate (the Ministry of Labour for worker records). The steward
   checks the mandate and any overlap and approves it in the Domain owner role for that domain. The domain owner decides
   what is in its domain; the steward makes sure it goes in properly — every published type is versioned and signed by
   the catalogue, so everyone can trust it. Networks and tenants ask for new types through the domain's request process.
   Until a domain has an owner, the steward owns it.

7. **One marketplace.** There is one marketplace, in the commons. A network does not have its own; it may recommend or
   require certified components to its members — a filtered view of the same marketplace.

8. **Networks cross operators.** A network is run by one tenant on one operator, but its members may be tenants on any
   operator or organisations outside AirawatOS. Trust comes from the commons directory and from signed records, not from
   sharing an installation.

9. **Four ways in.** The public entry points are: bring your organisation onto AirawatOS (choose an operator); find a
   network and join it; host AirawatOS (become an operator); own the standards for your sector (become a domain owner) —
   and, for developers, publish components.

## Consequences

- "Join" no longer means one thing; each way in names what is being joined.
- Hosting becomes open to any certified operator, and tenants can choose — and change — where their data is kept.
- Sector bodies own their vocabulary, so the catalogue scales beyond what one steward can judge.
- Existing networks (eShram) are unaffected: they already use the catalogue and directory.

## Open questions

1. **Federation of commons.** Whether several commons (for example per country) can recognise each other's catalogue
   and directory.
2. **Moving a tenant between operators** — the export, transfer and re-keying process.
3. **Operator certification** — the exact suite, how often it re-runs, and who may audit.
4. **Disputed domains** — two bodies claiming the same domain.

## Amendment (2026-11-29): registering an organisation from the home page

**The problem.** On staging there was no working self-service way to create an organisation:

- The home page's *Bring your organisation* opened the join form for the first network in the list (a book club with
  no member types), so the form could not be completed.
- Joining the commons as a *Tenant* from that form created only a login in a shared participant portal — no
  organisation, no website, no apps.
- The older join API that did create an organisation had no form any more, and created its administrator login
  **without a password**.
- The contact email's verification was enforced only by the page, not by the network.
- A temporary password marked "change at first sign-in" was never actually forced to change.

**Decisions.**

11. **Becoming a tenant of the commons creates the organisation.** The commons' *Tenant* application asks for the
    organisation's name, a short id (`/t/<id>`), the administrator's username and a contact email confirmed by a
    code. When a commons steward approves it, one step creates the organisation (signed record, its own key, on the
    applicant's chosen operator), its commons membership and participation credential (ADR-0144), and its
    administrator login.
12. **No organisation starts without a password.** The administrator login is created with a temporary password
    that must be changed at first sign-in; the new password is chosen by the administrator and known only to them.
    The same rule applies to every temporary password the platform issues (participant portals included).
13. **The network checks what the page checks.** A web-form application is accepted only with a contact email
    verified within the last 30 minutes; the short id must be free and well-formed.
14. **The home page leads to the commons.** *Bring your organisation* opens the commons' join form; joining any other
    network remains a separate step an existing organisation takes from its Networks app.
15. **Approval is a steward's decision**, made by a named person in Networks → Membership and recorded with who and
    when (decision 7). The approver sees the temporary password once, to pass on; in production it is sent to the
    verified contact email instead.

| Before | After |
|---|---|
| *Bring your organisation* → a form that cannot be completed | → the commons' Tenant form |
| Approving a Tenant creates a portal login | Creates the organisation, its membership and its administrator |
| Administrator login without a password | Temporary password, changed at first sign-in |
| Email verification only in the page | Checked by the network |
| "Must change" ignored | Enforced at sign-in |

**Acceptance tests.**
- From the home page, an applicant files a Tenant application with a verified email; without verification it is refused.
- A steward approves it; `/t/<id>` exists, the organisation is a commons member, and its administrator can sign in
  only after replacing the temporary password.
- A taken or malformed short id is refused at application.
