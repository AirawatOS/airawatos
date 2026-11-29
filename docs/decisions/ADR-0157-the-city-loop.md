# ADR-0157 — The city loop: from data, to a gap, to a funded project, to an asset, to a service, to an outcome

**Status:** Proposed
**Date:** 2026-11-30
**Related:** ADR-0029 (the decision spine: AI recommends, a person decides), ADR-0050 (the decision service), ADR-0071
(recommendation → proposal → funded project), ADR-0072 (federated programme funding), ADR-0091 V3 (the lifecycle
engine), ADR-0142 (cell panel, indices, investment impact), ADR-0147 amendment (a case step under the officer's
authority), ADR-0150 (components and solutions), ADR-0151 and ADR-0152 (roles; work allocation), ADR-0154 (data stores:
time series, spatial).

## The problem

AirawatOS can be described as one loop. Data about the city (natural infrastructure, built infrastructure, environment,
people) builds a digital twin. The twin shows gaps in the short, medium and long term. Gaps become decisions. Decisions
become tasks and projects, which are funded and carried out. The work becomes assets. Assets deliver services through
channels people can reach. Quality of life improves, and is measured again from the same data.

Most stages are built, as installable components:

| Stage | Built (examples) |
|---|---|
| Sense | ~50 data drivers (roads, drains, water, buildings, terrain, land cover, population, weather, heat, air, fire, utilities, property, complaints); `geo.*`, `infra.*`, `env.*` types |
| Understand | City Explorer (layer catalogue), Lucknow 3D, City Scan and city-intelligence, ward H3 map |
| Find gaps | flood-risk, heat-hotspot, PM2.5 models, water hotspots, tax-gap, welfare-gap and deprivation engines; quality of life (ADR-0142); City Plan and Cost consoles for the long term |
| Decide | the decision service, decision router and assurance; AI flags decided by people |
| Plan | Proposal Console and proposal drafter (ADR-0071); Project Console and project engine (outcome → output → milestones → deliverables → outlay; approval as a decision that commits the budget) |
| Fund | Finance Console and finance engine (accounts, budgets, double-entry journal, availability check, reports); fund-flow engine (approved → … → expended; advances); Funder Console and funding engine (ADR-0072); Resource Tracking |
| Execute | public-expenditure works (`works.sanction`, tender, agreement, bill of quantities, measurement bill, quality test, completion, payment); payroll apportioned to projects; Tasks; field reports |
| Serve | each organisation's website, assistant and Service Studio services |
| Measure | effectiveness engine, results ledger and Results Console, Public Expenditure Dashboard, Service Intelligence |

What is missing is the chain between them:

1. **A gap cannot start a proposal.** Proposals start from welfare priorities only; a flood hotspot, a ward deficit or a
   quality-of-life gap cannot be cited as the evidence for a proposal.
2. **Projects and works are separate models.** `project.project` (planning, budget, results) and `works.work_order`
   (sanction, tender, contract, bills) do not refer to each other, so a project cannot show its tenders and bills, and
   a bill cannot charge the project's budget.
3. **There is no register of physical assets.** A completed work does not create or update a road segment, drain or
   building as an asset with a condition, an owner and a maintenance schedule; the twin does not change when work is
   finished.
4. **Service requests do not land on assets.** A pothole or blocked-drain complaint is not tied to the asset, so its
   history does not feed maintenance or the next round of gap finding.
5. **Outcomes are not checked against the gap.** Effectiveness and results are measured, but not against the gap that
   justified the project.
6. **Built for one place.** Works, funding and plan components were built for single pilots (Janaagraha, HUDD and
   MoHUA, Lucknow) and before the current rules (officer authority per step, organisation roles, Tasks, organisation
   keys); several are administrator-only.

## Decision

1. **The loop is a chain of governed references between existing types,** not a new system. Every link is a field on a
   record, written by the step that creates it, so each project, payment and asset can be traced back to the gap and
   decision that justified it, and forward to its outcome.

   ```
   gap (evidence) ──cited by──▶ proposal ──approved (decision)──▶ project ──owns──▶ works (sanction, tender,
   contract, bills) ──charge──▶ budget (ledger) ; works ──completion──▶ asset ──serves──▶ service requests
   asset ──updates──▶ twin layer ; project ──measured by──▶ outcome ──checked against──▶ gap
   ```

2. **A gap is a record.** `planning.gap`: what is lacking, where (ward, cell or asset), horizon (*short*: operations,
   days to weeks; *medium*: the annual plan; *long*: the master plan), severity, the indicator and its value, the evidence
   records and the engine that found it (with `prov` and confidence, ADR-0041). Gap-finding engines write gaps as
   recommendations; a person accepts, merges or dismisses them (ADR-0029). The horizon decides where a gap goes next:
   short → a task or service request; medium → a proposal in the annual plan; long → the master plan (City Plan Console).

3. **Proposals cite gaps.** `project.proposal` gains `addresses: [planning.gap]` and the expected change in the gap's
   indicator. The proposal drafter can start from any accepted gap, not only from welfare priorities.

4. **A project owns its works.** `works.sanction` and `works.work_order` gain `project`; every measurement bill and
   payment charges the project's budget through the finance engine (`finance.post`), so plan against actual, fund flow
   and the works register are one set of figures. Tender and contract stay as they are (procurement and works domains).

5. **Physical assets, with condition and maintenance.** A new `asset` domain for physical assets (distinct from today's
   `asset.*` model files, which are renamed `model.*`):
   - `asset.item`: a road segment, drain, culvert, streetlight, building, park, water main; its class, location and
     geometry, owner unit, the twin feature it corresponds to (`geo.road_segment`, `geo.hydro_feature` …), value,
     design life, and the works that built or last changed it;
   - `asset.condition`: an inspection (rating, defects, photos, inspector);
   - `asset.maintenance_plan` and `asset.maintenance`: what is due, when, and what was done (a task, or a works order
     for larger repairs).
   A work's completion (`works.completion`, after its quality tests) creates or updates the asset and refreshes the twin
   layer that shows it.

6. **Service requests land on assets.** A service (Service Studio) may declare an *asset question* ("which drain?"),
   answered from the map or the assistant. The request is linked to the asset; repeated requests raise its maintenance
   priority and can become a gap.

7. **Outcomes close the loop.** On evaluation, a project records the measured change in each gap it addressed, read from
   the same indicator; the gap is marked *closed*, *reduced* or *unchanged*. The effectiveness engine and Results
   Console report against gaps.

8. **One installable solution, generic, on the current rules.** The planning, works, finance and asset components are
   assembled into **City Works and Finance**, a certified solution any organisation installs from the Marketplace. No
   city, agency or portal is built in (config only, as the procurement driver already is); its steps run under
   officers' own roles (urban roles such as junior engineer, assistant engineer, accounts officer, commissioner), as
   Tasks with pick up; consequential acts (sanction, award, payment, completion) are signed by the acting officer; and
   no screen is administrator-only except configuration. **Org Foundation: Basic ERP** remains the organisation's own
   finance, HR and payroll; City Works and Finance uses the same ledger.

9. **AI proposes along the whole loop; people decide.** Engines find gaps, draft proposals, flag tenders and bills, and
   predict maintenance; every transition (accept a gap, approve a proposal, award, pay, complete) is a person's recorded
   decision.

10. **Across organisations.** A gap, proposal or project may be shared up the jurisdiction (ward → city → state →
    ministry) for funding, as ADR-0072 sets out; a funder sees the project, its works and its outcome against the gap,
    not the organisation's other records.

## Build

| Stage | What |
|---|---|
| 1 | `planning.gap` type; two gap engines (flood-risk, quality of life) write gaps; a Gaps view (map and list) to accept or dismiss them; proposal drafter starts from a gap |
| 2 | `project` ↔ `works` links; bills and payments post to the project's budget; plan vs actual from one ledger |
| 3 | `asset` domain; completion creates or updates the asset; a twin layer of assets with condition |
| 4 | asset questions in Service Studio; requests on assets; maintenance plans and tasks |
| 5 | outcome against gap on evaluation; Results Console by gap |
| 6 | City Works and Finance as one certified solution, generic, officer roles, Tasks; installed and run in a new organisation with no code |

## Worked example (the acceptance path)

A flood-risk engine finds that ward 12 floods after 40 mm of rain (a *medium* gap). The engineer accepts it and the
drafter proposes a 600 m storm drain, citing the gap and the expected cut in flooded hours. The commissioner approves
it; the budget is committed. A tender, contract and bills follow, each charging the project. On completion and quality
tests, the drain becomes an asset, the flood layer is recomputed, and residents can report the drain by picking it on
the map. After the next monsoon the evaluation records flooded hours against the gap: *reduced*.

## Acceptance tests

- An accepted gap starts a proposal that cites it; the approved project shows the gap.
- A measurement bill on a project's works reduces the project's available budget and appears in plan vs actual.
- Completing a work creates the asset with its location and the works that built it; the twin shows it.
- A blocked-drain request names the asset; three requests in a month raise its maintenance priority.
- The evaluation records the change in the gap's indicator, and the gap's status follows.
- A new organisation installs City Works and Finance and runs the worked example without code, with each step done by
  a posted officer.

## Open questions

1. Valuation and depreciation of assets (accounting standards for local bodies) and their place in the ledger.
2. Which asset classes come first (roads and drains, then lights, buildings, parks, water and sewer).
3. Contractors as network participants (signed bills, their own wallets for payment receipts).
4. How long-term gaps are kept consistent with the statutory master plan.
