# ADR-0160 — Runs use the installed version, not the latest certified one

**Status:** Accepted (owner, 2026-12-03). V0 done (report: docs/plans/university-tenant/06-adr-0160-v0-report.md). V1 done 2026-12-03: platform.component_asset@0.2.0 (optional `version`, `evidence_digest`); every publish writes `…/<name>-source--<version>` (app-host patch 121); 434 records backfilled for 167 components (owners signed in: steward, devrick), each digest equal to the listing's recorded digest. V2 shadow (scheduler SC3) then V2 for scheduled runs live 2026-12-03 17:39 (scheduler SC4, runtime-manager RM1, launcher L2: the installed version's source, verified against its digest in the listing history). Host-run engines live 2026-12-03 17:48 (app-host patch 122: the requesting organisation's installed version, verified, cached per version). Remaining: V3 — remove the fallback once the components without per-version records are republished.
**Date:** 2026-12-03
**Related:** ADR-0051 (point-of-use verification), ADR-0085 (universal delivery), ADR-0090 (certification), ADR-0150
(components as listings), ADR-0158 (environments and promotion: rule 8, "production installs only what was promoted").

## Context

Found on staging on 2026-12-03, while releasing `embed-chunks` 0.1.3:

- `university-staging` and `university-dev` had `embed-chunks` **0.1.2** installed, and the steward had **not yet
  approved** 0.1.3. At 13:57 both ran **0.1.3** ("[launcher] running certified 0.1.3").
- Janaagraha had **0.1.1** installed and had been running **0.1.2** since it was certified.

So publishing a version in Studio changes the code running in **every organisation that has the component**, at its
next run. The steward's approval, the organisation's upgrade, and ADR-0158's staging → production promotion do not
gate it.

Why:

1. **One source record per component, overwritten.** Publishing writes `platform.component_asset`
   `…/<name>-source` with the new source archive's file id. The record has no version. The scheduler takes the
   newest ("latest upload wins").
2. **One certificate per component.** The launcher verifies the source against the component's current certificate
   (`evidence_digest`). A certificate for an older version no longer exists, so an older source could not pass
   verification even if a run asked for it.
3. **The install record does not pin anything.** It keeps a `version` label and the component's certificate id, not
   a digest.

What already exists and makes pinning possible:

- The Marketplace listing's `history` records **each version's evidence digest**, signed into the network's store.
- The file store is content-addressed and write-once: every published source archive is still there. The source
  record's earlier registry versions point at them.
- Checked for `embed-chunks`: all six historical source archives match exactly one listed version by digest
  (0.1.0, 0.1.1, three republishes of 0.1.2, 0.1.3), using the launcher's own digest function.

## Decision

1. **Each published version keeps its own source record.** Publishing writes
   `platform.component_asset` `…/<name>-source@<version>` with `version` and `evidence_digest`, in addition to the
   existing latest record (kept for older readers). Nothing is overwritten per version.
2. **An install pins a version and its digest.** The install record gains `evidence_digest` (from the listing's
   history for that version). Upgrading changes both. Installing or upgrading remains the organisation
   administrator's act, from the Marketplace.
3. **A run uses the installed version.** The scheduler (and every host run path) resolves the source record for the
   installed `version`. The launcher verifies the source against the **installed digest**, which must also appear
   in the listing's history for that version (so a digest cannot be invented by editing an install record).
4. **New code reaches an organisation only by upgrade.** Publishing and approving make a version *available*; they
   do not change what any organisation runs. For an organisation with a pipeline, ADR-0158 rule 8 now holds for
   components as well as configuration.
5. **Development sandboxes keep running the latest draft** (Studio Test), as today: that path never ran installed
   code.

## Rollout

| Stage | Work | Risk control |
|---|---|---|
| V0 | Backfill: for every component, match each historical source archive to a listed version by digest; write the per-version source records; write `evidence_digest` into each install record from its installed version | Read-only check first: a report of installs whose version has **no** matching archive (they would stop running under V2) |
| V1 | Publish writes per-version source records (app host) | Additive; nothing reads them yet |
| V2 | Scheduler + host run paths resolve the installed version; launcher verifies against the installed digest + listing history | Shadow first: log "would run X, runs Y" for a day; then switch. A missing per-version source falls back to today's behaviour **with a loud warning**, never a silent upgrade |
| V3 | Remove the fallback once the V2 shadow log is clean | |

## Consequences

- An organisation runs exactly what it installed and tested; publishing can no longer change production code.
- Rollback is real: reinstalling an earlier version runs that version's verified source.
- Organisations that are behind stay behind until upgraded, so administrators need to see "update available" for
  their installs (to check in the Marketplace and Components app as part of V2).
- One known effect at switch-over: organisations currently running a newer version than they installed (e.g.
  Janaagraha `embed-chunks`: installed 0.1.1, running 0.1.2/0.1.3) would go **back** to their installed version.
  V0's report lists them so administrators can upgrade first.
- Estimate: V0 1 day, V1 0.5 day, V2 1.5 days (scheduler, host run paths, launcher), V3 later.

## Alternatives considered

- **Gate runs on steward approval only** (run the latest *approved* version). Still upgrades every organisation at
  once and ignores staging → production; rejected.
- **Keep certificates per version only, not sources.** The source of an older version still has to be found; the
  per-version source record is the simplest index; rejected as incomplete.
