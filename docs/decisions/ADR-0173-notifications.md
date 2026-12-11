# ADR-0173 — Notifications: one record, raised through the platform, delivered the way each person chooses

**Status:** Accepted (owner, 2026-12-11) — open questions decided the same day (below); build N1 started. Owner decision: **items that ask someone to act are created only by
workflows** (service workflow → case → Task Inbox); apps may only inform.
**Date:** 2026-12-11
**Related:** ADR-0171 (mobile clients — `notify.device`, push through the broker, My account → *Notifications*, its
stage M5), ADR-0152 (work allocation, absence and delegation), ADR-0151 (organisation roles), ADR-0063 (app
confinement — what an app may call), ADR-0091 (interaction verbs), the event outbox (`platform.event` + event relay),
PLAT-0002 (the reference notify service), the desktop work of 2026-12-11 (PQ-335…PQ-340: taskbar, launcher, chat alerts).

## The problem

Apps need to tell people about things — "your report is ready", "a document was shared with you", "a reading crossed
its limit" — and some things need a person to act. What exists today (checked in the code, 2026-12-11):

| Piece | What it does | Gap |
|---|---|---|
| `platform.inbox_item` 0.2.0 | One record per item, addressed to `user://` or `role://`; `kind` task / notification / decision; `status` unread / read / done; shown in the Task Inbox | Nothing but the Task Inbox shows it |
| ~15 places in the app-host | Write inbox items directly (workflow steps, escalations, knowledge review, network membership, case outcomes…) | Each in its own way; no rate limit, no preferences, no delivery record |
| `airawat-notify` (`/notify`) | Writes an inbox item for a caller inside the platform | Not reachable by apps; delivers nowhere |
| Event outbox + relay | Every `platform.event` is delivered at least once to the automation service | No "notify someone" action |
| Email sending (`/bridge/email`), SMS/WhatsApp intake | Per-organisation providers | Not connected to notifications |
| Desktop chat alerts (PQ-340) | Count, pop-up, browser notification — **for Chat only**, read state per browser | One app's private mechanism |

So: **apps cannot raise a notification at all** (they are confined and may not write `platform.inbox_item`), nothing
reaches a person who is not looking at the Task Inbox, nobody can say how they want to be told, and the one live
mechanism is specific to Chat.

## Decision

### 1. One record — the notification is a `platform.inbox_item`

Everything a person is told about is one `platform.inbox_item`, whoever raised it, so it is in one list, counted once
and delivered by one service. Version **0.3.0** adds (all optional, backwards compatible):

| Field | Meaning |
|---|---|
| `urgency` | `low` · `normal` (default) · `high` — drives channels and quiet hours |
| `app` | the component that raised it (for the badge on its tile and per-app limits) |
| `link` | where clicking takes the person: **a path inside the raising app** (`/apps/<id>/#…`) or a Task Inbox item — never an outside URL |
| `group` | items with the same group collapse into one ("3 new messages from Yash") |
| `dedupe_key` | a repeat with the same key updates the existing item instead of adding one |
| `expires_at` | information items disappear after it (default 30 days); tasks never expire |

Delivery is recorded separately in **`platform.notification_delivery`** `{item, recipient, channel, status, at, error}` — so the item
itself is not rewritten for every channel, and "was this person told, and how?" can be answered.

### 2. Two kinds of item, two ways in

| Kind | Who may create it | How |
|---|---|---|
| **Information** (`kind: notification`) — done, shared, mentioned, threshold crossed | Any certified component that declares it; the platform | The `notify` verb (§3) or an event rule (§4) |
| **Action needed** (`kind: task` or `decision`) — approve, review, respond, fix | **Only a workflow** — a step of a service workflow, on a case | Unchanged: the case engine writes the task; it can be assigned, delegated, escalated (ADR-0152) |

An app that wants someone to act starts or advances a **case** (it already can, through the service it belongs to);
the workflow creates the task. The `notify` verb refuses `kind: task | decision` and refuses `actions`. This keeps every
request for action auditable, assignable and escalatable, and keeps the Task Inbox the one place work lives.

### 3. Raising information: the `notify` verb

- Governed verb **`notify.send@0.1.0`**: `/bridge/notify` for apps, `ctx.notify(...)` in the `aos` SDK for drivers and
  engines. Body: `{to, title, body?, urgency?, link?, group?, dedupe_key?}`.
- **Declared, like writes.** A component's `meta.yaml` carries `notifies: true` (derived by `aos meta` from the code,
  as reads and writes are); certification shows it; an undeclared call is refused.
- **Recipients:** a person or a role **in the component's own organisation**. A role is expanded to its holders when
  delivered, respecting absence and delegation (ADR-0152). Other organisations: only between organisations that share a
  network, through the network — specified with cross-organisation chat (separate ADR).
- **Content rules:** plain text; title ≤ 120 characters, body ≤ 500; `link` only inside the raising app.
- **Limits:** per app per recipient (default 30 an hour) and per app per organisation (default 2 000 a day); over the
  limit, items collapse into one "*App* sent you N more notifications". An organisation's administrator can change the
  limits or switch an app's notifications off.

### 4. Raising information without code: event rules

An organisation's administrator can say "when *this* happens, tell *these people*" without a developer: a
**`notify.rule`** `{on: <record type>[, where: simple field conditions], to: role | person, title, body, urgency}`.
Rules run in the **existing automation service** that the event relay already feeds — a notify rule is an automation
subscription whose action is `notify.send`. Set up in Org Setup → *Notifications*, which lists the organisation's
rules. Rules create information items only (§2).

### 5. One delivery service

The existing **`airawat-notify`** becomes the dispatcher. For each new item: resolve recipients → read each person's
preferences (§7) → send on each chosen channel → record `platform.notification_delivery`.

| Channel | Reaches the person when… | Stage |
|---|---|---|
| **Task Inbox** | always — every item lands here; the durable list | exists |
| **Desktop** — bell with count, list, pop-ups, a count on each app's tile | signed in to the desktop | N1 |
| **Browser notification** (tab open, in the background) | the person turned alerts on | N1 |
| **Push** — Web Push, then FCM/APNs | the browser or app is closed — **ADR-0171 M5** (`notify.device`, broker egress, no personal data in the payload) | N3 |
| **Email** — at once for urgent items and tasks; optional daily summary | always | N2 |
| **SMS / WhatsApp** | the organisation has a provider and the person a number | N6 |

### 6. The desktop: one bell instead of one mechanism per app

- A **bell** in the top bar with the number of unread items plus open tasks; clicking opens a list (newest first,
  grouped), each with its link, *Mark read*, and *Open Task Inbox*.
- **Pop-ups** for new items (urgent ones stay until dismissed); a **count on each app's tile and taskbar chip** from
  the items whose `app` is that app.
- One cheap check, **`/bridge/attention`** (counts and the newest items for the signed-in person), every 15–30 s;
  server-sent events can replace polling later without changing anything else.
- **Chat moves onto it:** each conversation raises one grouped item (`group` = conversation, `dedupe_key` per
  conversation), marked read when the conversation is read — read state then follows the person across devices, and
  the Chat-specific polling of PQ-340 is retired.
- **Opening an item marks it read** wherever it is opened (desktop, Task Inbox, the app itself through
  `notify.mark_read`).

### 7. People choose; organisations set the defaults

My account → **Notifications** (the page ADR-0171 already names): for each urgency and for tasks, which channels;
quiet hours (urgent items and tasks may break through, if the person allows); a daily summary at a chosen time; and
per app, *mute*. An organisation's administrator sets the defaults for new people and may forbid a channel. Defaults
proposed: tasks → Task Inbox + desktop + email; urgent information → Task Inbox + desktop + browser; normal and low →
Task Inbox + desktop.

### 8. Privacy

- Push and SMS carry no personal data (ADR-0171): "You have a new task", "You have 2 new notifications".
- Email by default carries the title and a link, not the body; an organisation may allow the body.
- Pop-ups show title and body only on the person's own signed-in desktop.
- Every delivery is recorded (`platform.notification_delivery`); items are visible only to their recipients (role items to the
  role's holders), the same rule the Task Inbox applies today.

## What does not change

- Workflows, cases and the Task Inbox remain the **only** way to ask someone to act.
- `platform.inbox_item` stays the record; existing items stay valid (new fields optional).
- Apps stay confined: they reach notifications only through the declared `notify` verb.

## Build

| Stage | What | Where | Days |
|---|---|---|---|
| N1 | `platform.inbox_item` 0.3.0 + `platform.notification_delivery`; `notify.send` verb (`/bridge/notify`, `ctx.notify`, `notifies:` in meta, limits); `/bridge/attention`; desktop bell, pop-ups, tile counts; Chat raises grouped items, PQ-340 polling retired | staging | 4–5 |
| N2 | Preferences (My account → *Notifications*, organisation defaults); email at once + daily summary through `/bridge/email` | staging | 3 |
| N3 | Push — **ADR-0171 M5** (Web Push first) | university-dev → staging | (M5) |
| N4 | `notify.rule` as automation subscriptions; Org Setup → *Notifications* | staging | 3 |
| N5 | Move the ~15 direct writers onto the record's new fields and the delivery service (tasks stay with the workflow engine) | staging | 2–3 |
| N6 | SMS / WhatsApp where an organisation has a provider | an organisation that needs it | 2 |

## Acceptance tests (each must fail safely)

- An app without `notifies` in its certified meta cannot notify; an app cannot create a task or decision, add
  `actions`, link outside itself, or notify another organisation's people.
- A role item reaches the role's current holders — and the delegate of an absent holder — and nobody else.
- Over the limit, items collapse into one; an administrator can switch an app's notifications off.
- Opening an item anywhere marks it read everywhere; a grouped chat item counts once.
- Quiet hours hold for normal items; a person who muted an app gets nothing from it except in the Task Inbox.
- Push and SMS payloads carry no personal data; email carries the body only where the organisation allows it.
- Every delivery has a `platform.notification_delivery` record; a failed channel is retried and then marked failed, never silently lost.

## Owner decisions (2026-12-11)

All three accepted as proposed: email by default for tasks (title + link only; no email by default for information
items); limits of 30 an hour per app per person and 2 000 a day per app per organisation; information items expire
after 30 days, tasks never.

## Questions as asked

1. **Email by default for tasks?** Proposed: yes (title + link only). Information items: no email by default.
2. **Limits:** 30 an hour per app per person and 2 000 a day per app per organisation — acceptable starting values?
3. **Expiry:** information items disappear after 30 days (tasks never) — acceptable?

## Alternatives considered

- **Let apps write `platform.inbox_item` directly.** Rejected: no declaration, no limits, no way to stop an app
  creating tasks outside a workflow.
- **Each app keeps its own notification mechanism** (as Chat does today). Rejected: N mechanisms, N badges, no
  preferences, no audit.
- **A separate notification record type.** Rejected: the Task Inbox, escalation and delegation already work on
  `platform.inbox_item`; a second record would split the list.
- **WebSockets / server-sent events now.** Deferred: a 15–30 s check is enough at today's scale and needs no
  long-lived connections; the attention endpoint can be streamed later without changing callers.
