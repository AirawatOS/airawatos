# Model Lab as the platform's experiment capability — proposal

**Status:** Proposal · 2026-12-20 · **Owner decision:** extend Model Lab and do not build an air-specific researcher app.
Model Lab runs regression, classification, forecasting, spatial interpolation, anomaly detection, ranking and
simulation experiments. Domain algorithms stay in their own analytical engines.

Paths are in the monorepo (`mono-imp`) unless marked **[A]** (the Airawat working repo).

## 1. What exists today (verified)

- **The app** is one static page: `components/apps/model-lab/dist/index.html`, 375 lines, plus `meta.yaml`. The
  meta says it tests language models (`meta.yaml:1-4`). It requires `intelligence.eval_case/eval_run/eval_result`,
  `intelligence.provider` and `knowledge.document`, and writes only `eval_case` and `eval_run` (`meta.yaml:13-14`).
- **Bridge use:** `q()` pages through `/bridge/query` (`index.html:36-41`), `save()` calls `/bridge/save`
  (`:42`), and `runEngine()` calls `/bridge/run` with `component: ds:airawatdeveloper:engine/model-eval`
  (`:30`, `:44`).
- **How a run starts:** the app saves an `eval_run` with `status: pending`, the suite, the models, the requester
  and a note. It then starts the engine with string env vars only (`CASES`, `THINKING`, `MAX_TOKENS`) and no run
  id (`:270-272`). The engine therefore finds pending runs on its own. `/bridge/run` returns immediately
  (`core/app-host/app_host.py`, `_bridge_run`, dispatched at `:3093`), and env values reach the engine as
  `--set KEY=VALUE` strings (`_do_run`).
- **Scoring is done by the engine.** Results carry `score`, `metrics`, `latency_ms`, `usage` and `served_by` per
  case (`:333-357`). The "Pick" view (ADR-0134) already ranks candidates on **the cases they all answered**
  (`:276-313`). That is the common-population idea in its first form.
- **Layout:** a viewport meta (`:2`) but no `@media` rule, so no phone layout.
- **Schemas:** there is no governed schema for `intelligence.eval_*` in `constitution/` or `platform-spec/` of
  the monorepo, nor in `platform-spec/operator/legacy-staging/tenant-bootstrap/manifests`. Only
  `constitution/domains/schemas/intelligence.provider.schema.json` exists. `air.model` and
  `air.feature_matrix` have none either; their shapes exist only in code. ADR-0134 **[A]**
  (`docs/decisions/ADR-0134-urban-visual-intelligence-benchmark.md:6,42-61`) describes `eval_case` v0.2.0
  and its scorers in prose only.
- **The air.model pattern** (`components/system/engines/pm25-model/run.py`): it reads the
  `air.feature_matrix` manifest, then the Parquet blob (`:57-80`). It trains a challenger, scores it
  leave-station-out with GroupKFold (`:148-158`), and gates it: the challenger needs `r2 ≥ MIN_R2` and
  `≥ incumbent_r2 + MIN_IMPROVE` (`:35-36`, `:167-176`). It writes `air.model` at a stable champion id, or at a
  `…/challenger/<ts>` id when rejected (`:178-188`), with `algo`, `file_id`, `feature_cols`, `hyperparams`,
  `metrics`, `trained_on`, `validation`, `champion`, `verdict`, `gate`. Inference loads only the champion slot
  (`:196-211`). Missing: input hash, seed, truth-set identity, what the model estimates, and a real code
  version (the record hard-codes `@0.6.0`).

## 2. The generic experiment model

### Record types

Three new versions and two new types, all additive, so today's LLM and vision suites keep working.

**`intelligence.eval_case` v0.3.0** keeps item suites and adds only `task_type`. Tabular rows live in datasets,
not cases.

**`intelligence.eval_run` v0.3.0** becomes *the experiment*. Its fields:
`task_type`; `mode` (`retrospective | nowcast | forecast`); `issue_times` and `horizons` (forecast and nowcast);
`datasets[]` as `{dataset_ref, sha256, role: train|eval|population|truth|faults}`; `target {column, unit, estimand_ref}`;
`feature_spec {feature_set, columns[], transforms, availability_lag}`;
`split {kind, group_column, folds, buffer_m?, holdout?}`;
`exclusion_policy` (`leave-sensor-out | leave-location-out | leave-group-out | leave-network-out | none`);
`population_ref`; `truth_sets[]`; `fault_injection[]`;
`candidates[]` as `{id, engine: component@version, model_config, model_ref?}`; `seed`;
`code_versions {engine, scorer, source_digest}`; plus `status`, `requested_by/at`, `finished_at`, `summary` and
`note`, which already exist.

**`intelligence.eval_result` v0.3.0** holds one record per candidate × truth set. Its fields: `run_ref`,
`candidate`, `truth_set`, `predictions_ref` and `sha256`, `population_n`, `predicted_n`, `coverage`, `common_n`,
`metrics` (on the common population), `metrics_own` (on everything that candidate predicted), `breakdowns {dimension: {value: metrics}}`,
`folds[]`, `leakage_check`, and `error`. The per-case fields (`case_ref`, `score`, `latency_ms`, `usage`) stay for
item suites.

**`intelligence.dataset`** (new) is `air.feature_matrix` made generic. Its fields: `kind`
(`feature_matrix | truth_set | population | predictions | faults | fault_injected`), `file_id`, `format: parquet`,
`sha256`, `row_count`, `columns[] {name, type, unit, role: key|time|location|group|feature|target}`, `time_range`,
`extent`, `estimand` (truth sets), `quality_tier`, `lineage[] {dataset_ref, sha256}`, `produced_by {component@version, run_ref}`,
`visibility`, `domain`.

**`intelligence.model`** (new) is `air.model` made generic. Its fields: `family`, `task_type`, `domain`,
`estimand {quantity, reference, unit, averaging}`, `modes[]`, `algo`, `format`, `file_id`, `feature_spec`,
`trained_on[] {dataset_ref, sha256}`, `code_version`, `seed`, `hyperparams`,
`validation {experiment_ref, truth_set, metrics}`, `slot` (`champion | challenger | retired`), `gate`,
`incumbent`, `verdict`. `estimand.reference` is the field the owner asked for. Its values are
`physical_ambient` (what reference-grade monitors measure), `network_consensus`, or `vendor_response:<vendor/model>`.
A model's score against a truth set with a different estimand is labelled **agreement**, never **accuracy**.

### Task types and standard metric sets

The scorer computes every one of these.

| Task | Metrics |
|---|---|
| Regression | RMSE, MAE, mean bias, R², Pearson r, normalised RMSE; with intervals: interval coverage, mean width, CRPS |
| Classification | accuracy, macro-F1, per-class precision/recall, confusion matrix; with probabilities: AUROC, AUPRC, Brier, calibration error |
| Forecasting | the regression set **per horizon**, skill vs persistence and vs climatology, CRPS, threshold events (POD, FAR, CSI) |
| Spatial interpolation | the regression set on held-out locations, broken down by distance to the nearest training site; Moran's I of residuals |
| Anomaly detection | event-level precision/recall/F1, detection delay, false alarms per sensor-day, recall per fault type |
| Ranking | NDCG@k, precision@k, Spearman ρ, Kendall τ |
| Simulation | error against observed outcomes where they exist; distribution distance (KS, Wasserstein); spread across the ensemble |

### Truth sets

A truth set is an `intelligence.dataset` of kind `truth_set` with its estimand and quality tier. Results are
kept per truth set, never pooled: for example `reference-stations` (physical ambient) and `lowcost-consensus`
(network consensus), shown side by side under different labels.

### Evaluation populations and coverage

A population is a frozen, hashed dataset of evaluation keys (entity, location, time, horizon), fixed before
any candidate runs. The headline scores every candidate on the **common population** (keys all compared
candidates predicted). Coverage (`predicted_n / population_n`) and `metrics_own` are shown separately, so no
candidate is ranked on an easier set. A `min_coverage` setting may exclude a candidate, and says so.

### Splits per task

- **Regression and interpolation:** group k-fold. A location group contains every sensor co-located within
  `buffer_m`. With leave-network-out, the model trains on one network and is tested on another.
- **Forecast:** rolling origin by issue time. A feature is used only if it was available by
  `issue_time − availability_lag`.
- **Nowcast:** the same rule with a horizon of 0.
- **Retrospective:** may use later data, and is labelled as such.
- **Classification:** stratified group folds. **Anomaly:** time-blocked folds. Modes never share a table.

The engine returns its fold assignment, and the scorer proves that no group appears in both train and test
(`leakage_check`).

### Synthetic fault injection

A `fault_injection[]` entry is `{type: drift|bias|spike|stuck|dropout|noise|clock_offset, selector, params, seed}`.
A generic step in Model Lab applies the entries to a **copy** of the input Parquet. That produces a
`fault_injected` dataset, whose lineage points to the source hash, and a `faults` label dataset for anomaly
scoring. Source records and source blobs are never written, and the step has no write grant on source scopes.

## 3. Execution contract

1. **Declaration.** A domain engine declares the verb in `meta.yaml`, the way lifecycle-engine does today:
   `verbs: { experiment: intelligence.experiment@0.1.0 }`. A new interface goes in
   `constitution/interfaces/intelligence.experiment.json`. The engine also lists the task types it supports.
2. **Request.** `/bridge/run` carries only strings, so Model Lab saves the `eval_run` first (status `pending`).
   It starts the engine with `VERB=experiment` and `EXPERIMENT_REF=<id>`; the configuration lives in the record.
3. **Engine work.** The engine reads the record and checks the `sha256` of every input. It trains and predicts
   per fold and per candidate with the given seed. It then writes:
   - **one predictions Parquet** to the filestore, with the key columns, `fold`, `candidate`, `y_pred`, and where
     they apply quantiles, class probabilities, `issue_time`, `horizon` and `score`;
   - **an `intelligence.dataset`** of kind `predictions`;
   - **an `eval_result` stub per candidate:** `predictions_ref`, `sha256`, `code_version`, `seed_used`,
     `train_n`, the fold assignment, optionally `model_ref`, and `status: predicted`.

   The engine computes no headline metrics.
4. **Scoring.** Model Lab's generic scorer engine joins predictions to each truth set on the population,
   computes the task's metric set, breakdowns, coverage and leakage check, and completes the `eval_result`s. The
   app reads only these summaries, never row data.
5. **Several engines:** each candidate engine runs separately against the same population and truth sets.
6. **Promotion** reads `intelligence.model.validation.experiment_ref`; human approval goes through the service
   workflow to a Task Inbox case.

pm25-model already reads the manifest and Parquet and trains per fold; it needs one `experiment` path that
writes predictions instead of its own LSO metrics.

## 4. UI changes

- **Tabs:** Suites · **Experiments** · **Datasets** · Models (registry: estimand, slot) · Runs · **Compare**.
- **Experiment builder,** one step per screen: task type → datasets (hash shown) → target and estimand →
  features → split and exclusion → mode, issue times, horizons → population → truth sets → fault injection →
  candidates (engines declaring `experiment` for that task) with config and seed → review the record as JSON → Run.
  "Clone" re-opens a past experiment with a new seed or one changed field.
- **Compare:** one table per truth set (estimand and accuracy/agreement label in the header): common-population
  metrics, `common_n`, a **coverage** column, own-population metrics.
- **Breakdowns:** metrics per sensor, location, vendor, network, season, hour, horizon, distance band or fault type.
- **Provenance panel:** input hashes, feature spec, split, seed, engine and scorer versions, source digest, and
  links to each record.
- **Phone:** add `@media (max-width: 600px)` rules. Tables become stacked cards with the headline metric and
  coverage. The builder shows one step per screen. Test at 390 px under the app CSP (PWA rule).

## 5. The missing model-eval source

`engine/model-eval` is referenced only at `components/apps/model-lab/dist/index.html:30` and `meta.yaml:3`; its
source is absent from the monorepo and from **[A]** (only ADR-0134 mentions it). It appears to exist only as an
installed component on staging.

Steps: (a) an operator copies its source out of staging's component store, read-only; (b) check it into
`components/system/engines/model-eval/` with `meta.yaml`, tests and `eval_*` v0.2.0 schemas derived from staging
records; (c) keep its model-calling part as the item-suite runner and move its scorers (norms F1; ADR-0134's
counts, labels, text) into the generic scorer engine.

Until (b) lands, every v0.3 change must stay additive so the running engine keeps working.

## 6. Staged delivery and tests

| Stage | Delivers | Proven by |
|---|---|---|
| S0 | model-eval source recovered; v0.2.0 schemas for `eval_*`, `air.model`, `air.feature_matrix` | existing staging records validate against the schemas; the engine runs one suite unchanged |
| S1 | ADR; `eval_*` v0.3.0, `intelligence.dataset`, `intelligence.model`, `intelligence.experiment` interface | schema tests; v0.2 records still valid |
| S2 | Generic scorer engine: metric sets, common population, coverage, breakdowns, leakage check | known-answer fixtures for every metric; a candidate with half coverage is not ranked on its own subset; a fold that leaks fails |
| S3 | pm25-model `experiment` verb (regression, leave-sensor/location-out, retrospective) | same seed and same inputs give the same predictions hash; its RMSE equals today's `persist_model` LSO RMSE on the same matrix; the reference and low-cost truth sets give separate results |
| S4 | UI: builder, Compare, provenance, Datasets, phone layout | 390 px browser test under the app CSP; clone reproduces a run |
| S5 | Nowcast/forecast modes, fault injection, anomaly detection | a feature newer than the issue time is refused; injection leaves source hashes and records unchanged, and the injector has no write grant on source scopes; per-fault recall |
| S6 | Champion gate on `intelligence.model` + experiment; `air.model` retired after migration | promotion only through the gate; approval as a Task Inbox case; INFER loads the same champion before and after migration |

Each stage ends with `make verify` green; staging changes go in PORT-QUEUE.
