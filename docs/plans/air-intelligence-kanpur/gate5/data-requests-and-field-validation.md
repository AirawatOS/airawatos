# Institutional data requests (for KMC to issue) and field-validation plan

Every request is issued by KMC with the owning institution's approval. Airawat supplies the technical specification and validates what comes back. The earlier drafts (Gate 2 R1–R6, Gate 3 §1) are consolidated and prioritised here.

**Common format for every delivery:**
- UTC timestamps, or an explicit offset;
- a data dictionary;
- Parquet or CSV per month;
- a load or version date for each file;
- delivery by secure link to KMC, which forwards it.

## Priority 1: iDSS (Kanpur Smart City / iDSS operator)

| # | Request | Why |
|---|---|---|
| 1.1 | The **port 4001 historical snapshot**: raw Airveda readings for 26 Oct – 30 Nov 2026 (and all networks for 1 Aug onward) | About 36,000 Airveda sensor-hours exist only there |
| 1.2 | **Raw observation timestamps** with timezone; sample-level data or the **aggregation rule** (window, label convention, minimum samples, treatment of 0/999); the **time the data was available** | We found a consistent **+1 h label offset** between low-cost hourly values and CPCB: the low-cost value labelled *t* matches CPCB labelled *t+1*. We need to know which side labels by window start and which by window end. |
| 1.3 | **Processing and configuration change log, 20 Oct – 10 Nov 2026**: integration changes, calibration or correction factors applied to vendor feeds, unit or scaling changes, re-processing | The common 3 November step affects both vendors at all sites within hours, and both vendors reach us only through iDSS. Also: why Airveda PM stopped in the live API around 26 October. |
| 1.4 | **Sensor metadata history**: id, vendor, model, firmware, coordinates with validity periods, installation and inactive dates, siting photos | Location history and unplaced sensors (6 ids) |
| 1.5 | **Authoritative sensor inventory**: every sensor id iDSS has ever served, with its **network** (Airveda, Aurassure, Atmos, CAAQMS, KSCL, other) and **vendor**, model, and the dates each id was active. Include the sensors `/sensors` no longer lists. | `/sensors` does not say which network a sensor belongs to. The registry infers it from id patterns (10 digits = Airveda, 8 alphanumerics = Aurassure, `caaqms_*` = CAAQMS, 12 hex = Atmos) and records it as `network_basis: inferred` with the rule. Until this inventory arrives, every network assignment and every per-network rule (caps, clipping, unusable units) rests on that inference. |

## Priority 2: sensor vendors (Airveda, Aurassure), via iDSS or directly

| # | Request |
|---|---|
| 2.1 | Firmware versions per device and update dates (especially 25 Oct – 5 Nov 2026) |
| 2.2 | Factory and field calibration history per device, with the correction functions applied on-device or in the vendor cloud (humidity correction, scaling) |
| 2.3 | Whether values are corrected before reaching iDSS, and any change to that correction around 3 November |
| 2.4 | Measurement principle and size cut (optical; PM2.5 inlet), and the known response to smoke versus dust |

## Priority 3: UPPCB / CPCB (CAAQMS reference stations: FTI Kidwai Nagar, Nehru Nagar, NSI Kalyanpur)

| # | Request |
|---|---|
| 3.1 | **Maintenance and calibration logs, 1 Oct – 30 Nov 2026**: zero/span checks, BAM/TEOM tape and filter changes, flow audits, outages |
| 3.2 | **Longer reference history**: hourly PM2.5, PM10 and met from 2024, with validity flags. This allows a second season and other regimes. |
| 3.3 | The station time-stamp convention (start or end of the averaging hour) and the data-availability lag |
| 3.4 | Consent and inventory data for industrial units (category, location, stacks) |

## Priority 4: IMD

| # | Request |
|---|---|
| 4.1 | **Measured** hourly meteorology for Kanpur stations (Chakeri AP and others): wind speed and direction, temperature, RH, visibility, mixing height if available, for Aug 2026 onward. The current wind is an iDSS interpolation from AWS stations, not a measurement at each sensor. |
| 4.2 | Radiosonde or ceilometer boundary-layer data if available (nearest: Lucknow) |

## Priority 5: KMC / KDA (local activity evidence for the diagnosis work)

These are construction and demolition permits, road-dust control logs, waste-burning complaints and traffic counts (R6.x). Without them, local source hypotheses stay "unknown".

## Field validation: co-location and mobile reference plan (proposal)

**Aim:** measure calibration validity over time, transfer between sites, and the cause of regime changes. Seven weeks of passive data cannot answer these.

| Campaign | Design | Duration | Answers |
|---|---|---|---|
| **F1: FTI rotation** | Every 2 weeks, move 2 low-cost sensors (one Airveda, one Aurassure) to a mount within 10 m of the FTI Kidwai Nagar inlet. Then return them to their sites. Rotate through 8 sensors, starting with the C8 inspection list and the eligibility "insufficient evidence" class. | 16 weeks (a whole winter) | Calibration drift per device; transfer error back at the home site; calibration interval evidence |
| **F2: Fixed co-location anchor** | One Airveda and one Aurassure stay permanently at FTI. The existing Airveda 1203260031 is 16 m away; add one Aurassure. | Permanent | A continuous vendor-response series; regime changes; firmware effects |
| **F3: Filter-based reference** | Gravimetric PM2.5 (24 h filters) at FTI, 2 days a week during smoke episodes and 1 day a week otherwise, with chemical speciation on a subset | 8 weeks | Composition and size effects on optical response (the 3 November hypothesis); a check on BAM |
| **F4: Mobile reference** (C8 simulation) | A portable reference-grade monitor on a vehicle. Co-locate at 1 site per day in rotation, compared with a targeted strategy (highest calibration uncertainty or drift evidence). | 8 weeks | The C8 policy comparison; observability between sites |
| **F5: Sensor verification visits** | The C8 maintenance inspection list. A **remote check first** (data feed, power, connectivity). Then a site visit: siting, inlet, a photo, and a 1-hour handheld comparison. | Ongoing | Labelled fault outcomes for the C6 detectors; `ehaej1m3` verification (reads 0.36× CPCB with no timing match) |

**Protocol for every co-location:**
- record the device id, firmware, mount height, distance to the inlet, and start and end times in UTC;
- take photos;
- note the weather;
- for the first and last 24 h, the device must not be serviced.
- Results are recorded as `air.field_report`, with the reference values attached.

**What the campaigns decide:** calibration intervals are recommended only after F1 + F2 cover at least one complete season and at least one regime change, and after the F3 composition question is resolved.

## The two historical September recommendations (institutional review)

`ds:kmc:governance/recommendation/waste-segregation-compliance` (2026-09-04) and `…/welfare-residential-density-city` (2026-09-03):
- They are **kept for audit, unchanged.**
- They are **excluded from automatic routing.** The event-scoped router (PR #93) never sweeps them. No Kanpur schedule runs the router, and no production routing subscription is active.
- **For KMC review:** are they still relevant? If yes, an authorised officer opens them manually. If no, KMC records them as superseded.
- No record is changed or retracted without that decision.
