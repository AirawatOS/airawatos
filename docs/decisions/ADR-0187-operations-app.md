# ADR-0187 — Operations app: monitoring runs, automations and services

**Status:** Proposed. Stage 1 was approved by the owner on 2027-01-01 ("something like PerfMon in Windows or the top command") and is built and deployed on staging. Stages 2 and 3 are proposals.
**Date:** 2027-01-01
**Related:**
- ADR-0062: the scheduler is platform infrastructure.
- ADR-0092: Settings is the organisation's one configuration console.
- ADR-0160: runs use the installed version.
- ADR-0176 D2: App Host acts as the signed-in person; its own account only reads.
- ADR-0179: mobile-ready apps.
- ADR-0185: Studio Debug runs and their receipts.
- Reuse platform mechanisms: notifications go to the bell and the Task Inbox; approvals go through a service workflow.

## The problem

Nobody can see what is running in an organisation, what failed, or why, without ssh access to the host. Every one of these incidents on staging was found by someone reading container logs or the database:

- **Chain runs skipped for hours.** The scheduler refused them with "installed-artefact-missing … the network refused the lookup (HTTP 500)". This happened to six engines in airawatdeveloper on 2027-01-01, and again during this ADR's deployment.
- **A schedule switched off by an uninstall.** Uninstalling aq-qa 0.2.1 switched off its schedule. Reinstalling did not switch it back on, and nothing said so.
- **A feed fetched the wrong area for ten days.** CAMS fetched Delhi instead of Kanpur. 31,577 rows were later withdrawn.
- **The AI provider refused its key for three days.** Every assistant, Studio and Settings call failed with "Key is blocked".
- **A Studio Debug run failed with an unexplained HTTP 500.** The cause was a kernel statement timeout, visible only in the kernel's log.

The information exists, but it is scattered across several places:
- the `platform.schedule` records (the scheduler stamps the last run and its status on them);
- the scheduler's memory (recent runs, pin alerts, in-flight runs);
- `platform.ingestion_run` records (chain runs and data-freshness checks);
- `platform.component_installation` records (uninstalls and the automations they switched off);
- App Host's Studio Debug receipts;
- the model gateway and App Host's provider-key status;
- each service's health endpoint.

## Decision

A separate, generic **Operations** app (`ds:airawatdeveloper:app/operations`) shows all of this in one place, in plain language. It works like `top`: it refreshes every 15 seconds (this can be paused), every table can be sorted, and it works on a phone at 390 px.

### Scope, stage 1: read-only

| View | What it shows |
|---|---|
| **Alerts** (a strip at the top) | Failing automations (how many times in a row and why). Runs skipped because the installed version could not be looked up or verified. Automations switched off by an uninstall. Automations whose component is not installed. Stale or unknown data. AI keys refused by the provider. Services not answering (platform administrators only). |
| **Now** | Runs in flight, with the component, start time, elapsed time and trigger. This includes Studio Debug runs. Also the next scheduled starts, and a quiet-window indicator (a configured window, today :42–:58 UTC). |
| **Automations** | Every schedule and subscription of the organisation: the component and its installed version, the cron in plain words (in the organisation's time zone, with UTC), on or off, last run and status, next run, failures in a row with the time they started, and why. Filters: failing, switched off. |
| **Runs** | The last 72 hours of scheduled runs (the scheduler keeps its last 200), chain run records, and Studio Debug runs. Each shows its status, duration and a plain-language reason. Tapping a run opens its log (Debug receipt or scheduler run) or the run record's source errors, window and totals. |
| **Data freshness** | For each source and stage, the latest data-freshness check: the newest data against what is expected, with stale and unknown data highlighted. It also shows, for every automation, how recently it last succeeded compared with its usual interval. This generic view works even in an organisation with no data-freshness engine. |
| **Services** (platform administrators only) | Health of the kernel, network, scheduler, model gateway, secrets, workflow, decision, identity, file store, runtime manager and App Host. AI providers (key set, not set, or rejected, with the provider's message). Recent unhandled platform errors, when the kernel provides them (`GET /v1/ops/recent-errors`). |

Nothing in the app or its route names a use case, a component or a provider. Every row comes from records or from the platform's own read endpoints. Reasons are worded by one generic rule table, based on scheduler statuses, pin-alert kinds, run-record `source_errors` codes and the last error line of a log (a failed platform call with its path and HTTP status, or a database statement timeout).

### Authority

- **Who sees what.**
  - An organisation's administrators and developers (`platform.tenant-admin`, `admin`, `platform.developer`, `studio.*`) see their own organisation.
  - Platform administrators (signed in to the operator organisation with `platform.steward`, `platform.tenant-admin` or `admin`) may switch to any organisation, and also see Services.
- **Whose token.** Reads use the signed-in person's own token. App Host adds two narrow GET routes: `/bridge/ops-overview` and `/bridge/ops-run-log`. There is no new write path and no new privileged endpoint.
- **One exception.** When a platform administrator looks at another organisation, its subscriptions (a platform control record type) are read with App Host's own read-only account, as the scheduler reads them. That organisation's run records stay readable only inside it, and the app says so.
- **Safe reads.** Kernel reads use equality filters only. That is the kernel's indexed fast path: record type, organisation prefix and current versions go into one SQL statement. Reads are paged (500 rows, at most 6,000 per record type, marked partial beyond that) and cached for 45 seconds. Nothing scans the registry's history.

### Data sources

- `platform.schedule`, through the scheduler's `/schedules` (falling back to the records if the scheduler does not answer).
- The scheduler's `/runs?tenant=`, `/inflight?tenant=` and `/alerts`, filtered again by organisation in App Host.
- `platform.subscription`, `platform.ingestion_run` (chain runs and data-freshness checks) and `platform.component_installation`.
- Installed versions from the kernel's installs list.
- Studio Debug receipts, from App Host's store.
- Provider-key status, from App Host's change records (never a key value).
- Service health endpoints.
- Kernel recent errors, when present.

## Stages 2 and 3 (proposed, not built)

- **Stage 2: alerts reach people.**
  - The same alerts go to the bell and, when someone must act, to the Task Inbox, through the existing notify mechanism.
  - Each alert type is a notification with an owner role: the organisation's administrators for failing automations, the platform administrator for a rejected platform key or a service that is down.
  - A repeat of the same alert is collapsed, and an alert clears itself once the condition is gone.
  - No new page. The Operations app links to the notification and back.
- **Stage 3: actions, with approval.**
  - Possible actions: run again, switch an automation back on (for example, after an uninstall switched it off), reinstall the installed version, and renew a key (a link to Settings).
  - Each action goes through a service workflow, and so through a case and the Task Inbox, with the approval its risk needs. For example, switching on an automation in another organisation needs that organisation's administrator.
  - Every action is recorded. The app itself never writes.
- **Also needed (platform):**
  - **A coverage check.** A data-freshness stratum that compares where data arrived with where it is expected (the organisation's cells or area), so a feed that fetches the wrong area shows up. The CAMS incident passed every freshness check, because the data arrived on time, just for the wrong place.
  - **Scheduler history that survives restarts.** The scheduler's run history is memory only, the last 200 runs, about 30 minutes on staging. Durable run records are needed, or every scheduled component should write `platform.ingestion_run`.
  - **A kernel read for newest records by time**, so run history does not grow with the number of records.

## Consequences

- Developers and administrators can see what failed and why, and open the log, without ssh. Today's incidents show up in the app.
- There is one more place to keep in line with the scheduler's status vocabulary. The rule table is the single place where those statuses are worded.
- Scheduled-run history is only as long as the scheduler's memory until the durable history above exists.
