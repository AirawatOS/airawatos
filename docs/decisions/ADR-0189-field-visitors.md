# ADR-0189 — Field visitors: staff, partner organisations and verified volunteers

**Status:** Accepted (owner, 2027-01-02: D1, D2 and D3 accepted; decisions below).
**Date:** 2027-01-01
**Related:**
- ADR-0138 (network roles and capabilities) and ADR-0144 (participation credentials and local verification): the
  partner visitor.
- ADR-0151 (organisation roles and shared roles), ADR-0176 (delegated authority: signed role grants) and ADR-0103
  (owner privacy): the blind keys.
- ADR-0179 (mobile-ready apps).

**First use:** Air Intelligence sensor field visits, development organisation only:
- monorepo `components/apps/field-visit` (the generic Field Visit app);
- lifecycle-engine 0.1.27 (the visitor gate);
- `components/solutions/air-intelligence/checklists/sensor-field-visit-1.json`;
- `air.field_report` 0.2.1 (proposed).

## The problem

A field visit (checking a sensor, a site or an asset against a checklist) has so far been a staff task. The owner
wants the same visits to be done also by:
- **members of a partner organisation** on a network (e.g. a university or a maintenance contractor);
- **verified citizen volunteers**: residents of the area.

Without a rule, each use case would invent its own volunteer page, its own trust level and its own privacy handling.
Nothing would say which parts of a checklist a volunteer may do, how their reports count, or who accepts them.

## Decision

**1. The visitor is a role assignment, never a kind of account.**
- A field step is assigned through the workflow (service workflow or `platform.lifecycle` → case → Task Inbox) to a
  role, as today.
- A role can be held by three kinds of visitor:
  - **staff**: the organisation's own;
  - **partner**: a member of a partner organisation. The role rests on its network membership and participation
    credential (ADR-0138, ADR-0144), verified locally.
  - **volunteer**: a person with a verified identity, accepted by the organisation.
- Acceptance is the organisation's existing membership or service workflow: an application, then review in the Task
  Inbox, then a role grant.
- A volunteer grant carries an **area restriction**, the scope of the grant. The Task Inbox already shows a
  role-addressed item only to holders whose grant covers the item's scope.
- The grant can be **withdrawn** (revoked) at any time.
- Who may accept volunteers is the organisation administrator's decision, set as the role on that workflow step.
- There is never a parallel volunteer page.

**2. The checklist says who may do which section.**
- A checklist is configuration: the params of the workflow step.
- A `visitor` param declares the visitor types and the roles that make each type, in precedence order:
  `{"type": "visitor", "types": {"staff": [...], "partner": [...], "volunteer": [...]}}`.
- Each section may list `section_visitors`.
- **The workflow works out the visitor type from the submitter's roles, not the client** (lifecycle-engine 0.1.27
  `_visitor_gate`):
  - it stamps `visitor {type, role}` on the sheet;
  - sections outside the visitor's types are neither required from them nor accepted. A value for one is refused,
    never silently dropped.
- The Field Visit app mirrors the same rule only to decide what the screen asks for.
- First checklist (Air sensor visit):
  - **volunteers** may record the safety and consent section, identity, location, installation conditions (with
    photos and nearby sources) and their own findings;
  - **staff or partners only**: opening the instrument (instrument health), configuration, vendor data paths,
    maintenance history, co-location with a reference instrument, and corrective action.

**3. The reviewer is an organisation role. Volunteer reports are marked.**
- The review step (per finding: supports / contradicts / insufficient, with a reason) is always an organisation role.
- The record carries `visitor.type` (`air.field_report` 0.2.1 `visitor`). A volunteer visit is visible as such in
  every later view.

**4. Privacy and safety.**
- **Own work only.** A volunteer sees only the items assigned to them: the Task Inbox's own scoping, within their
  area.
- **Blinding holds.** A visit shows only the assignment and the recorded position of the subject. There is no
  analysis, role, rank or reason (the Field Visit app reads nothing else of the case).
- **Location** is captured only when the visitor taps *Use my position* during the visit. There is no background
  tracking.
- **Photos:**
  - the checklist starts with a consent: no faces or house numbers, or they are covered before the photo is added;
  - where the browser can detect faces (`FaceDetector`), a photo with one is held back for a retake;
  - elsewhere the consent and the note apply, and no detection is claimed.
- **Safety:** every checklist starts with a safety note (no climbing, opening enclosures or touching wiring unless that
  is your job; stay out of traffic; ask before entering private property; leave if unsafe), acknowledged before the
  rest.

**5. Data quality: a minimum before "supports".**
- The checklist declares a `support_rule`, e.g. `any_of: [{staff: 1}, {partner: 1}, {volunteer: 2, independent: true}]`.
  Independent means different visitors on different days.
- The reviewer's step (field-verification `finding-verify`) enforces it. Below the minimum, the outcome can only be
  *insufficient*, with the reason "awaiting a second independent volunteer visit or a staff/partner visit".
- Volunteer evidence enters any model only as evaluation data, through a dated rule amendment. This is the existing
  S5 rule.

**6. Off by default.**
- The shipped configuration lists no partner or volunteer roles, so nobody is a partner or volunteer visitor.
- Enabling them in any real organisation needs the owner's separate approval. This is in addition to that
  organisation's own administrator deciding who accepts volunteers.

## Consequences

- One mechanism for every kind of visit: the same app, the same workflow and the same review. What changes is
  configuration: roles, `section_visitors` and `support_rule`.
- **Enforcement on the server is in lifecycle-engine (generic).**
  - The field-verification engine (#141) must copy `visitor` into `air.field_report` and enforce `support_rule` in
    `finding-verify`. This is a listed follow-up on #141.
- **Still open:**
  - the volunteer acceptance service itself (an offering: apply → review → grant with area), configured per
    organisation;
  - the partner credential check in the role grant (ADR-0144 verification), when the first partner is enrolled.
- **The Task Inbox** still renders the same params as a flat form. It does not hide a section by visitor type; the
  server refuses values from the wrong visitor type. Volunteers should use the Field Visit app.

## Owner decisions (2027-01-02)

All three accepted by the owner on 2027-01-02.

| # | Decision | Outcome |
|---|---|---|
| D1 | The three visitor types (staff, partner organisations, verified volunteers) and the section split of the first checklist (§2). | **Accepted** |
| D2 | The support rule of the first checklist: one staff visit, one partner visit, or two independent volunteer visits (§5). | **Accepted** |
| D3 | Partner and volunteer visitors are off by default. Enabling them in any organisation needs a separate owner approval each time (§6). | **Accepted** |

First use stays in the development organisation (`airawatdeveloper`) with staff visitors only; nothing officer-facing in
any other organisation without a separate approval.
