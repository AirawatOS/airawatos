# ADR-0163 — Each organisation keeps its own copy of what it installs; development is local; promotion copies packages

**Status:** Proposed (2026-12-05) — owner direction 2026-12-05; design for approval before any build.
**Related:** ADR-0158 (environments, promotion, rule 3a configuration packages), ADR-0160 (runs use the installed
version), ADR-0150 (components as federated listings, certification), ADR-0162 (component engineering standard),
gap G-34. Found while investigating the app host's "overlay rehydrate skipped" warning (PQ-238 follow-up).

## Owner direction (2026-12-05)

> Each tenant/organisation must have its own copy and should not use a shared copy — the only way tenants can choose
> when to upgrade. Developer → Marketplace → Tenant (via the Marketplace app) → File store (tenant's private) → App
> host (serves from the tenant's file store). Developers push what they are developing into their local file store
> to test it without pushing to the Marketplace. Development happens in the dev tenant; once satisfied, push to
> staging — which is just copying the package to staging's file store.

## What happens today (staging, verified in code 2026-12-05)

```
 Studio "publish" / Marketplace "update"                  App host (ONE for every organisation)
 ───────────────────────────────────────▶ network store ─▶ /data/app-bundles/apps/<app>   ← one folder per APP
                                                            served to every organisation that has the app on its shelf
 Per organisation: a shelf entry ("Knowledge is installed") — no files of its own
```

- **Apps:** one folder per app name on the app host (`APPS_OVERLAY/<name>`), shared by every organisation. An install
  adds the app to the organisation's shelf; an update — by any administrator — replaces the shared folder, so **every
  organisation gets the new version**, whether or not its administrator upgraded. Operator patches made in place
  (Knowledge 0.3.1, Studio 0.2.6, Task Inbox 0.7.0) also reached every organisation on staging. *(From the code;
  a Marketplace update has not been observed doing this.)*
- **Components (drivers, engines):** ADR-0160 already runs each organisation's **installed** version (scheduler
  "running installed 0.2.5"), from the per-version source records in the shared filestore — but a component's
  development draft is tested only in the developer sandbox, and reaching staging still means publish → certify →
  Marketplace → update in each environment.
- **Development:** every change reaches staging through the Marketplace (Studio publish + steward approval +
  Marketplace update), or through operator patches applied in place to the shared copy.
- **Boot refresh:** the host refills its app folder from the filestore at start-up, signing in as `devrick` without a
  password — refused since devrick has a password, so a new host or a lost volume would come up without 55 apps.

## Decision

1. **Each organisation has its own store of what it installed.** Installing (by a tenant administrator, in the
   Marketplace app) copies the certified artifact — app bundle or component source — into **that organisation's
   private file store**, with an install record `{component, version, digest, installed_by, installed_at}`. Nothing
   an organisation runs or serves comes from another organisation's store or from a shared folder.
2. **Upgrades are per organisation.** Only that organisation's administrator upgrades, in the Marketplace app; it
   copies the new version beside the old one and switches the install record. Other organisations are unaffected.
   Rolling back = switching the record back to the previous copy (kept until the administrator removes it).
3. **The app host serves an organisation from that organisation's store.** For a signed-in person (or a public page
   `/t/<tenant>`), the host resolves the organisation, its installed version and digest, and serves that copy
   (cached locally by digest; the cache is disposable — never the source of truth). Components run the same way
   (ADR-0160, now from the organisation's own store).
4. **Development is local to the dev tenant.** Studio saves and builds into the **developer tenant's own store**; the
   developer installs and tests the build there (apps served, components run) **without the Marketplace**. A
   development build is marked as such and can never be installed anywhere else directly.
5. **Promotion copies a package.** When the dev tenant is satisfied, it seals a **package** (ADR-0158 rule 3a,
   extended): the configuration records **and** the app/component artifacts at exact digests. Promoting to staging
   copies the package into **staging's** store, where staging's administrator installs it; staging QA certifies
   (ADR-0158 rules 6–7); production installs only a certified package. The Marketplace remains the way artifacts are
   offered **between organisations** (other universities, other tenants), not the path from dev to staging.
6. **No borrowed identities.** Copying into a tenant's store is done with that tenant administrator's own token;
   platform housekeeping (rebuilding the host's cache from tenants' stores after a restart) uses the host's **own**
   service account, allowed only to read installed artifacts. No sign-in as `devrick` or any person.

## Design questions for the owner

| # | Question | Recommendation |
|---|---|---|
| Q1 | **"Own copy" — physical or logical?** The filestore is content-addressed: identical bytes have one id. A tenant's copy can be (a) a separate physical blob in a tenant-private store, or (b) the tenant's own immutable install record pointing to the exact certified digest, readable only through that tenant. | (b) for staging, behind an interface that allows (a): bytes that can never change are a copy in effect, and storage is not doubled. Choose (a) where an organisation's data must sit in its own storage (sovereignty) — then the same interface writes to its own bucket. |
| Q2 | Platform apps (Task Inbox, Settings, Knowledge, Studio …) — per organisation too? | Yes, the same rule: a platform fix reaches an organisation when its administrator upgrades. Security fixes may be marked **required**, with a deadline shown to administrators. |
| Q3 | What happens to the shared folder and today's in-place patches? | Migration: each organisation's install record is pinned to the version it effectively runs today (by digest); the shared folder becomes a cache; patches 127b–133b are republished as proper versions so organisations upgrade to them deliberately. |
| Q4 | Order of work | Q1 interface + install records → app host serves by install record (shadow first, like ADR-0160 V2) → dev-tenant local builds in Studio → packages with artifacts + promotion copy → boot refresh with the host's own account. |

## Consequences

- Organisations choose when to upgrade; an update for one never changes another (the owner's requirement).
- Developers iterate in the dev tenant without the Marketplace; staging receives only sealed packages — the
  steward/Marketplace round-trip per change (and operator patches in place) stop being the development loop.
- Several versions of an app are live at once; the host must cache by digest and route by organisation.
- Platform fixes spread only as administrators upgrade — required-update marking (Q2) covers security fixes.
- Until built, this ADR is the rule for new work: no new change is applied in place to a shared copy without
  saying which organisations it reaches.

## Alternatives considered

- **Keep one shared copy per app (today).** Rejected: an upgrade by one organisation changes every organisation.
- **Per-organisation copies, but development through the Marketplace.** Rejected: every iteration needs publish,
  certification and a Marketplace update; the dev tenant exists to avoid that.
