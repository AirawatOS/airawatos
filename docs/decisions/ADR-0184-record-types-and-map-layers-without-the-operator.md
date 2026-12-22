# ADR-0184 — Record types and map layers without the operator

**Status:** Proposed (2026-12-22). Asked for by the owner: "yes, write the ADR".
**Date:** 2026-12-22
**Related:**
- ADR-0141: the commons network; domain owners own their record types (§6).
- ADR-0143: the Networks app; type requests are tasks in the Task Inbox (decision 6).
- ADR-0150: components and certification; domain conformance.
- ADR-0151: organisation roles.
- ADR-0158: environments; rule 3a (organisation configuration package); rule 4 (development drafts first, then
  proposes to the domain owner).
- ADR-0163: each organisation keeps its own copy.
- ADR-0164 §6 (Proposed, in review): the platform is a domain, owned by `airawatstandards`.
- ADR-0178: self-service data onboarding; solution packages add default records only if absent (I5).
- ADR-0181: the solution development chain; C5 generators for `viz.layer` records and record-type manifests.

The Amritsar property-tax and city-analysis work of 2026-12-22 is the worked example.

## The problem

On 2026-12-22 every record-type change and every change to an organisation's map layers went through one operator
script, `tenant-bootstrap/bootstrap.sh <manifest>`. It was run in a terminal, with the platform steward's password.

The script did three different jobs:

1. **New versions of record types.**
   - `viz.layer` 0.4.0 → 0.4.1 → 0.4.2, each adding optional fields;
   - `tax.property_view` 0.2.0 → 0.3.0;
   - `city.index_ward`, `city.index_definition` and `analysis.finding`, which were in use before they were governed;
   - `urban.public_property`, new.
2. **A new domain.** `analysis` did not exist. The request for it blocked the type that depended on it until it was
   approved, and the script had to be run a second time.
3. **An organisation's own map layers.** The Visualize layer descriptors (`viz.layer` records) of one organisation
   were written by the same script. That is the organisation's configuration, not vocabulary.

Each time, the same checks were done by hand, outside the product:
- every live record of the type still validates against the new version;
- the change is additive;
- no personal fields were added;
- certification had refused components whose declared record types were not governed (the conformance check
  `governed-vocabulary`). The refusal did not say what to do next.

The mechanisms to do all of this inside the product already exist: development drafts and `propose: true`
(ADR-0158 rule 4), domain owners deciding requests in the Task Inbox (ADR-0141, ADR-0143), and organisation
configuration as records. What is missing is the screens and the checks that join them up. So the operator stood in
for them.

## Decision

### D1. A Record types tab in each Studio project

- **What it lists.** The tab lists every record type the project's components declare (`reads`, `writes`,
  `required_schemas`). Each has a status:
  - governed, with its version;
  - draft in the development tenant's sandbox vocabulary (ADR-0158 rule 4);
  - requested, waiting for the domain owner;
  - not governed and not drafted.
- **Drafting.** A developer drafts a new type, or a new version of an existing one. The editor starts from the
  current definition, or from a definition inferred from existing records or a sample file (the same column reading
  as ADR-0178's importer). A draft is saved in the sandbox vocabulary, as today.
- **Checks run by themselves** on every draft, and make one **check report**:
  - the house rules and lints that already run on drafts (naming, kind, measure, collision, closed shape);
  - **additive or breaking.** Additive changes (new optional fields, new enum values) are a minor or patch version.
    Breaking changes (removing or renaming a field, tightening a type, a new required field) must be a major
    version and must carry a migration note. The tab proposes the version number; a developer cannot file a
    breaking change as a minor one;
  - **live records.** Every live record of that type that the developer's organisation can see is validated against
    the draft. Above a set size, a random sample is checked instead. The report gives counts (checked, valid,
    refused, why) and says that its scope is the developer's organisation only;
  - **personal fields.** Fields whose names, values or patterns look personal (names, phones, ids, addresses) are
    flagged. A flagged field must be marked with its sensitivity, or the request cannot be filed;
  - **sensitivity.** The type's and each field's sensitivity are shown and checked against the domain's rules.
- **Request.** *Request* is the existing `propose: true`: it files a vocabulary request to the domain's owner, with
  the check report attached. It is attributed to the developer and their organisation.
- **A missing domain is part of the same request.** If the domain does not exist, the request carries the new
  domain with it. The standards body creates new domains (ADR-0158 rule 4), and by default it also owns them
  (`airawatstandards`, ADR-0164 §6). So one decision approves the domain and the types in it. Nothing has to be run
  twice.
- **A domain claimed by another organisation is not bundled.** Claiming ownership of a domain needs a mandate,
  checked by the steward (ADR-0141 §6). That stays a separate step in the Networks app. Until it is approved, the
  default owner decides.

### D2. Domain owners decide in the Task Inbox

- A vocabulary request is a task for the domain owner's people, as ADR-0143 decision 6 already says. The task shows
  the draft, the difference from the current version and the check report.
- The owner approves or rejects, with a reason. A request to change a field can go back to the developer.
- The outcome reaches the developer in the Studio tab and in their own Task Inbox. On approval the type is published
  and signed by the catalogue (ADR-0141 §6). The draft in the sandbox is replaced by the governed version.
- **No one uses the steward's password for this.** The decision is made by a named person in the owner's role, and
  recorded with who and when.

### D3. Certification points to the fix

- When Certify finds declared record types that are neither governed nor drafted, it lists them by name. It offers
  one action, **Request these types**, which opens D1 with drafts started for them.
- In development, certification still counts drafts (ADR-0158 rule 4). Outside development, it still refuses
  ungoverned types (ADR-0158 rule 1). Only the message and the next step change, not the rule.

### D4. An organisation's map layers are organisation configuration

`viz.layer` is vocabulary, owned by its domain owner. The layer records an organisation uses are its own
configuration: they belong to the organisation, not to the operator.

- **(a) Solutions ship default layers.** A solution package may carry default `viz.layer` records, like the default
  records in ADR-0178 I5. ADR-0181's C5 generator produces them. On install they are added to the organisation
  only if absent, and never overwrite what the organisation already changed. The administrator sees them and can
  edit them.
- **(b) A Layers screen in Visualize.** The organisation's administrator, or a role they delegate, can add, edit and
  turn off layers.
  - Each layer is validated against the governed `viz.layer` version before it is saved.
  - It is written with the administrator's own sign-in, inside the organisation.
  - Every save is a new version of the record, with its history. Nothing is overwritten in place.
  - A preview on the map comes before publishing.
- **(c) Layers move like other configuration.** Layers made in a development tenant reach staging and production
  in the organisation configuration package (ADR-0158 rule 3a). `viz.layer` is added to the captured types.
- No operator manifest writes an organisation's layers.

### D5. Bootstrap is for operator setup only

`bootstrap.sh` and its manifests stay for what only an operator can do:
- creating organisations and environments;
- the first domains and their owners on a new installation;
- disaster recovery.

It is not the normal path for vocabulary or for an organisation's configuration. A manifest that files record types
or writes an organisation's records on a running installation is a defect to be logged, with the screen it stood in
for.

## Consequences

- Developers and domain owners do the work that was theirs. The operator is not in the path of a schema change.
- The checks done by hand become part of every request, and the domain owner sees the evidence, not a claim.
- A missing domain no longer costs a second run.
- Organisation administrators own their map. A solution gives a sensible start; the organisation changes it.
- The steward's password is used less, so it can be held more tightly.
- The live-record check only sees the developer's organisation. Other organisations' records are not checked
  before approval. Additive changes are safe for them by definition. A breaking change is a new major version, so
  their records keep their old version until they upgrade (ADR-0163).
- Personal-field detection is a heuristic. It flags; the developer and the domain owner decide.

## Alternatives considered

1. **Keep the script.** It works and is fast for one person who has the password. But it needs the operator for
   every change, it hides the checks, and it mixes vocabulary, domains and organisation configuration in one tool
   with one powerful credential. Rejected.
2. **Let developers publish record types directly, without the owner.** Faster, but it undoes ADR-0141 §6: the
   domain owner decides what is in its domain. Drafts already give developers speed in development. Rejected.
3. **Put organisation layers in Studio.** Studio is for developers building solutions. An organisation's map is run
   by its administrator, often with no Studio project. A solution's default layers do come from Studio (through the
   package, D4a); the organisation's own layers belong in the app that draws them. Rejected.

## Stages

| Stage | What | Done when |
|---|---|---|
| S1 | Record types tab, read-only: status of each declared type; the check report on drafts | the 2026-12-22 versions show the same results as the hand checks |
| S2 | *Request* from the tab; the bundled domain; Task Inbox decision with the report; outcome back to Studio | a new type in a new domain is approved in one decision, with no script |
| S3 | Certify lists ungoverned types and offers *Request these types* | a refused certification leads to a filed request in two clicks |
| S4 | Default `viz.layer` records in solution packages, added only if absent | a fresh install shows the solution's layers; an edited layer survives an upgrade |
| S5 | Visualize → Layers: add, edit, turn off, preview, versioned; `viz.layer` in the configuration package | an administrator adds a layer and sees it on the map, with no operator |

## What we measure

- **Operator runs per record-type or layer change.** Today one or two per change. Target: zero.
- **Time from draft to approved type.** Measured from the first draft to the owner's decision, per request.
- Requests sent back or rejected, and why. A guide to which checks to add.
- Hand checks still done outside the product. Target: none.

## Open questions

1. **Sample size** for the live-record check, and whether the domain owner can ask for a full run.
2. **Checks across organisations.** Whether the domain owner can ask other organisations' tenants to validate their
   own records against a draft, and report counts only.
3. **The delegated role** for Visualize layers: a new organisation role, or a capability given to an existing one
   (ADR-0151).
