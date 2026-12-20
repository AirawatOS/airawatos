# Field inspection and co-location protocol (reusable)

**Purpose:** collect independent physical evidence about a sensor, and record whether it supports, contradicts or cannot resolve the analytical findings.

**First case:** `ehaej1m3` (Aurassure, ~1.75 km from CPCB Nehru Nagar).

## Roles and blinding

| Role | Knows | Does not know |
|---|---|---|
| **Coordinator** (Airawat / KMC) | the analytical findings | — |
| **Field team** (inspection + measurement) | the sensor id, the expected location, and that the sensor was selected for **routine verification** in a list of several | **which direction or size of error is suspected**, or what the analysis predicts |
| **Reviewer** (compares field and analysis) | both, **after** the field sheet is signed and locked | — |

- The field team gets a **work order listing 3–5 sensors**: the case sensor plus control sensors chosen from the "eligible" class. They don't know which one is the case.
- Measurements are recorded and the sheet is signed before any analytical result is shown to the team.

## Visit checklist (one form per sensor; photos for every item)

1. **Identity:**
   - the serial or label on the device matches the id in iDSS;
   - vendor, model, and firmware shown on the device or vendor app.
2. **Location:**
   - GPS fix (lat/lon, accuracy);
   - address;
   - distance to the recorded coordinates;
   - mount height above ground;
   - height above the nearest roof or surface.
3. **Installation conditions:**
   - inlet orientation;
   - obstructions within 1 m and 5 m (walls, vents, kitchens, generators, trees);
   - nearby sources (road within 10/50 m, construction, burning);
   - airflow;
   - shading;
   - rain protection.
4. **Instrument health:**
   - power and battery;
   - connectivity;
   - fan running;
   - inlet clean or blocked (photograph before cleaning);
   - insects or dust;
   - housing damage;
   - LED or status codes;
   - date and time on the device against a reference clock (record the offset).
5. **Configuration:**
   - firmware version;
   - calibration or correction settings shown by the vendor app or portal;
   - **measurement units**;
   - reporting interval;
   - averaging.
6. **Data paths:**
   - a screenshot or export of the **vendor's own data** for the past 48 h;
   - the same period from iDSS, pulled by the coordinator afterwards;
   - note which timezone the vendor portal uses.
7. **Maintenance history:** the last service date, by whom, and what was done (from the vendor or the contractor).
8. **Independent co-located measurement:**
   - a reference-grade portable monitor (or a calibrated optical reference with its own certificate) mounted **within 1 m of the inlet, at the same height**;
   - at least **24 h**, including the evening peak;
   - clocks synchronised to UTC;
   - record the reference instrument's id, calibration certificate and flow check.
9. **Corrective action** (only after steps 1–8 are recorded):
   - cleaning, re-siting, firmware update or replacement, each recorded separately with its time;
   - afterwards, **at least 24 h more** of co-located measurement, to verify the effect.

## After the visit (reviewer)

- Compare the co-located reference with the sensor's iDSS series: ratio, offset, correlation and timing.
- Compare the vendor series with the iDSS series. This separates instrument (level 3) from vendor processing (level 4) and aggregator (level 5).
- Record one outcome per analytical finding:
  - **supports**;
  - **contradicts**;
  - **insufficient to resolve** (with a reason).
- **Findings for `ehaej1m3`** to check:
  - its readings are lower than its peers and the station;
  - it shows no timing peak against CPCB;
  - it correlates weakly with its peers.

  This list is **held by the coordinator and reviewer only**, not given to the field team.
- Results are recorded as `air.field_report` (the proposed type), with the photos and reference data attached. The sensor's eligibility evidence is updated from field evidence **only through a dated rule amendment**, never by editing past assessments.

## Co-location campaigns (reuse the same form)

F1–F5 are as in `gate5/data-requests-and-field-validation.md`. Each co-location uses items 1–8 at the start and end. Blinding applies when a campaign tests a specific analytical prediction.

**Priority order for the first visits:**
1. `ehaej1m3` (the case).
2. Two eligible controls near Nehru Nagar.
3. The six-sensor co-location site (calibration anchor health).
4. The C8 maintenance list top 5 (remote checks first).
