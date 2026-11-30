# ADR-0157 — The city loop: from checked data, to predicted hotspots, to decisions, to assets that act, to measured outcomes

**Status:** Proposed
**Date:** 2026-11-30 (revised the same day: the analytics stages, the operational loop, movable assets)
**Related:** ADR-0029 (the decision spine: AI recommends, a person decides), ADR-0041 (provenance and confidence on
records), ADR-0050 (the decision service), ADR-0060 (cell layers; the trust layer), ADR-0063 (flood advise), ADR-0070
(uncertainty and publishability), ADR-0071 (recommendation → proposal → funded project), ADR-0072 (federated
programme funding), ADR-0073 (the PM2.5 model), ADR-0091 V3 (the lifecycle engine), ADR-0142 (cell panel, indices,
investment impact), ADR-0147 amendment (a case step under the officer's authority), ADR-0150 (components and
solutions), ADR-0151 and ADR-0152 (roles; work allocation), ADR-0154 (data stores: time series, spatial).

## The loop

AirawatOS can be read as one loop, run at two speeds:

| # | Stage | What happens |
|---|---|---|
| 1 | **Sense and check** | Data about the city — natural infrastructure, built infrastructure, environment, people, services — arrives, and each record's quality is checked: **provenance** (where it came from), **confidence** (how sure), **freshness** (how old, against how often it should arrive) |
| 2 | **Interpolate** | Fill in what was not observed: between sensors, across cells, across missing hours — with the uncertainty that adds |
| 3 | **Predict** | Spatio-temporal predictions: what each place will look like in the next hours, days or years (rain and waterlogging, heat, air, crowds, demand, growth) |
| 4 | **Find hotspots** | Current and predicted hotspots and gaps, by horizon: operational (hours to days), the annual plan, the master plan |
| 5 | **Infer and recommend** | Why it is happening and what to do — including "find out more" — with the confidence carried through; a person decides (ADR-0029) |
| 6 | **Plan and fund** | For work that needs it: a proposal, a project, a budget, a source of funds |
| 7 | **Execute** | Tasks, works, dispatches, under officers' own roles |
| 8 | **Build, improve or move assets** | Build a drain, repair a road — or move what can be moved: pumps, tankers, vehicles, crews |
| 9 | **Serve** | The asset does its job — the pump drains the water, the tanker supplies a ward — and people are served through channels they can reach |
| 10 | **Measure** | Did it work: the outcome (waterlogged hours, quality of life), and how good the predictions and recommendations were |

**Two speeds, one loop.** The *operational* loop runs in hours: rain forecast → predicted waterlogging hotspots →
recommend moving four pumps → the duty officer approves → the pumps are moved → the water is drained → waterlogged
hours and the prediction's error are measured. It skips *plan and fund* (it works within standing budgets and
resources). The *capital* loop runs in months and years: a hotspot that keeps returning → a storm-drain project →
funded, tendered and built → a new asset → fewer waterlogged hours after the monsoon. Both read the same data and twin.

## What exists, and what is missing

Every stage has installable components:

| Stage | Built (examples) |
|---|---|
| Sense and check | ~50 data drivers (roads, drains, water, buildings, terrain, land cover, population, weather, heat, air, fire, utilities, property, complaints); `prov` and confidence on records (ADR-0041); coverage-qa, the trust-layer engine (ADR-0060) |
| Interpolate | station-interpolation; cell-indexer (cells from points); ward H3 map |
| Predict | flood-risk; weather-forecast per cell; the PM2.5 model (ADR-0073); crowd-flow and crush-risk |
| Find hotspots | hotspot-detection, heat-hotspot, water-hotspots, tax-gap and welfare-gap engines, quality of life (ADR-0142); City Plan and Cost consoles for the long term |
| Infer and recommend | flood-advisor (ADR-0063), air-diagnosis and PM2.5 apportionment, city-intelligence, evidence-gap recommender ("find out more"), flood-crowd and crowd-flow coordinators, welfare prioritisation; decision service, router and assurance |
| Plan and fund | Proposal Console and drafter (ADR-0071); Project Console and engine; Finance Console and engine; fund-flow engine; Funder Console and funding engine (ADR-0072); Resource Tracking |
| Execute | public-expenditure works (sanction, tender, agreement, bill of quantities, measurement bill, quality test, completion, payment); Tasks; field reports; waste collector; transit actuator (a machine actor) |
| Assets | works linked to `geo.road` and `geo.road_segment` only |
| Serve | each organisation's website, assistant and services; water and waste consoles |
| Measure | effectiveness engine, results ledger and Results Console, Public Expenditure Dashboard, Service Intelligence, the PM2.5 model's evaluation |

Missing:

1. **Quality is not uniform.** Provenance and confidence are carried by many records but not all; freshness is checked
   by a few drivers, not as a rule; downstream stages do not refuse or flag stale or low-confidence inputs.
2. **Uncertainty does not travel.** Interpolations and predictions do not all carry their uncertainty into hotspots
   and recommendations, so a recommendation cannot say how sure it is.
3. **Predictions are not checked against what happened.** Only the PM2.5 model is evaluated; flood and heat
   predictions are not scored after the event.
4. **A hotspot cannot start a proposal**; proposals start from welfare priorities only.
5. **Projects and works are separate models** (`project.project` and `works.work_order` do not refer to each other).
6. **No register of assets, fixed or movable.** Nothing records a drain's condition, or where the ward's pumps are now.
7. **Recommendations cannot become dispatches.** "Move four pumps to ward 12" has no path to a task for the crew that
   moves them, or to the pumps' new location.
8. **Service requests do not land on assets**, and outcomes are not checked against the hotspot that started the work.
9. **Built for one place, before the current rules.** Works, funding, plan and flood components were built for single
   pilots (Janaagraha, HUDD and MoHUA, Lucknow, Nashik) and before officer authority per step, organisation roles,
   Tasks and organisation keys; several are administrator-only.

## Decision

1. **Quality is part of every record, and checked at every stage.** Every sensed or derived record carries `prov`
   (source, method, inputs), `confidence`, and freshness (`observed_at`, and the source's expected interval). Each
   stage declares the quality it needs; inputs below it are flagged on the output, not silently used. The data
   catalogue shows, per source, how fresh and how complete it is.

2. **Derived layers carry uncertainty.** Interpolations and predictions are records with the method, the inputs, a
   valid time and horizon, and an uncertainty (an interval or a spread, as ADR-0070 sets out). Hotspots and
   recommendations carry it forward, so every recommendation states how sure it is and what it rests on.

3. **Predictions are scored.** When the predicted time passes, the platform compares prediction with observation and
   records the skill per model, place and horizon. Recommendations from a model with poor skill say so.

4. **A hotspot is a record.** `planning.hotspot`: what, where (cell, ward or asset), *current* or *predicted* (with its
   valid time), horizon (*operational*, *annual plan*, *master plan*), severity, the indicator and its value, the
   evidence and the engine that found it. Engines write hotspots as recommendations; a person accepts, merges or
   dismisses them. The horizon decides the path: operational → a dispatch or task; annual plan → a proposal; master
   plan → City Plan.

5. **Recommendations become decisions, and decisions become work.** A recommendation names the hotspot, the action, the
   expected effect and its confidence. A person decides through the decision service. An approved operational
   recommendation becomes a **dispatch**: tasks for the crews, and the movement of the resources it names. An approved
   capital recommendation becomes a proposal that cites the hotspot (ADR-0071).

6. **A project owns its works.** `works.sanction` and `works.work_order` gain `project`; every bill and payment charges
   the project's budget through the finance engine (`finance.post`), so plan against actual, fund flow and the works
   register are one set of figures.

7. **Assets, fixed and movable.** A new `asset` domain (today's `asset.*` model files are renamed `model.*`):
   - `asset.item`: fixed assets (road segment, drain, culvert, streetlight, building, park, water main) and movable
     ones (pump, tanker, vehicle, generator, barrier), with class, owner unit, capacity, value, design life, and the
     twin feature it corresponds to;
   - `asset.location`: where a movable asset is, over time (a time series, ADR-0154), and its status (available,
     deployed, under repair);
   - `asset.condition`, `asset.maintenance_plan` and `asset.maintenance`: inspections, what is due, what was done.
   Completing a work creates or updates the fixed asset; completing a dispatch records the movable asset's new place.
   Both refresh the twin.

8. **Serving is what the asset does.** An asset's operation is recorded against the hotspot it was sent to (the pump
   ran 6 hours at ward 12; the water level fell). A service (Service Studio) may ask "which drain?", so a request
   lands on the asset; repeated requests raise its maintenance priority and can become a hotspot.

9. **Measure closes both loops.** Each dispatch and project records the change in its hotspot's indicator (*closed*,
   *reduced*, *unchanged*), and the prediction behind it is scored (decision 3). The effectiveness engine and the
   Results Console report against hotspots.

10. **Generic, installable, on the current rules.** The components are assembled into certified solutions any
    organisation installs from the Marketplace without code: **City Intelligence** (stages 1–5: quality checks,
    interpolation, prediction, hotspots, recommendations, for a chosen set of hazards and indicators), **City
    Operations** (dispatch, movable assets, crews — the operational loop) and **City Works and Finance** (proposal,
    project, works, ledger, fixed assets — the capital loop). No city, agency or portal is built in (configuration
    only); steps run under officers' own roles, as Tasks with pick up; consequential acts (approving a dispatch,
    sanction, award, payment, completion) are signed by the acting officer; nothing but configuration is
    administrator-only. **Org Foundation: Basic ERP** stays the organisation's own finance, HR and payroll, on the
    same ledger.

11. **AI proposes along the whole loop; people decide.** Engines check, fill in, predict, find hotspots and recommend;
    every transition that commits people, money or assets is a person's recorded decision.

12. **Across organisations.** Hotspots, recommendations and projects may be shared up the jurisdiction for funding
    (ADR-0072), and resources across neighbouring organisations (a city borrowing a district's pumps) under a mandate
    (ADR-0147); a partner sees the hotspot, the request and the outcome, not the organisation's other records.

## Build

| Stage | What |
|---|---|
| 1 | Quality rule: freshness on every source; stages flag stale or low-confidence inputs; the catalogue's quality view |
| 2 | `planning.hotspot` from flood-risk and quality of life, current and predicted, with uncertainty; a Hotspots view (map and list) to accept or dismiss |
| 3 | The operational loop: movable assets and their locations; a recommendation approved as a dispatch → Tasks → new locations; outcome recorded; prediction scored |
| 4 | The capital loop: proposal from a hotspot; `project` ↔ `works`; bills on the project budget; fixed assets on completion |
| 5 | Requests on assets; maintenance plans; outcome against hotspot on evaluation |
| 6 | The three solutions, generic, officer roles, Tasks; installed and run in a new organisation with no code |

## Worked examples (the acceptance paths)

**Operational (hours).** At 2 pm the forecast gives 60 mm tonight. Rain-gauge gaps are filled by interpolation; the
flood model predicts waterlogging in three cells of ward 12 by 10 pm (confidence 0.7). A hotspot is raised; the
advisor recommends moving four pumps from the depot, which the map shows are available. The duty officer approves;
crews pick up the tasks; by 7 pm the pumps are recorded at their new places. Overnight they run; waterlogging lasts
2 hours instead of the 6 predicted without them; the prediction's error is recorded.

**Capital (years).** The same cells are hotspots after most heavy rain. The engineer accepts the hotspot for the
annual plan; the drafter proposes a 600 m storm drain, citing it; the commissioner approves; tender, contract and
bills follow, each charging the project. On completion and quality tests the drain becomes an asset and the flood
model's inputs change; after the next monsoon the evaluation records the hotspot as *reduced*.

## Acceptance tests

- A stale rain-gauge feed is flagged on the flood prediction that used it.
- A prediction carries its uncertainty; the recommendation built on it states its confidence.
- After the predicted time, the prediction is scored against observation.
- An approved dispatch creates crew tasks; completing them records the pumps' new locations on the map.
- An accepted hotspot starts a proposal that cites it; a bill on its project reduces the project's available budget.
- Completing a work creates the asset; a request names the asset; three in a month raise its maintenance priority.
- Each dispatch and project records the change in its hotspot; the hotspot's status follows.
- A new organisation installs the solutions and runs both worked examples without code, each step by a posted officer.

## Open questions

1. Valuation and depreciation of fixed assets (accounting standards for local bodies) and their place in the ledger.
2. Live tracking of movable assets (GPS devices, or crews reporting) and its privacy for the crews.
3. Standing rules for the operational loop: which dispatches may be approved in advance, within what limits.
4. Contractors as network participants (signed bills, payment receipts).
5. Keeping master-plan hotspots consistent with the statutory master plan.
