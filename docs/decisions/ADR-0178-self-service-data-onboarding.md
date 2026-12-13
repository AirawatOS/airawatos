# ADR-0178 — Self-service data onboarding: a city brings its own data in, without writing code

**Status:** Accepted (2026-12-12, owner — see *Owner decisions*). Built and proven on staging 2026-12-12/13 — see *As built*.
**Date:** 2026-12-12 (updated 2026-12-13)
**Related:** ADR-0163 (each organisation keeps its own copy), ADR-0150 (components as federated listings),
ADR-0151 (organisation roles), ADR-0173 (notifications), ADR-0176 (delegated authority). The Amritsar property-tax gap
work of 2026-12-12 (platform-spec PQ-394…PQ-412) is the worked example.

## The problem

Bringing Amritsar's data in took code at almost every step: a masking script, a converter that renamed columns into
the drivers' format, load scripts that drove the platform's routes, and fixes for the data itself (ids with spaces or
'/', "G+2" for floors, several tax records sharing one surveyed property, the key to use). Ludhiana and Jalandhar went
the same way. A city cannot do this for itself, and every new city — or every new kind of data — would need us again.

The pieces that should do this already exist, but stop short:

- **Drivers** load a file into a record type, but only from columns with the names they expect (a few are
  auto-detected; the rest need code).
- **Settings → Components** lets an administrator upload a file, attach it to a driver and run it — but there is no
  way to say which column is which, or to see what will happen before it happens.
- **Org Setup** creates units, roles and people — but not the areas (zones, wards) that the data is organised by.
- **Domain consoles** (e.g. Tax Config Console) set a domain's policy — but long runs happen inside the app, without
  progress, and new options are not on the screens.

## Decision

A city's administrator (or a person they give the right to) brings a dataset in through screens, in five steps:
**upload → map → check → load → review**. Nothing in it is specific to property tax; it serves any record type.

### 1. Data Import — one generic platform app

1. **Upload** a file (CSV / spreadsheet / JSON lines; large files in chunks, like Chat's attachments). The first
   rows are shown.
2. **Choose what it is**: the record type it becomes (from the record types the organisation has installed), and —
   if one exists — a **saved template** ("mSeva property tax export", "GIS property survey").
3. **Map** each column to a field of the record type from a list, with suggestions from the column names and the
   template. Fields the record type requires are marked; columns left unmapped are ignored (shown, never loaded
   silently).
4. **Clean** with ready-made rules per field, no code: trim, make a valid id (spaces/'/' → safe characters, the same
   way everywhere), "yes" when a value is present, pick from a list (e.g. "G+2" → 3 floors), number with unit
   ("sq ft" → sq m), date formats, and **which column is the key** (one record per value).
5. **Check** (a dry run): how many rows load, how many are refused and why (the record type's own rules), duplicate
   keys, and a sample of the records as they will be stored. Nothing is written.
6. **Load** in the background, with progress, through the platform's bulk write path; a second load of the same file
   writes only the rows that changed.
7. **Review**: counts by area, the refused rows to download, and a link to the records.

Templates are records (`platform.import_template`): the mapping and cleaning rules, never data. A template can be
**shared** — published on the Marketplace like a component — so a format used by many organisations (every Punjab
city exports the same mSeva) is mapped once for all.

### 2. One importer component, not one driver per format

A single certified component, **record-importer**, applies a template to a file and writes the records. It holds no
knowledge of any domain; the template and the record type say everything. It writes only record types the
organisation has installed, with the organisation's own grant (ADR-0176), and every write passes the kernel's checks
like any other. Existing drivers keep working; new formats need a template, not a driver.

### 3. Areas in Org Setup

Org Setup gains **Areas**: the organisation's own geography (zones → wards, or districts → blocks), typed in or taken
from a column during an import ("block WARD-12 is in zone North"). An import can label records with their area by
lookup, so every screen can count by zone and ward.

### 4. Domain solutions install in one step

A domain capability is installed as one **solution package**: its record types, components (engines, any drivers),
apps, **import templates** and a default policy. "Property Tax Gap" = parcel, assessment and candidate record types,
the tax-gap engine, the campaign and config apps, templates for a GIS survey and an mSeva export, and the gap policy.

### 5. Domain consoles run long work in the background

A console's "run" (e.g. Tax Config Console → gap scan) starts the engine as a background run with progress, as the
import does, instead of running inside the app; its new policy options are on its screens.

### Who may do it

The organisation's administrators, and people they give a new organisation role **Data steward** (import and
review; no other administration). Every import is recorded: who, which file, which template, what was written.

### Personal data

The record type's field sensitivity marks personal fields (names, phones). A city's own data stays in its own
organisation under its access rules, so a real import keeps it. For demonstrations and training only, an import can
**mask** personal fields (consistent invented names, numbers that cannot be real) — off by default.

## What a new city does

1. **Org Setup** — its zones and wards, roles and people.
2. **Marketplace** — install "Property Tax Gap".
3. **Data Import** — upload the GIS survey and the mSeva export; pick the shared templates; check; load.
4. **Tax Config Console** — choose the city's gap list or the platform's matching; rates; run the gap scan.

No code, no operator.

## What does not change

Record types, their governance and the kernel's checks; components and the Marketplace; Org Setup's people and roles;
existing drivers. The importer is one more certified component; templates are one more record type.

## Build

| Stage | What | Where |
|---|---|---|
| I1 | `platform.import_template` + `platform.import_run` record types (manifest for the platform domain owner) | network |
| I2 | **record-importer** component: apply a template to a file (mapping, cleaning rules, key), dry run, load in batches, only changed rows, run report | components |
| I3 | **Data Import** app: upload, map with suggestions, clean, check, load with progress, review; save / share templates | app-host + app |
| I4 | **Areas** in Org Setup; import labels records with their area | app + kernel records |
| I5 | Templates: GIS property survey, mSeva property tax export; "Property Tax Gap" solution package | components |
| I6 | Tax Config Console: new policy options; gap scan as a background run with progress | app |
| I7 | Proof: onboard a city through the screens only, end to end | staging |

## Acceptance tests

- An organisation administrator loads the Amritsar GIS file and mSeva export through the screens and gets the same
  records the scripts produced (counts by zone and ward match).
- The check step shows refused rows and why, and writes nothing.
- A second import of the same file changes nothing; a file with ten changed rows writes ten.
- A template shared by one city is used by another with no re-mapping.
- A Data steward can import; a person without the role cannot; every import is in the record.
- Masking, when chosen, leaves no real name or phone in the loaded records.

## Owner decisions (2026-12-12)

1. **Who may import:** administrators and a **Data steward** role. *(As built, the host accepts administrators and
   holders of `<org>.data-steward` / `platform.data-steward`; the role itself is not yet created, so today the app is
   visible to administrators only.)*
2. **Shared templates:** shareable, like components. *(As built, a template carries `shared`; publishing it on the
   Marketplace is not built yet — templates travel in solution packages instead, see I5.)*
3. **Masking:** available, off by default. *(Not built yet; the demonstration cities use pre-masked or simulated
   files.)*
4. **Order:** I1–I3 first, proven on Ludhiana, then I4–I7 — done in that order.
5. **Authority (asked while building):** the organisation approves **each record type** the importer may write — a
   Task Inbox task "Allow Data Import to write <type>" for administrators; approving signs a per-record-type grant;
   revocable. Installing a solution package counts as that approval for the record types its templates fill.

## As built (staging, 2026-12-12/13)

| Stage | What was built | Where (monorepo PR · staging patch) | Proven |
|---|---|---|---|
| I1 | `platform.import_template`, `platform.import_run` record types | manifest `platform-import-0.1` | approved by airawatstandards |
| I2 | **record-importer**: template → records; rule catalogue (trim, upper/lower/title, number, integer, digits, present, bool, map, floors, make_id, unit, default, prefix, date, area); check = kernel validate-only; load in batches without load timestamps; refused rows counted with reasons. Grant-scoped: writes only record types the organisation approved | #29, #32 · kernel K-imp, K-imp b; network N42, N42b | Ludhiana ward 23: 2,569 assessments, 0 refused (PQ-418) |
| I3 | **Data Import** app: upload (chunked) → choose type → mapping with suggestions → cleaning rules → check → load → recent imports; approval task in the Task Inbox | #29, #30, #31 · app-host p179, p179b, p179c, p179d | Ludhiana (PQ-418) |
| I3+ | Suggestions: saved templates (column, rules, key), names, values; **Suggest with AI** through the model gateway — the AI sees field definitions and per column only the name, value *patterns* and the few values of low-variety non-personal columns, never names, phones, ids or rows; answers validated against the catalogue and marked for review; runs in the background | #30, #31 · p179b–d | geo.parcel: 23 suggestions, 0 dropped (PQ-423) |
| I4 | **Areas**: create zones/wards from a file's columns (preview, conflicts block, existing never changed; administrators only); the `area` rule matches "WARD-23" / "23" / "Ward 23" to the organisation's area and refuses unknown ones; suggestions keep what a column holds (code or name) | #32 · p179e | Ludhiana: zone ZB + ward 23 created and used (PQ-426) |
| I5 | **Solution packages**: `package/` in a solution's certified source — required record types (install refuses if missing), import templates and default records added only if absent, import approvals by the installing administrator. **Tax Gap Finder 0.9.1** = 12 members + GIS-survey and mSeva templates + default gap policy | #33, #34 · app-host p180; network N43 (members from the certified source) | Jalandhar: one Install, 12 members, templates, policy kept (PQ-429) |
| I6 | **Background runs**: `/bridge/background` — an app starts only components its certified meta lists under `background:`; recorded as `platform.background_run`. Tax Config Console 0.2: gap scan in the background (whole city / one zone), recent scans; policy screen gains gap-list weights, survey gap flag, footprint switch, revenue rates. tax-gap-engine prints a RESULT line | #35, #36 · app-host p181; manifest `platform-background-run-0.1` | Jalandhar: whole city 7,600 parcels (PQ-432) |
| I7 | One city end to end through the screens only | — | Jalandhar ward 17 (simulated): 3,800 parcels + 2,133 assessments via Data Import with the package templates, background scan of zone South → 1,667 candidates (PQ-434) |

**Decisions made while building**

- The template of a package does not use the `area` rule, so it works before a city has areas; suggestions add it
  once the city has them.
- An area created from a file takes the cleaned value as its code ("23"), so existing records and screens keep their
  values; its id is `ds:<org>:area/<level>-<code>`.
- A solution's package is read only from its **certified** Marketplace source, checked against its content id.
- Long work never runs inside a web request (the front proxy ends requests at 60 s): imports, AI suggestions and
  scans run in the background and the app polls.

**Acceptance tests — status**

| Test | Status |
|---|---|
| An administrator loads a GIS survey and an mSeva export through the screens and gets the records the scripts produced | **Met on simulated data**: the package templates reproduce the bespoke drivers' records (GIS: all 4,200 parcels identical except "N/A" → empty in two columns; mSeva: the 2,569 assessments, without register-only columns) and Jalandhar ward 17 was loaded through the screens. Not yet repeated with Amritsar's own (masked) files. |
| The check step shows refused rows and why, and writes nothing | **Met** (kernel validate-only; refusals counted per reason, rows listed). |
| A second import of the same file changes nothing; ten changed rows write ten | **By design** (no load timestamps; unchanged records are not rewritten) — not yet measured on staging. |
| A template shared by one city is used by another with no re-mapping | **Met through packages** (the same templates in Jalandhar); Marketplace sharing of a city's own template not built. |
| A Data steward can import; a person without the role cannot; every import is recorded | **Partly**: recorded (`platform.import_run`); administrators only today — the Data steward role is not yet created. |
| Masking leaves no real name or phone | **Not built.** |

**Follow-ups:** Data steward role; masking on import; publishing a city's template on the Marketplace; placing a
newly approved app on the app-host automatically; `aos publish` sending a solution's members; readable area names
when the name column repeats the code; marking imported rows with coordinates as geocoded.

## Alternatives considered

- **A driver per data format** (what we did): every new city or export needs a developer. Rejected.
- **A spreadsheet-only import inside each domain app:** repeats the same mapping and checks in every app, and cannot
  share templates. Rejected in favour of one generic app.
- **Load files straight into the database:** bypasses the record types' rules, grants and history. Rejected.
