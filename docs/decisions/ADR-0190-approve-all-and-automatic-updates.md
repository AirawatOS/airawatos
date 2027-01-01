# ADR-0190 — "Approve all" in the Task Inbox, and keeping an organisation's installed apps up to date

**Status:** Proposed. The owner approved building both on 2027-01-01 ("yes, build 2 and 3 too"). They are built and tested for staging (PORT-QUEUE PQ-659, not yet deployed; monorepo PR airawat-stack/airawat, see PQ-659).
**Date:** 2027-01-01
**Related:**
- ADR-0048: generic Inbox actions.
- ADR-0080: Marketplace publish requests and the steward's decision.
- ADR-0163: each organisation keeps its own installed copies and upgrades itself.
- ADR-0176: delegated authority, no borrowed identities.
- ADR-0187: the Operations app.
- PQ-640: a reinstall offers back the automations the last uninstall switched off.
- PQ-655: a platform app serves the certified package of its newest approved version.
- PQ-658: Studio "⟳ Update all from repository" (one batch of publish requests).

## The problem

1. **One click per publish request.** PQ-658 lets a developer publish many components in one run, and each run creates a publish request per component. The steward then has to open and approve each one in the Task Inbox, even when every request in the batch passed its checks and carries a valid certificate.
2. **Every organisation updates by hand.** After an approval, platform apps are served at once (PQ-655). But an app or component that an organisation installed stays on its recorded version until that organisation's administrator installs the update. Patch releases pile up, and "installed version unrecorded" alerts appear when the records drift.

## Decision 1 — "Approve all": one decision pressed on several tasks

- **Which tasks can take part.** The code that produces a task declares it, as the task kind's per-step configuration. The declaration is a `bulk` field on the inbox item:
  - `choice`: which of the item's own buttons is pressed;
  - `label`: the words on the bulk button;
  - `kind`: only tasks of one kind are decided together;
  - `group`: an optional batch id, with its label;
  - `facts`: what the confirmation list shows for each task;
  - `eligible` and `why_not`: whether it may be decided together, and if not, why.
  
  The Task Inbox and the route never name a task kind. Marketplace publish requests are the first kind to declare it:
  - they are eligible only when certified, the certificate matches the submitted source, and the checks passed;
  - the batch id comes from PQ-658's tag (`batch`, or the notes line ending `batch: <id>`).
- **What the steward sees.**
  - For a batch: a bar "📦 <batch> — Approve all (N)".
  - Or they select several tasks by hand.
  
  Either way, a list opens. It shows every task with its component, version, checks and certificate. Tasks that are excluded or already decided are shown too, with the reason. Nothing is decided until the steward presses "Approve all (N)".
- **How it is decided — no new authority.**
  - The host re-reads every selected task from what is waiting for the signed-in person. It never trusts the page's copy.
  - It then presses each eligible task's own button through its own bridge, as the same person and account. This is exactly the request a single click sends.
  - So the service that owns the decision checks who may decide, and it writes its own decision and audit for each task, one by one. For publish requests, that is the network's steward check plus the "decided" record in the Task Inbox.
  - If one task fails, that failure is reported for that task, and the others carry on. A second run reports "already decided".
- **Route:** `POST /bridge/bulk-decide`, with `preview`, or with `decide` plus `confirm: true` and the list's choice. A cross-site request is refused.

## Decision 2 — "Keep installed apps up to date automatically": per organisation, off by default

- **The setting.**
  - It is an organisation setting, changed only by the organisation's administrator (`platform.tenant-admin`).
  - It is stored in the organisation's own `platform.component_config` record (`ds:<org>:platform/component_config/org-settings`), as `{enabled, set_by, set_at}`, together with the record's `updated_by`/`updated_at` and version history.
  - It is off by default, and can be switched off at any time.
  - Settings → Supply chain → Updates renders whatever organisation settings the host lists (`/bridge/org-settings`), so Settings stays generic.
- **Nothing happens for an organisation that is off.**
  - The setting is read in the organisation's own administrator's request, with their sign-in (the Task Inbox / desktop bell poll).
  - The platform never reads another organisation's settings, and never acts in an organisation on its own (ADR-0176).
- **When it is on.**
  - The check runs in the background, at most every 15 minutes while an administrator of the organisation is active, and at once after a steward approves a new version.
  - It compares every component the organisation installed with a recorded version (desktop apps and kernel installs) against the newest certified Marketplace version. Platform apps are excluded: the platform serves them (PQ-655).
- **A newer version is installed automatically only if both of these hold:**
  - it is a **patch or minor** update (same major number);
  - it asks for **no more access** than the installed version. Access means the declared roles, scopes, reads and writes, required record types, secrets, egress hosts, external inputs, runtime profile, import grants and members. These are read from BOTH versions' certified packages (bytes checked against their ids), plus the network's `declares` for their publish requests.
  
  The install goes through the existing install path (`_do_install`), acting as that administrator. It is recorded as `[pv] … version X recorded … by auto-update (enabled by <who switched it on>)`.
- **Otherwise, the organisation's administrators decide.** A major update, more access, access that cannot be compared, a solution, or a failed install all become a Task Inbox task with the reason. The task has two buttons:
  - "Install vX" — the normal install, as the administrator;
  - "Not now".
  
  A failed automatic install is also an Operations alert for that organisation.
- **Reinstall rules and per-organisation copies.**
  - A component the organisation uninstalled is not installed, so auto-update never brings it back.
  - Auto-update never restores the automations that an uninstall switched off (PQ-640). That remains the administrator's choice on reinstall.
  - Each organisation's own pinned copy is the thing that changes (ADR-0163).

## Consequences

- One batch from PQ-658 takes one decision from the steward instead of N. Each task still gets its own record, and failed or uncertified items can never be approved this way.
- Organisations that opt in get patch and minor fixes without anyone copying or installing by hand. Anything that widens access, or may break them, still waits for a person.
- **Open points.**
  1. **Major version for 0.x components.** For components below 1.0 (most on the platform), semantic versioning treats a minor bump as possibly breaking. Here only the first number counts as major, so `0.3 → 0.4` is installed automatically when it asks for no more access. The owner may choose to treat the second number as major below 1.0.
  2. **Workflow tasks.** Workflow tasks (`platform.task` from a service workflow) can take part once the workflow engine copies a step's `bulk_decision` config onto the task. This is not built yet.
  3. **Waiting for an administrator.** The background check waits for an administrator of the organisation to be active. An organisation whose administrators never sign in gets its updates on their next visit.
