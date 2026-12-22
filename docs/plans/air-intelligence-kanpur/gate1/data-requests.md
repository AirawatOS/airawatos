# Data requests: drafts for review (NOT sent)

These five requests can run alongside the offline work. Each is written for KMC to send, or to forward through KMC; nobody has been contacted.

**Before sending, decide:** who signs, which KMC contact sends, and whether a data-sharing agreement (MoU / NDA) is needed with each party.

**Common terms for every request:**
- the purpose (air-quality decision support for KMC);
- use limited to KMC's AirawatOS organisation;
- no onward sharing;
- personal data is not requested.

---

## R1. UPPCB / CPCB: reference station history and calibration records
**To:** UP Pollution Control Board, Regional Office Kanpur (copy: CPCB CAAQMS cell).
**Stations:** FTI Kidwai Nagar, Nehru Nagar, NSI Kalyanpur.

**Please provide:**
1. 15-minute and hourly data, January 2023 to date: PM2.5, PM10, NO₂, O₃, SO₂, CO, NH₃, plus the station's temperature, RH, wind speed and direction, and BP. Include validity and quality flags.
2. Instrument make and model per parameter; the PM measurement principle (BAM/TEOM); inlet height.
3. Calibration, zero/span and audit records, and maintenance and downtime logs for August–November 2026.
4. Confirmation of station coordinates and siting.

**Why:** the reference truth for every accuracy result. Today it exists only from 7 October 2026.

---

## R2. IMD: automatic weather stations
**To:** IMD, Meteorological Centre Lucknow (AWS network).

**Please provide:** hourly wind speed and direction, temperature, RH, pressure and rainfall for the 7 AWS stations around Kanpur (IDs 20011–20075) and Kanpur Airport (Chakeri), January 2025 to date. Include station metadata (height, exposure).

**Why:**
- measured wind for transport and dispersion (today the wind is assigned across sensors);
- the iDSS `imd` source returns an error every day.

---

## R3. iDSS operator: platform data and definitions
**To:** the iDSS operator (through KMC / KSCL).

**Please provide:**
1. The reason the API returns **no Airveda readings after about 26 October 2026**, and about 30,000 fewer Aurassure readings than the research export, for the same period (sensor-hour lists available).
2. Raw sub-hourly readings per sensor (with original timestamps and timezone) for 1 August – 30 November 2026.
3. The definitions behind "QA/QC Accepted" and "Event Confirmed", and how the 328 event periods were confirmed.
4. How wind is assigned to each sensor (which AWS stations, which method).
5. API stability: the `imd` source error, timeouts, and a stable hostname instead of an IP address.

---

## R4. Sensor vendors: Airveda, Aurassure, Atmos
**To:** each vendor (through KMC / KSCL).

**Please provide, per sensor id:**
1. Make, model, firmware, PM sensor element, install date, mounting height and site photo.
2. Factory and field calibration (method, reference used, coefficients, date) and any humidity correction applied on the device or server.
3. Maintenance, cleaning and replacement logs.
4. Whether reported values are corrected or raw, and the reporting interval.
5. **For Atmos:** the units of NO₂, O₃, SO₂, CO and pressure (values look like raw sensor units).
6. Confirmation of the six co-located sensors at 26.5158 N, 80.2341 E and of Airveda `1203260031` beside CPCB FTI Kidwai Nagar.

---

## R5. KMC / KSCL: field and administrative data
**To:** KMC Environment Department, KSCL.

**Please provide:**
1. Installation records and site visits for the co-location site and the FTI pairing.
2. Construction and demolition permits with locations and dates (KDA / KMC).
3. Waste-burning and dust complaints from grievance systems (location, date, category; no complainant details).
4. Road-dust control, sprinkling and mechanical sweeping logs.
5. Industrial units with consents (category, location) from UPPCB.
6. Any traffic counts or ATCS data from the ICCC.
7. Contacts for a reference co-location campaign (a portable reference or BAM borrowed from UPPCB or IIT Kanpur) — *to be discussed*.

---

## Priority and expected value

| Request | What it resolves | Blocks |
|---|---|---|
| R3 | The 75k missing sensor-hours; label definitions | Complete November analyses |
| R1 | Reference truth outside October–November | Seasonal calibration; accuracy claims |
| R4 | Sensor response vs pollution; Atmos units | Assurance, calibration |
| R2 | Measured wind | Fire transport; local dispersion |
| R5 | Source hypotheses; field verification | Diagnosis (Stage 5) |
