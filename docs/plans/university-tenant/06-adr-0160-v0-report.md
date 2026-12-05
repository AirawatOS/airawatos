# ADR-0160 V0 — installed vs running versions on staging (2026-12-03)

**Read-only report.** For every install: the version the organisation installed, the version that actually runs today
(the newest certified source archive — what the scheduler/launcher use, gap G-34), and whether the installed version's
source can be recovered and verified (some archive's digest equals the digest the Marketplace listing recorded for that
version). Inputs: the kernel's install records (342), the network listings' version histories (213), and every
historical source record (536 archives, all fetched and digested with the launcher's own digest function, 0 errors).

## What it means for V2 (runs use the installed version)

- **256 installs can switch safely**: in step, behind or ahead, with the installed version recoverable and verified.
  Of those, **56 "behind"** installs would go back to the version they installed (they run newer code today) — their
  administrators should upgrade first if they want to keep the newer code.
- **18 installs cannot be pinned** — their installed version's source is not recoverable (list below). Under V2 they
  would fall back (loudly) to today's behaviour; the fix is to upgrade them to the listed version first.
- **68 installs have no listing or no source archive** (46 not listed — e.g. early fixtures or retired listings; 22 baked
  into the image without a published archive). V2 cannot pin them; they keep today's behaviour with a warning until they
  are republished.
- **The university** is clean: all 8 installs recoverable; `university-dev` still has knowledge-engine 0.1.3 installed
  (runs 0.1.4) — use **Update to v0.1.4** in the Marketplace (patch 110).

## Summary

| Category | Installs | Installed version recoverable + verifiable |
|---|---|---|
| in step | 200 | 194 |
| behind (runs newer code than installed) | 68 | 56 |
| not listed | 46 | 0 |
| no source archive (baked/local) | 22 | 0 |
| ahead (installed newer than what runs) | 6 | 6 |

## By organisation (installs not in step)

| Organisation | Behind | Ahead | Not recoverable (of those) |
|---|---|---|---|
| airawat | 2 | 0 | 0 |
| airawatdeveloper | 2 | 0 | 0 |
| amritsar | 1 | 0 | 0 |
| bmc | 4 | 0 | 0 |
| hudd | 2 | 0 | 2 |
| janaagraha | 14 | 4 | 0 |
| kmc | 19 | 0 | 5 |
| lucknow | 6 | 0 | 1 |
| manish | 0 | 1 | 0 |
| mohua | 2 | 0 | 2 |
| nashik | 10 | 0 | 2 |
| new-delhi | 5 | 1 | 0 |
| university-dev | 1 | 0 | 0 |

## Installs whose installed version could NOT be recovered (they would stop under V2 unless upgraded first)

| Organisation | Component | Installed | Runs | Listed |
|---|---|---|---|---|
| bmc | airawatdeveloper:solution/ward-air-quality-alert | 0.1.0 | 0.1.0 | 0.1.1 |
| hudd | airawatdeveloper:app/my-documents | 0.1.1 | 0.2.0 | 0.2.0 |
| hudd | airawatdeveloper:engine/funding-engine | 0.4.0 | 0.5.2 | 0.5.3 |
| kmc | airawatdeveloper:engine/collection-capture-engine | 0.1.0 | 0.1.1 | 0.1.2 |
| kmc | airawatdeveloper:engine/collection-coverage-engine | 0.1.0 | 0.1.1 | 0.1.2 |
| kmc | airawatdeveloper:engine/funding-engine | 0.4.0 | 0.5.2 | 0.5.3 |
| kmc | airawatdeveloper:engine/project-engine | 0.4.2 | 0.4.6 | 0.4.6 |
| kmc | airawatdeveloper:engine/results-ledger-engine | 0.1.0 | 0.1.1 | 0.1.2 |
| kmc | airawatdeveloper:solution/urban-flood-response | 0.1.1 | 0.1.1 | 0.1.2 |
| lucknow | airawatdeveloper:engine/welfare-prioritisation-engine | 0.1.3 | 0.1.6 | 0.1.7 |
| mohua | airawatdeveloper:app/my-documents | 0.1.1 | 0.2.0 | 0.2.0 |
| mohua | airawatdeveloper:engine/funding-engine | 0.4.0 | 0.5.2 | 0.5.3 |
| nashik | airawatdeveloper:app/jan-seva | 0.1.10 | 0.6.1 | 0.6.1 |
| nashik | airawatdeveloper:driver/crowd-count | 0.1.0 | 0.1.0 | 0.1.1 |
| nashik | airawatdeveloper:driver/crowd-sim-vision | 0.1.1 | 0.1.1 | 0.1.2 |
| nashik | airawatdeveloper:driver/rtsp-ingest | 0.1.0 | 0.1.0 | 0.1.1 |
| nashik | airawatdeveloper:engine/payroll-engine | 0.4.0 | 0.5.2 | 0.5.3 |
| new-delhi | airawatdeveloper:solution/city-digital-baseline | 0.1.1 | 0.1.1 | 0.1.2 |

## Notes

- "Ahead" (6): the installed version is listed and its archive exists, but a newer upload of an *older* version is the
  newest archive (republishes / a second source record under another namespace). V2 runs the installed version from
  its matching archive.
- "In step" but not recoverable (6): the listing records a digest for that version that no archive matches (the listed
  version was republished with different content). They need an upgrade to the current listed version.
- Method: `operator/legacy-staging/adr-0160/v0_digest.py` and `v0_report.py` (platform-spec, branch
  `chore/legacy-staging-demo-ops`); raw inputs on the staging host in `/tmp/v0/` for this session. Re-run before V2.
