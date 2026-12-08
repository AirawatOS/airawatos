# ADR-0171 — Mobile clients: app sign-in, an installable web app, push notifications and a client library

**Status:** Accepted (owner, 2026-12-08). Open questions decided the same day (below). Build: M1 first, in university-dev.
**Date:** 2026-12-08
**Related:** ADR-0082 (edge-trust offline relay, device credentials), ADR-0081 (personal agent), ADR-0139 amendment
(members sign in on the organisation's own site), ADR-0151 (organisation roles), ADR-0155 (website assistant),
ADR-0161 (operations), ADR-0170 (the assistant uses the organisation's systems), PQ-171 (no passwordless sign-in for
privileged accounts).

## The problem

People reach AirawatOS on phones in four ways today, all of them through the browser or a message:

| Today | What it gives |
|---|---|
| Platform apps in the phone's browser | Full apps, signed in with a browser session (Field Report also queues captures offline and uses location) |
| Mobile-number sign-in (OTP) | Residents and members sign in without a password |
| WhatsApp, SMS, generic message intake | Report or apply without any app |
| Offline relay (ADR-0082) | Registered devices sign captures made with no signal; the relay verifies and files them |

Four things a mobile developer needs are missing (checked in the code, 2026-12-08):

1. **No way for a mobile app to sign a person in.** Tokens come from a browser session, an OTP page, or (for a
   network member's servers) a client-credentials endpoint. A third-party or own-brand app has no standard, safe way
   to obtain a person's token — so it either embeds a web view and scrapes a session, or calls from its own server.
2. **No installable app.** The desktop and its apps have no web app manifest or service worker: they cannot be added
   to the home screen, and apart from Field Report nothing survives a dropped connection.
3. **No push notifications.** A new task, a decision or a late completion reaches a person only when they next open
   Home or the Task Inbox, or by SMS/WhatsApp where an organisation has set those up.
4. **No client library.** The `aos` SDK is for components that run on the platform. A mobile or web client calls raw
   HTTP endpoints and re-implements sign-in, refresh, paging and retries.

## Decision

All four are **generic platform features**, configured per organisation, never built for one use case.

### 1. App sign-in: OAuth 2.1 authorisation code with PKCE

- **Registered apps.** A governed record type `identity.client`: `{name, publisher, kind: native | web, redirect_uris,
  scopes, organisations, status: proposed → approved | refused → retired}`. A platform app (our own) is approved by the
  platform (airawatplatform builds, airawatstandards approves). An organisation's own app is approved by that
  organisation's administrator, for that organisation only — through a case in the Task Inbox, not a new page.
- **The flow.** The app opens the system browser (never an embedded web view) at the organisation's sign-in page with
  a PKCE challenge. The person signs in **exactly as they do today** — OTP for residents and members, password for
  staff and administrators (PQ-171 rules unchanged) — and sees a consent screen naming the app and what it may do.
  The app receives a code at its redirect (an app link / universal link, or a custom scheme for native apps) and
  exchanges it for tokens.
- **Tokens.** A short-lived access token (15 minutes) for one organisation, carrying only the approved scopes, and a
  refresh token that **rotates** on every use (a replayed refresh token revokes the whole chain). Stored by the app in
  the OS keystore (Keychain / Keystore), never in plain storage.
- **Scopes** map onto what the platform already enforces — no new permission model: `records:read`,
  `records:write`, `files`, `assistant`, `tasks`, `operations`. A token can never exceed the person's own roles: a
  scope narrows what the person could do, it never widens it.
- **The person stays in control.** My account → *Apps and devices*: every app holding a token, when it was last used,
  and **Sign out of this app**. An administrator can retire an app for the whole organisation.
- **Optional device binding.** An organisation that registers its devices (ADR-0082) can require that tokens for a
  given app be bound to a registered device key (proof of possession), for field staff on shared phones.

### 2. An installable web app (the desktop and its apps)

- The app host serves a **web app manifest** (name, icons and colours from the organisation's profile, G-02) and a
  **service worker** for the desktop.
- The service worker caches **only the app shell** — code, styles, icons — so the desktop opens instantly and shows a
  clear "offline" state. **API responses are never cached** by the platform: records may be personal or restricted,
  and a shared phone must not keep them.
- **Queued writes, opt-in per app.** An app that declares `offline_writes: [<record types>]` in its manifest gets a
  platform queue (the Field Report pattern made generic): writes made offline are stored on the device, sent when the
  connection returns, each with an idempotency key so a resend never duplicates, and shown to the person as
  *waiting to send* until confirmed. Conflicts (the record changed meanwhile) come back to the person, never silently
  overwritten. Certification checks that the declared types are not sensitive, or that the app requires device
  binding (owner decision 4).
- The organisation's website (`/t/<organisation>`) gets the same manifest, so residents can add it to the home screen.

### 3. Push notifications as a governed channel

- Push sits **beside** SMS, WhatsApp and email as a delivery channel for things the platform already raises — a task
  assigned, a decision made, an application's status changing, a request completed late (ADR-0170) — not a new event
  system.
- **Registration.** A governed record `notify.device`: `{account, client, platform: fcm | apns | webpush, token,
  created_at, last_seen}`, written when the person allows notifications in an app or the installed web app, removed
  on sign-out or when the provider reports the token dead.
- **Sending** goes through the broker's governed egress to the provider (FCM, APNs, Web Push), with the provider keys
  in Vault and every send audited — the same path as any outbound call.
- **No personal data in the notification.** The payload carries a generic line ("You have a new task", "Your
  application was updated") and a link into the app; the details load only after the person opens it and is signed
  in. Lock screens and notification history never show content.
- **People choose.** My account → *Notifications*: which kinds, on which devices, quiet hours. An organisation chooses
  which kinds may be pushed at all.

### 4. A client library: `@airawat/client` (TypeScript)

One small library for web, React Native and other JavaScript clients, mirroring the `aos` SDK's names so developers
learn one vocabulary:

| Area | Calls |
|---|---|
| Sign-in | `signIn()` (PKCE via the system browser), `signOut()`, token refresh and keystore handled inside |
| Records | `get(id)`, `query(schema, where)` (follows every page), `write(record)`, `update(id, changes)` (latest version only), `history(id)` |
| Files | `files.put(blob)`, `files.get(id)` |
| Assistant | `assistant.ask(message)`, confirmations for writes (ADR-0081/0170) |
| Operations | `operation(name, params, body, {key})` with `refresh()` / `wait()` (ADR-0161) |
| Tasks | `tasks.mine()`, `tasks.decide(id, outcome, note)` |
| Offline | `queue` status and retry, when the app declared `offline_writes` |
| Push | `notifications.register()`, `unregister()` |

It adds no permissions of its own: every call is the platform API under the person's token. Native Swift/Kotlin
libraries are **not** in scope; native apps use the same HTTP API and sign-in flow, documented with examples.

## What does not change

Roles, scopes and record access are enforced by the kernel exactly as today; the broker remains the only way out;
OTP and password rules stay as PQ-171 set them; the WhatsApp/SMS/message intake and the offline relay keep working
unchanged; the platform's apps stay generic.

## Build

| Slice | Work | First where | Est. (days) |
|---|---|---|---|
| M1 | `identity.client` type; authorisation-code + PKCE endpoints, consent screen, rotating refresh tokens, scopes; My account → *Apps and devices* | university-dev | 4–5 |
| M2 | `@airawat/client` 0.1: sign-in, records, files, assistant, operations, tasks; an example Expo (React Native) app | university-dev | 3–4 |
| M3 | Web app manifest + shell-only service worker for the desktop and organisation sites | staging, all organisations | 1–2 |
| M4 | Opt-in queued writes (`offline_writes`), Field Report moved onto it | university-dev | 3 |
| M5 | `notify.device`; push through the broker (Web Push first, then FCM/APNs keys per organisation); My account → *Notifications* | university-dev | 3–4 |
| M6 | Optional device-bound tokens (ADR-0082 credentials) | a field organisation | 2 |

## Acceptance tests (each must fail safely)

- An app not approved for an organisation cannot start sign-in there; a retired app's tokens stop working at once.
- A token's scopes never exceed the person's roles; a `records:read` token cannot write.
- A replayed refresh token revokes the chain; *Sign out of this app* ends that app's access on the next call.
- The redirect only goes to the app's registered URIs; a mismatched redirect is refused.
- The service worker never serves a cached API response; signing out clears the app's local queue and caches.
- A queued write sent twice creates one record; a conflict is shown to the person, not overwritten.
- A push payload contains no personal data; a dead device token is removed; quiet hours hold.
- OTP sign-in is still refused for privileged accounts (PQ-171).

## Owner decisions (2026-12-08)

1. **An organisation's own app is approved by that organisation's administrator alone**, for that organisation
   only, through a case in the Task Inbox. The platform approves only the platform's own apps.
2. **Push provider keys:** one platform-wide FCM/APNs account for the platform's own app; an organisation that
   publishes its own branded app brings its own keys, stored in its Vault and used through the broker.
3. **React Native first:** `@airawat/client` covers web and React Native; no native Swift/Kotlin libraries for now
   (native apps use the documented HTTP API and sign-in flow).
4. **Offline writes never include sensitive record types by default;** an app may queue them only when it requires
   device-bound tokens (M6), and certification checks this.

## Alternatives considered

- **Embedded web views with the browser session.** Breaks password managers and phishing protection, and leaks
  sessions into apps; rejected — the system browser plus PKCE is the standard for native apps.
- **Long-lived API keys for apps.** No per-person consent, hard to revoke, easy to leak from an app bundle; rejected.
- **Full offline copies of records on the phone.** Personal data on shared and lost phones; rejected — shell-only
  caching plus opt-in queued writes covers field work.
- **A separate mobile backend.** A second permission model beside the kernel's; rejected — the client library is a
  thin layer over the same API.
