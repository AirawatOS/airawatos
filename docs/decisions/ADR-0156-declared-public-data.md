# ADR-0156 — Declared public data, enforced by the kernel

**Status:** Proposed
**Date:** 2026-11-29
**Related:** REGISTRY-v0.1 and the 2026-08 registry review (P0: the registry refuses unauthenticated reads), ADR-0136
(an organisation's members), ADR-0139 amendment (services belong to their organisation; applying on its own site),
ADR-0141 and its 2026-11-29 amendment (registering an organisation), ADR-0153 (Settings), ADR-0155 (the website
assistant), app-host patches 79, 90-94 and network N23b on staging.

## The problem

An organisation's public website (`/t/<org>`) — its services, the Ask assistant, member sign-up, the application form —
must read some of the organisation's records for visitors who are not signed in. The registry refuses unauthenticated
reads, so the platform reads them through a per-organisation login, `<org>-public` (no roles, no password, used only
server-side). On 2026-11-29:

1. **The login can read far more than is public.** The kernel lets any signed-in principal of an organisation read
   that organisation's records. `<org>-public` can therefore read everything the organisation holds — including
   applications (`civic.submission`) with applicants' personal details. What is actually served is decided by host code,
   not by the data.
2. **One code path away from exposure.** A bug, or a new feature that reuses the public login without care, would serve
   non-public records to anyone; nothing below the host would refuse.
3. **No one can see what is public.** There is no list of what an organisation publishes; only the host code knows.
4. **It must be provisioned per organisation.** 35 of 42 organisations on staging had none, so their sites showed no
   services; a newly registered organisation had none either (fixed by N23b and patch 94).
5. **It is used for things that are not public.** A signed-in member's own applications are read with it and filtered
   by the host (patch 92) — members are not registry principals yet.

## Decision

1. **An organisation declares what it publishes.** A governed record, `platform.publication_policy`, one per
   organisation, lists what anonymous visitors may read: record types, each optionally narrowed by a condition and a
   field list. Examples: `network.service_offering` where `site_status = listed`; `urban.fee_schedule`;
   `urban.document_type`; `platform.member_role` where `enabled`; `platform.publication` where `status = published`.
   The administrator sees and changes it in **Settings → Public website**; every change is recorded (who, when).
2. **Some publication is implied, and shown.** Listing a service on the website publishes its definition and the
   reference data it needs (its fee rules and document types); switching on member sign-up publishes the member roles'
   sign-up settings. Settings shows these implied entries beside the explicit ones, so the whole public surface is in
   one place.
3. **Record types say whether they may ever be public.** A governed type carries `sensitivity` already; a type marked
   `sensitive` (applications, identities, payments, tasks) can never be declared public — the policy is refused.
4. **The kernel enforces it.** An unauthenticated read names its organisation; the kernel answers it only from records
   that match that organisation's policy, projecting only the declared fields; everything else is refused, whatever the
   caller asks. No per-organisation login is involved. Reads stay attributable (the requesting channel and origin are
   recorded) and rate-limited per visitor.
5. **Members read their own data as themselves.** A signed-in member's own applications, certificates and enquiries are
   read with the member's own identity (members become registry principals scoped to their organisation and to records
   they own — ADR-0136 follow-up), never through public access.
6. **Machine-readable too.** The same policy serves the organisation's public API and data feeds (`/t/<org>/data/...`)
   and the sitemap; what a crawler, an assistant or a person sees is the same set.
7. **The per-organisation public logins retire.** Once the website, the assistant, member sign-up and the apply form
   read through declared public data, `<org>-public` logins are removed.

## Build

| Stage | What |
|---|---|
| 1 | `platform.publication_policy` type; Settings → Public website (explicit + implied entries); a policy linter that refuses sensitive types |
| 2 | Kernel: anonymous read path enforcing the policy (match + field projection), rate limits, read log |
| 3 | Host: the website, the Ask assistant (converse engine material), member sign-up and the apply form read through it; `<org>-public` no longer used for them |
| 4 | Members as registry principals for their own records (status, certificates, enquiries); patch 92's member reads move to them |
| 5 | Retire `<org>-public` logins; remove patch 94's provisioning |

## What changes

| Today | After |
|---|---|
| A per-organisation login that can read everything the organisation holds | Only what the organisation declares public, enforced by the kernel |
| What is public lives in host code | A policy the administrator can see and change |
| A login must exist per organisation (35 of 42 missing) | Nothing to provision |
| Members' own data read through the public login | Read as the member |

## Acceptance tests

- An anonymous read of an organisation's `civic.submission` is refused by the kernel even when the host asks for it.
- Declaring `civic.submission` public is refused (sensitive type).
- Listing a service makes its definition readable anonymously; un-listing it makes it unreadable at once.
- Settings → Public website shows exactly what an anonymous visitor can read, and nothing else is readable.
- A member sees their own application's status; another member's request for it is refused.
- An organisation with no public login serves its website and assistant correctly.

## Open questions

1. Caching and CDN for public reads (a published set can be served from an edge cache keyed by policy version).
2. Whether a network's members may see more than the public (a network-scoped publication level) — likely a second
   audience in the same policy.
3. Field-level defaults for implied publication (which fields of a service offering are public).
