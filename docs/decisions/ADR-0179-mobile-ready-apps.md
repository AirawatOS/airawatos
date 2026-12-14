# ADR-0179 — Mobile-ready apps: every AirawatOS app works on a phone

**Status:** Accepted (owner, 2026-12-14 — "accept as proposed"; see *Owner decisions*). Build: R1 first.
**Date:** 2026-12-14
**Related:** ADR-0171 (mobile clients — app sign-in, the installable web app, push, offline writes; this ADR covers
the apps' screens, which 0171 does not), ADR-0150 (components as federated listings — certification), ADR-0153
(administration apps), ADR-0178 (self-service data onboarding — field verification is its first field use). The
Jalandhar property-tax field run of 2026-12-14 (platform-spec PQ-446…PQ-451) is the worked example.

## The problem

On 2026-12-14 a field inspector verified a property from a phone for the first time, using AirawatOS installed as an
app. It worked only after a day of phone-specific fixes, and each one was found by the owner on a phone, not by us:

- The desktop page had no viewport tag, so a phone drew it ~980 px wide and shrank it — tiny icons and text.
- The assistant panel covered the screen and its close button sat under the top bar.
- The bottom bar covered the bottom of every app.
- The Task Inbox header (title, *Ask about my tasks*, *Open / Done / All*, count, *Refresh*, *updated…*,
  *New request*) wrapped and covered half the screen.
- The public home page hid *Sign in* on phones.
- Photos failed on staging but not in testing: apps run under `img-src 'self' data:`, and the photo code used a `blob:`
  URL. Nothing checked an app against the policy it actually runs under.

Each fix was made inside one app. An audit of the 72 apps staging serves found **38 with a viewport tag, 24 with any
rules for small screens, and 28 with neither**. Inside the desktop an app's frame takes the window's width, so it is
the small-screen rules that matter — and two thirds of the apps have none. Fixing them one by one, when someone
happens to open each on a phone, does not hold: new apps are written desktop-first, and nothing stops a regression.

The people who most need phones are the ones the platform is for: inspectors, surveyors, field engineers, residents.

## Decision

**Every AirawatOS app works on a phone, unless it says it is desktop-only — and the platform checks that claim at
certification.** Four parts: a declaration, shared phone styles and fields, a check, and a desktop that respects it.

### 1. Each app declares whether it is phone-ready

`meta.yaml` gains `mobile:` with one of:

- `ready` — works at 360–430 px wide (the default for new apps from the Studio's templates);
- `desktop-only` — a console or editor that needs a large screen (allowed, see §4); a short `mobile_note` says why.

Field-facing and resident apps must be `ready`: any app that a role acting as a field role
(`urban.field-inspector` and the like) or a resident uses. Certification refuses `desktop-only` for them.

### 2. Shared phone styles and fields, served by the host

The host serves two shared files from its own origin (so every app's CSP already allows them):

- **`/shared/aos-app.css`** — the phone patterns, below 640 px:
  - **app header:** title plus icon buttons (labels kept as `title`), filters as one full-width switch, sticky;
  - **touch:** targets ≥ 44 × 40 px, inputs ≥ 16 px (no zoom on focus), no hover-only controls;
  - **sheets** fill the screen;
  - **tables** scroll inside their card, or become cards (`.aos-cards`);
  - **safe areas:** notch and home indicator.
- **`/shared/aos-fields.js`** — the field inputs that field work needs, as the Task Inbox now has them:
  - **photo:** camera, shrunk on the phone to ≤ 1600 px JPEG, read as `data:` (never `blob:`), uploaded in < 700 KB
    pieces, with thumbnails;
  - **location:** the device's position with its accuracy;
  - **labelled choice** and **"needed if…"** checks, matching the lifecycle engine's `params` (lifecycle-engine
    0.1.22).

An app links them and gets the phone behaviour; it keeps its own look on wider screens. Nothing is forced on an app's
desktop layout.

### 3. A phone check at certification

The certifier renders each app (with its fixtures) under the CSP it will run under, at **390 × 844** and **360 × 740**,
and records `mobile: pass | fail` with reasons in the certificate's conformance. It checks:

- no sideways overflow of the page;
- every visible control ≥ 40 px tall, every text input ≥ 16 px;
- no element wider than the screen except inside a scrolling container;
- no console errors from the content policy (e.g. a refused `blob:` image) during a scripted smoke run of the app's
  declared main actions.

An app declaring `ready` that fails is refused, with the reasons shown in the Studio. A `desktop-only` app is not
rendered, only labelled.

### 4. The desktop respects it on phones

- On a phone, the desktop shows `ready` apps as usual and puts `desktop-only` ones under **"Better on a computer"**.
  They still open, with a one-line note, so nothing is locked away.
- Apps with no declaration (every app before this ADR) count as `desktop-only` on phones until certified with
  `mobile: ready`.

### Already delivered (staging, 2026-12-14)

These follow this decision already:

- **Installable web app:** ADR-0171 M3, delivered as app-host **p186** (manifest, shell-only service worker, icons,
  offline page, *Install app*, phone layout of the desktop); **p187** (assistant and app windows below the real top
  bar, room for the bottom bar, no auto-open on phones); **p188** (public home page: *Sign in* in the header on phones).
- **Task Inbox 0.9.2–0.9.4:** photo and location fields, map links, phone layout and header.
- **Tax Gap Campaign 0.2.0:** phone layout, officer list, Assign by area.

They become the reference implementation for `aos-app.css` and `aos-fields.js`.

## What does not change

- App isolation and each app's Content-Security-Policy (the shared files are same-origin; no policy is loosened).
- ADR-0171: sign-in for native apps, push, queued offline writes.
- Desktop layouts of existing apps.

## Build

| Slice | Work | Est. (days) |
|---|---|---|
| R1 | `/shared/aos-app.css` + `/shared/aos-fields.js`, taken from Task Inbox 0.9.4; Task Inbox and Tax Gap Campaign moved onto them | 2 |
| R2 | `mobile:` / `mobile_note` in meta; desktop "Better on a computer" on phones; Studio templates default to `ready` and link the shared files | 1–2 |
| R3 | Phone check in the certifier (headless browser at 390/360 under the app's CSP; conformance `mobile:`); Studio shows the reasons | 3 |
| R4 | Studio preview gets a phone-width toggle | 0.5 |
| R5 | Field-facing and resident apps made `ready`: Field Report, My account, Chat, Jan Seva, My Requests, My Documents, Data Import (review step) | 3–4 |
| R6 | Administration apps made `ready` where they are used on the move (Org Setup people/roles, Marketplace install); the rest declared `desktop-only` with a note | 2 |

## Acceptance tests

- An app declaring `mobile: ready` that overflows sideways at 390 px, or has a 30 px button, is refused at
  certification with the reason.
- An app whose photo code uses `blob:` images fails the check under the real CSP; the same app using `aos-fields.js`
  passes.
- A field-facing app cannot be certified `desktop-only`.
- On a phone, an undeclared or `desktop-only` app appears under "Better on a computer" and still opens.
- A desktop-width layout is unchanged by linking `aos-app.css`.
- Task Inbox and Tax Gap Campaign pass the check after R1.

## Owner decisions (2026-12-14: accepted as proposed)

1. **Consoles** (Model Lab, Service Studio, city consoles) may stay `desktop-only` for now, each with a
   `mobile_note`.
2. **Enforcement:** from R3 the phone check **warns** for two weeks (shown in the Studio and in the certificate),
   then **refuses** a failing `ready` app.
3. **Smallest width:** 360 px is the floor; the check renders at 390 × 844 and 360 × 740.

## Alternatives considered

- **Fix apps one at a time when someone notices.** What happened on 2026-12-14; does not scale to 72 apps and lets
  regressions back in.
- **A separate mobile app per role.** Two copies of every screen to keep in step; ADR-0171 already chose one set of
  apps reached through the installable web app or the client library.
- **A CSS framework for all apps** (e.g. a utility framework). Heavy, and it would restyle every app's desktop; the
  shared file only adds phone patterns.
- **Detect phones on the server and send different pages.** Fragile (tablets, foldables, desktop windows made small)
  and doubles the testing; width-based styles cover all of them.
- **Loosen the app CSP to allow `blob:` images.** Would have fixed photos, but widens every app's policy for one
  feature; reading the picture as `data:` keeps the policy as it is.
