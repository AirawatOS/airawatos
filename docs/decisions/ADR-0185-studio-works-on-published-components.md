# ADR-0185 — Studio works on published components: edit, persistent drafts, add to project, solution bundles

**Status:** Proposed (2026-12-23). Asked for by the owner: "yes, do both".
**Date:** 2026-12-23
**Related:**
- ADR-0113: Studio projects and teams (`studio.project`, members marked reuse or build).
- ADR-0139 (amendment 2026-11-27): a service belongs to its organisation.
- ADR-0150: components as publishers' listings; certificates bound to a package digest; decision 4, certifying a
  solution means certifying the bundle as composed.
- ADR-0158: environments and promotion; rule 4 (development drafts first); rule 3a (configuration packages).
- ADR-0160: runs use the installed version; per-version source records with their evidence digest.
- ADR-0163 (Proposed): each organisation keeps its own copy; rule 4, development is local to the dev tenant.
- ADR-0181: the solution development chain; C5b (code tasks start from the certified package's sources); C7 (the
  release agent, one approval batch).
- ADR-0184 (Proposed, PR #76): record types and map layers without the operator. This ADR is its sibling: 0184 takes
  the operator out of vocabulary and layers; this one takes the operator out of changing components.
- INT-0004: dev-token sandbox runs; publish requires a green sandbox run (LIMITATIONS.md).

## The problem

On 2026-12-22 a coordinated change to two solutions (property tax, and air intelligence) needed changes to more than a
dozen published components: `tax-gap-engine`, the Visualize app, the tax drivers, apps and solution, the OSM
drivers, and six air engines. Studio could not do it alone. What we saw, at the level of mechanics:

1. **A member's origin could not be changed.** A project member marked origin `existing` is shown as reuse, with
   no Edit and no Publish. Flipping it to `new` was possible only by an operator editing the `studio.project`
   record.
2. **Studio edits only what is on disk in its draft folders.** A published component has no draft unless someone
   puts its source there. For each of the components above, an operator copied the source into Studio's folders by
   hand. The right source is the published source of the installed version, checked against its certified tree
   digest (ADR-0160). A hand copy is not checked, and may not be that version at all.
3. **Drafts live in two places.** Apps save to a persistent bundle folder. Publish reads a separate components tree
   inside the app-host container, and that tree is lost when the container is recreated. So engine, driver and
   solution drafts are ephemeral, and what is saved is not always what is published.
4. **No way to add an existing component to a project.** Adding a published component (for example
   `data-freshness` to the air intelligence project) was not possible from the UI.
5. **Debug runs lacked their data.** A component's Debug run (the sandbox run of INT-0004) needs the data files
   uploaded to the sandbox. The scheduler did not pass them; this was fixed on 2026-12-22. Certify requires a
   passing Debug run, so a missing file blocks certification with no clear reason.
6. **No bundle for some solutions.** The tax solution has a solution component. Air intelligence has none. So a
   coordinated release meant about seven separate certify → publish → install rounds, each one by hand, in an
   order someone had to remember.

A separate defect was found at the same time: app installs record no installed version. It is not decided here.
It matters to D1 (the default version to edit) and is tracked with ADR-0160 and ADR-0163.

The mechanisms needed already exist: per-version source records with digests (ADR-0160), certificates bound to a
digest (ADR-0150), development drafts in the dev tenant (ADR-0158 rule 4, ADR-0163 rule 4), and solutions that
list members (ADR-0113). What is missing is the joins between them. So the operator stood in for them.

## Decision

### D1. Edit any project member your organisation owns

- **Edit** appears on every project member whose component is owned by the developer's organisation, whatever its
  origin.
- **Which version.** The developer picks a published version. The default is the version installed in the
  developer's sandbox; if none is installed, the latest published version.
- **Check out.** Studio fetches that version's published source record (`…/<name>-source@<version>`, ADR-0160).
  It recomputes the tree digest and compares it with the evidence digest in that version's certificate and the
  listing's history. On a mismatch it refuses, and says which version and which digest. Nothing unchecked becomes a
  draft.
- The checked source is written to the organisation's draft store (D2) as a draft, with its **base version**. The
  member flips from reuse to build. That is a new version of the `studio.project` record, with who and when.
- **Another organisation's component cannot be edited.** Studio refuses and offers **Fork as a new component**: a
  new name, owned by the developer's organisation, started from the checked source. The original publisher's
  listing is never changed (ADR-0139, ADR-0150 decision 1).
- **Platform engines that run in-process stay release-only**, as today. They change through a platform release,
  not a Studio draft.
- ADR-0181 C5b already says code tasks start from the certified package's sources. D1 is that path, open to people
  as well as the build agent.

### D2. One persistent draft store per organisation

- Each development organisation has **one draft store**. It survives restarts and container recreation. It is the
  organisation's own store (ADR-0163 rule 4), not a folder inside a container. A local folder may cache it; the
  cache is never the source of truth.
- **Save and publish use the same store**, for every kind: apps, engines, drivers, skills and solutions. The
  separate components tree read by publish goes away.
- **A draft carries its base version** (the version it was checked out from, or none for a new component) and the
  digest of its current tree.
- **Publishing checks the base.** If a later version was published since the draft was checked out, publish refuses
  and shows the difference. The developer either rebases (check out the latest, reapply the change) or
  acknowledges that the draft replaces the later version's changes. Either choice is recorded on the published
  version. Nothing is overwritten silently.
- Studio shows each member's draft state: no draft, draft (base X), draft behind the latest.

### D3. Project membership from the UI

- In a project, a developer can:
  - **Add an existing component:** a picker over the developer's own components and the Marketplace listings the
    organisation can see. It is added as reuse, at a chosen version.
  - **Remove** a member.
  - **Change** reuse ↔ build. Reuse → build is D1 (and Fork for another organisation's component). Build → reuse
    keeps the draft in the store but takes it out of the project's build set.
- Each change is a new version of `studio.project`, attributed to the person. No operator edits the record.
- Who may change membership follows the project's Team page (ADR-0181 amendment E3): the project lead and members
  marked developer.

### D4. Solution bundles from a project

- **Bundle as solution** creates, or updates, a solution component from the project. It lists each member with its
  exact version and digest: reuse members at the version chosen, build members at the version their draft will
  publish as.
- **Certify the bundle** certifies, in order, each member that changed since the last bundle version. Each member
  needs its own passing Debug run and its own certificate, as today. Then the bundle is certified as composed
  (ADR-0150 decision 4): its members' certificates plus the solution's own tests. A member that fails stops the
  bundle, says which one and why, and leaves the members already certified as they are.
- **Publish the bundle** publishes the changed members and the bundle as one release. ADR-0181 C7's release agent
  uses this, and the steward sees one approval batch.
- **Install the bundle.** An organisation's administrator installs it in one action. Members install in order
  (dependencies first). Each member's install checks still apply: digest, certificate status, the organisation's
  policy (ADR-0150 decision 6), and for a pipeline the promotion rule (ADR-0158 rule 8). If one member is refused,
  the install stops and reports it; members already installed stay at their new version, and the install record
  says the bundle is partly installed.
- **One owner action** for a coordinated release, not one round per member.
- Bundles carry components. An organisation's configuration still moves in its own package (ADR-0158 rule 3a).

### D5. Debug runs get the sandbox's data files

- **The rule** (the 2026-12-22 scheduler fix, recorded): a Debug run gets the data files uploaded to the
  developer's sandbox that the component declares it reads, the same way a scheduled run gets the installing
  organisation's files.
- **Studio shows the gap.** When a component declares a data file the sandbox does not have, Studio says so before
  the run, names the file, and offers the upload. A Debug run is not started only to fail on a missing file.
- Certify's "needs a passing Debug run" message names the run it looked for and why it did not count. The passing
  run is kept as a durable receipt bound to the draft's tree digest, not the scheduler's in-memory list (the
  INT-0004 residual).

## Consequences

- A coordinated change to published components is done in Studio by developers, with no hand copies by an operator.
- Every edit starts from a checked source, so a draft can always be traced to a certified version.
- Drafts stop disappearing when a container is recreated, and what is saved is what is published.
- Two developers editing the same component see each other's published versions before they overwrite them.
- Releases of a solution become one action. Install guards are unchanged, so a bundle cannot install anything a
  single install would refuse.
- A partly installed bundle is possible. It is reported, not hidden; the administrator retries or rolls back members
  (ADR-0160 rollback).
- The draft store is new storage per development organisation. It is small next to the published sources.
- Components with no per-version source record (published before ADR-0160 V1) cannot be checked out until they are
  republished. Studio says so.

## Alternatives considered

1. **Keep operator copies.** Fast for one person with server access. But the copy is unchecked, it is invisible to
   Studio's history, and it needs the operator for every release. Rejected.
2. **Edit in place on the server.** Let Studio edit the installed copy directly. It breaks ADR-0160 and ADR-0163:
   what runs would no longer be what was certified and installed. Rejected.
3. **No bundles; release member by member.** It works and needs no new kind of release. But a coordinated release
   stays about seven rounds, with the order kept in someone's head, and ADR-0150's "certify the bundle as composed"
   is never done. Rejected.
4. **Two draft stores, kept in sync.** Fix the mismatch by copying between the app bundle folder and the components
   tree. It keeps two sources of truth and the copy can fail. Rejected for one store.

## Stages

| Stage | What | Done when |
|---|---|---|
| S1 | D2 persistent draft store (save and publish from one store, base version recorded, publish checks the base) and D1 Edit (check out a version, digest check, flip to build; Fork for others' components) | a published engine is edited, Debug-run and published after an app-host recreate, with no operator copy |
| S2 | D3 membership: add existing (picker), remove, change reuse ↔ build, each a project version | `data-freshness` is added to a project from the UI |
| S3 | D4 bundles: Bundle as solution; certify, publish and install the bundle in order, with per-member guards | the air intelligence changes of 2026-12-22 release in one owner action |
| S4 | D5 UI: missing data files shown before a Debug run; durable Debug receipts; clearer Certify message | a component with a missing file is flagged before its run |

## What we measure

- **Operator copies per release.** On 2026-12-22, more than a dozen. Target: zero.
- **Rounds per coordinated release.** On 2026-12-22, about seven certify → publish → install rounds. Target: one.
- Drafts lost to restarts or recreates. Target: none.
- Publishes refused because the base was behind, and how they were resolved.

## Open questions

1. **Bundle rollback.** Whether a failed bundle install should roll back the members it already installed, or leave
   them (proposed: leave them, report, and let the administrator choose).
2. **Forks and lineage.** Whether a fork records its parent, so the original publisher can see forks (proposed:
   yes, as a field on the new listing).
3. **Rebase help.** Whether Studio offers a three-way merge on rebase, or only shows the difference (proposed: show
   the difference first; merge later).
