# ADR-0169 — App egress goes through the broker: one door, one policy, one audit writer

**Status:** Proposed (2026-12-06). Owner direction 2026-12-06: "egress happens through the broker — shouldn't it be
writing it?"; for approval.
**Related:** MDK SPEC-0004 (component execution and the broker: the single door), PLAT-HOST-005 (an app holds no
component authority), PLAT-EGRESS-004 (the declared User-Agent), ADR-0077 (media plane: the broker is the only door for
*authority*), ADR-0130 (trusted core: gateways and components; egress policy), ADR-0124 (service identity),
ADR-0166 (capacity: audit volume), AirawatOS/platform-spec #24 (the egress audit fix this replaces).

## Context

AirawatOS has **two egress doors** today: two places where something inside the platform calls a server outside it.

| | Components (runs) | Apps (in the browser) |
|---|---|---|
| Door | the **broker**, inside the kernel: `POST /v1/fetch` | the **app host**: `_bridge_fetch` (`/bridge/fetch`) |
| Who is asking | the run, identified by its **run token** | the app (`app_id` in the request body) and the signed-in user (session) |
| Allow list | the component's declared `egress` (from the run token) | the app's declared `egress` (from its certified manifest) |
| Rate limit | per component and host (`_egress_allow`) | per app and host (`_app_egress_allow`) |
| User-Agent | the declared one (`_egress_ua`) | the declared one, built separately |
| Secrets / login | the secrets service injects them; the component never sees them | none |
| Cache | none | a cache on the app host's disk for successful image responses (map tiles, mostly) |
| **Audit** | **the broker writes it itself**, as part of the call (`_audit_egress`) | **the app host writes it with the signed-in user's own token** (patch 140; platform-spec #24) |

The app path is a second copy of the egress policy, and its audit is in the wrong hands:

- **The user writes their own audit.** If a user has no write right on `prov.egress`, every audit for their egress is
  lost silently. If they do have it, they could change or delete their own audit records. Signed-out use is only a
  log line.
- **Two copies of the policy.** Allow lists, rate limits and the User-Agent are implemented twice. Neither copy has a
  rule about what a declared User-Agent may contain: both pass the declared value through. An operator's personal email
  address is declared in the User-Agent of many manifests, drivers that go through the broker (e.g. air-sensors,
  firms-fire, geocode-ledger) and apps (Visualize, admin, city-setup, waste-collector) alike.
- **A third path bypasses both.** The `3d` CSP profile lets the browser load an app's declared hosts **directly** (for
  map SDKs that use public client keys). Those requests are neither proxied, rate-limited, nor audited.

The principle the owner stated is the right one: **whatever performs the egress writes its audit**. And the platform
already has the component that should perform all of it.

## Decision

### 1. One egress door: the broker

App egress goes through the broker, like component egress. The app host's `/bridge/fetch` stays as the browser-facing
endpoint, but it no longer calls the outside world. It forwards to a broker route for apps:

```
POST /v1/apps/fetch                       (kernel; reachable only from the app host: svc token, audience svc:kernel)
  { app_id, url, method, body }           + the signed-in user's token, when there is one
```

The broker then does for an app exactly what it does for a component:
- **Who:** the **app** is identified by the app host's service identity (ADR-0124), which vouches for `app_id`
  (the app host already admits only certified apps). The **organisation** and **user** come from the verified user
  token. Without a signed-in user, the call is attributed to the app and the deployment, not to a person.
- **Allow list:** the app's declared `egress`, read by the broker from the app's **certificate or manifest**, never
  from the request.
- **Rate limit, User-Agent, auth profile:** the same functions as for components (`_egress_policy`, `_egress_ua`,
  `_egress_auth`). The declared User-Agent must be a **service contact**, never a personal address; certification
  refuses one that looks like a personal email.
- **Audit:** **the broker writes it**, under the user's organisation, like every component egress: host, path, app,
  user (if any), outcome, upstream status. No query string, no headers, no body.

### 2. The app host keeps only a cache, behind the broker's decision

Map tiles are fetched thousands of times. The app host keeps its tile cache, but:
- an entry is written only from a response **the broker allowed** for that app and host;
- a cache hit is served only to an app whose declared egress includes that host (checked against the same manifest);
- cache hits are **counted** (per app, host and organisation, flushed periodically as one record per interval), not
  audited one by one. They never left the platform, and per-hit records would multiply audit volume (ADR-0166).

### 3. Direct browser egress becomes explicit and visible

The `3d` CSP profile's direct loads from declared hosts stay possible: some map SDKs need them, and their keys are
public client keys. But:
- an app must declare them separately (`egress: [{host, direct: true, reason}]`), and certification reviews that
  field;
- the app host records, at session start, that the app was granted direct egress to those hosts (one record per
  session, not per request), so the audit trail at least shows that browser-direct traffic was allowed.

### 4. The user's token is never used to write platform audits

The app host stops writing `prov.egress` with the user's token. Audit records are platform records, written by the
component that did the work.

## Rollout

1. **Kernel:** `POST /v1/apps/fetch`. It reuses the broker's egress functions; the caller is limited to the app host's
   service identity; the app's declared egress is read from its certificate or manifest. Tests: undeclared host refused
   and audited; rate limit; declared User-Agent; audit under the user's organisation; signed-out attribution; a caller
   other than the app host refused.
2. **App host:** `/bridge/fetch` forwards to the broker; the tile cache is written only from allowed responses, with
   hit counters; `_audit_app_egress` and `_app_egress_allow` are removed.
3. **Certification:** refuse a personal email address in a declared User-Agent, for components and apps alike; sweep
   the existing manifests to a service contact; review `direct: true` egress.
   Visualize's manifest gets a service contact (this also closes the open privacy finding about it).
4. **Staging:** a patch for each of the kernel and app host, deployed together (the app host restart signs users out).

## Consequences

**Better**
- One egress policy and one audit writer for everything that leaves the platform.
- Audits can't be lost or edited by the user they describe.
- Rate limits, secret injection and one User-Agent rule are the same for apps and components; with the certification
  rule below and a sweep of existing manifests, the personal address leaves every outgoing request.
- Browser-direct egress becomes a declared, reviewed and recorded exception instead of a side effect of a CSP profile.

**Costs**
- One more hop for app egress: app host → kernel → secrets service → vendor. The cache absorbs most map-tile traffic;
  uncached calls gain a few milliseconds.
- The kernel carries app egress load. Its rate limits and ADR-0166 capacity controls apply.
- Apps without a signed-in user (public pages) can reach only hosts marked `public: true`; their audits are attributed to the
  app and deployment, with no person.

## Alternatives considered

- **App host writes audits as its own service identity** (a narrow grant to append `prov.egress`). Fixes who writes the
  audit, but keeps two egress doors and two copies of the policy, so every rule must be kept in step twice. Rejected as the end state; acceptable as a stopgap if the broker route slips.
- **Keep the user's token** (today). Rejected: the user can lose or edit their own audit.
- **Let apps call vendors directly from the browser.** Rejected: no policy, no rate limit, no audit, and keys in the
  browser.

## Decided (owner, 2026-12-06)

1. **Signed-out egress** (public pages) is allowed only for hosts the app marks `public: true` in its declared egress;
   any other host needs a signed-in user. Audits for public egress are attributed to the app and deployment.
2. **Cache hits** are counted hourly per app, host and organisation, as one record per interval.
3. **Browser-direct egress** (`direct: true`) is reviewed by the **certifier**, as part of certifying the app
   (ADR-0150); the platform steward can revoke it like any certification.
