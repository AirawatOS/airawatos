# ADR-0159 — Knowledge collections and audiences: who may read which knowledge

**Status:** Accepted (owner, 2026-12-03, with the university collections)
**Date:** 2026-12-03
**Related:** ADR-0136 (organisation members), ADR-0151 (organisation roles, `acts_as`), ADR-0155 (website assistant),
ADR-0158 (environments; configuration packages), the knowledge pipeline (`doc-acquire` → `doc-chunk-version` →
`embed-chunks` → `knowledge-engine`), university gaps G-06 and G-08 (`docs/plans/university-tenant/03-gap-register.md`).

## Context

An organisation's knowledge (policies, handbooks, manuals, regulations) is ingested as `knowledge.document`, split
into `knowledge.chunk`, embedded as `knowledge.embedding`, and retrieved with citations by the knowledge engine,
which reads as the signed-in user. Today:

- **Every staff member reads every document of their organisation.** The records have no grouping and no
  audience; the only boundary is the organisation.
- **A citation's text goes to anyone holding its hash** (`resolve-citation`).
- **Students and the public have no knowledge assistant.** They are members or visitors of the organisation's site,
  not staff accounts. The website assistant grounds its answers only on service offerings.

A university needs the opposite: students see the student handbook and academic regulations but not the finance
manual; finance staff see the procurement manual; auditors see everything; visitors see admissions information.

## Decision

1. **Collections.** Knowledge is grouped into collections, a new governed type `knowledge.collection`
   `{code, names {locale: text}, description, audience, languages, steward_role}`. Each document belongs to one
   collection. `knowledge.document@0.2.0` adds `collection` and `language`; `knowledge.chunk@0.2.0` and
   `knowledge.embedding@0.2.0` carry `collection`, copied by the pipeline from their document. Collections are
   organisation configuration and move in its configuration package (ADR-0158 rule 3a); documents are data.

   **Managing the list** (owner, 2026-12-03): collections are created, renamed, re-audienced and retired **only in
   the development tenant**, by the organisation's administrators or a **knowledge steward** (shared role
   `knowledge.steward`, which an organisation role acts as). In staging and production they are read-only: they
   arrive only through a certified, promoted configuration package, and the kernel refuses direct edits there.
   Documents are uploaded in each environment, into an existing collection; uploading never changes who can see a
   document.

2. **Audience.** A collection's `audience` is a list of:
   - `public`: anyone, including visitors of the organisation's site;
   - `members:<member role>`: the organisation's members holding that member role (for example `members:student`);
   - `staff`: every staff account of the organisation;
   - a role: an organisation role (`university.registrar`) or a shared role (`education.faculty-member`), held through
     the reader's effective roles (identity roles, scoped role grants, and the shared role each organisation role
     acts as).

   An **empty audience means `staff`**, which is today's behaviour, so existing organisations see no change.
   Audiences combine: `["members:student", "staff"]` is students and every staff member.

3. **The kernel enforces it.** For record types marked `x-access: collection` (the three knowledge types), a read
   returns a record only if the reader's effective roles meet its collection's audience. The kernel computes
   effective roles the way the host does: token roles, active role grants in the same organisation, and `acts_as`.
   These are cached per reader for about a minute. Enforcing at the kernel covers every reader: the knowledge
   engine, the agent's `search_knowledge` tool, the Data app and direct queries. A component run that processes a
   document (chunking, embedding) keeps reading what its certified grant allows, as today.

4. **Members and visitors read through the host, with an asserted audience.** Members and visitors have no kernel
   token. The host reads for them with the organisation's public read login, adding an audience assertion: `public`
   for a visitor; `public` plus `members:<role>` for a signed-in member. The kernel accepts an assertion **only**
   from the host, recognised by the platform's internal credential, and only for that login. It filters to exactly
   those audiences.

5. **Citations follow the same rule.** `resolve-citation` returns a chunk's text only to a caller who may read its
   collection; otherwise it confirms the citation is genuine without the text.

6. **Assistants respect it without code of their own.** The knowledge engine already reads as the user, so staff
   assistants only see their collections. A member assistant on the organisation's site (the student policy
   assistant, Lighthouse 1) reads with the member's asserted audience. A visitor assistant reads `public` only.

7. **Out of scope here:** retrieval at scale (a vector index instead of the brute-force scan, G-06b); knowledge gap
   detection and the steward's review queue (G-08, which uses `steward_role`); OCR (G-07).

## Consequences

- Students, staff, auditors and visitors each get answers only from what they may read, enforced at one place.
- Existing organisations are unaffected: documents without a collection, or collections with an empty audience,
  behave as today.
- New: one governed type, three type versions, a kernel read filter, the host's audience assertion, a citation
  check, and pipeline engines copying `collection`. Estimate: **3 days**, including the university's collections and
  synthetic documents.

## Alternatives considered

- **Filter in the knowledge engine only.** Every other reader (agent tool, Data app, direct queries) would still see
  everything. Rejected.
- **A separate organisation per audience** (a "student knowledge" tenant). Breaks the organisation model and
  duplicates documents. Rejected.
- **Member identity accounts for students** (so the kernel sees them as users). Turns every student into an identity
  account, which ADR-0136 deliberately avoids. Rejected for now.
