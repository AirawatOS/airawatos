# Data requests: technical specifications (drafts, NOT sent)

**Process (owner, Gate 1 review):** Airawat prepares the specifications; **KMC issues the requests formally**, with Airawat's technical team in support. Nothing is sent without the designated institutional owner's approval.

**Proposed institutional owners**, to be confirmed by KMC:
- **Issuing authority:** KMC Environment Department, Municipal Commissioner's office.
- **Technical contact:** Airawat's research lead.
- **Approval to send:** KMC Commissioner, or a delegate.

**Common to all requests**
- **Purpose:** air-quality decision support and data assurance for KMC, within KMC's own AirawatOS organisation.
- **Use:** no onward sharing; no personal data requested.
- **Preferred formats:** Parquet or CSV (UTF-8) for time series, with an explicit timezone column or UTC timestamps. GeoJSON for locations. PDF is acceptable only for certificates and calibration reports.
- **Delivery:** a secure link, or the Data Import app under KMC's organisation. Every file is recorded with its source, date received and content hash.

---

## R1. iDSS operator (priority 1): completeness, ingestion behaviour, label definitions
**Owner:** the iDSS operator, through KMC/KSCL.

**Analytical purpose:**
- recover the 78,679 missing sensor-hours;
- understand the two hourly conventions (the live API's UTC hours vs the research export's IST hours);
- define the QA/QC and event labels.

| Item | Fields | Period | Coverage | Format |
|---|---|---|---|---|
| R1.1 Raw readings | sensorId, sensorType, source, timestamp (**with timezone**), pm25, pm10, pm1, temp, humidity, windSpeed, windDir, qaStatus/flags | 2026-08-01 → 2026-11-30 | All 120 Kanpur sensors in the research export (incl. 5 not in the registry) | Parquet or CSV per month |
| R1.2 Explanation of the gaps | Why `/sensors/data?source=airveda` returns no Airveda rows after ~26 Oct while the "port 4001 historical snapshot" has them; whether `source` and `sensorType` differ for those rows | — | — | Written answer |
| R1.3 Aggregation | How the research export's hourly values were computed: window (IST clock hour?), method (mean?), minimum samples, handling of 0/999 | — | — | Written answer |
| R1.4 QA/QC and events | Algorithm and version behind "QA/QC Accepted" (flatline, weak daily cycle, health score < 60: thresholds, windows) and "Event Confirmed" (consecutive high-anomaly hours, rising neighbours: thresholds, radius); whether any human verification is involved; the event list with versions | — | — | Written answer + CSV of labels with algorithm version |
| R1.5 Wind | Which AWS stations and method assign wind to each sensor (`aws_wind_interp`) | — | — | Written answer |
| R1.6 API | The `imd` source error (HTTP 500 daily); rate limits; a stable hostname instead of an IP address | — | — | Written answer |

## R2. UPPCB / CPCB (priority 1): reference observations and calibration
**Owner:** UPPCB Regional Office Kanpur (copy to the CPCB CAAQMS cell).

**Analytical purpose:** reference truth outside 7 Oct – 30 Nov; seasonal calibration; reference-station uncertainty.

| Item | Fields | Period | Coverage | Format |
|---|---|---|---|---|
| R2.1 Observations | 15-min and 1-h PM2.5, PM10, NO₂, O₃, SO₂, CO, NH₃; AT, RH, WS, WD, BP; validity and quality flags; units | 2023-01-01 → today | FTI Kidwai Nagar, Nehru Nagar, NSI Kalyanpur | CSV/Parquet, IST stated |
| R2.2 Instruments | Make and model per parameter; PM principle (BAM/TEOM); inlet height; heated inlet (yes/no) | Current + changes since 2023 | Same | Table |
| R2.3 QA | Zero/span, audits, calibration certificates, downtime logs | Aug–Nov 2026 (priority), then 2023→ | Same | PDF + CSV |
| R2.4 Siting | Coordinates, siting photos, surroundings (roads, obstructions) | Current | Same | GeoJSON + photos |

## R3. Sensor vendors: Airveda, Aurassure, Atmos (priority 2)
**Owner:** each vendor, through KMC/KSCL.

**Analytical purpose:** separate sensor response from pollution; validate calibration models; fix the units.

| Item | Fields | Coverage | Format |
|---|---|---|---|
| R3.1 Device registry | sensor id, make, model, PM element, firmware history, install date, mounting height, site photo, replacement history | Every Kanpur device | CSV |
| R3.2 Correction | Whether values are raw or corrected; the factory/field calibration method, reference used, coefficients, dates; RH correction on device or server | Every device | CSV + method note |
| R3.3 Maintenance | Cleaning, faults, outages, relocations | Aug–Nov 2026 → | CSV |
| R3.4 Atmos units | Units and conversion for NO₂, O₃, SO₂, CO, pressure (current values look like raw units); temperature constant at 22.8 °C | Atmos device | Written answer |
| R3.5 Co-location | Confirm the 6 devices at 26.5158 N, 80.2341 E and Airveda `1203260031` 16 m from CPCB FTI: mounting, inlet heights, distance, period | Those 7 devices | Written answer + photos |

## R4. IMD (priority 2): meteorological observations
**Owner:** IMD Meteorological Centre Lucknow.

**Analytical purpose:** measured wind and stability for transport and dispersion; validation of ERA5.

| Item | Fields | Period | Coverage | Format |
|---|---|---|---|---|
| R4.1 AWS | hourly WS, WD (from), T, RH, P, rain; station metadata (height, exposure) | 2025-01 → today | The 7 AWS stations (20011–20075) + Kanpur Chakeri | CSV, UTC/IST stated |
| R4.2 Upper air (if available) | Soundings / mixing height | Same | Nearest radiosonde | CSV |

## R5. Physical co-location and independent reference campaigns (priority 3)
**Owners:** KMC with UPPCB; possibly IIT Kanpur (to be explored).

**Analytical purpose:** ground truth for calibration and assurance; validation of independent measurements recorded in `air.field_report`.

| Item | Specification |
|---|---|
| R5.1 Reference co-location | A portable BAM/reference beside each network's sensors for 2–4 weeks in two seasons (winter, monsoon). 1-min to 1-h data; inlet heights matched within 1 m; distance under 5 m |
| R5.2 Spot verification | A handheld calibrated instrument for inspections (≥ 30 min per site), recorded in `air.field_report.independent_measurement` |
| R5.3 Site audit | Photos and a mounting checklist for the co-location site and the FTI pairing |

## R6. KMC / KSCL administrative data (priority 3, for diagnosis)
**Owner:** KMC departments, KDA and KSCL.

| Item | Fields | Format |
|---|---|---|
| R6.1 Construction & demolition | Permit id, location, start/end dates, size | CSV/GeoJSON |
| R6.2 Complaints | Waste burning and dust complaints: category, location, date (**no complainant details**) | CSV |
| R6.3 Road-dust control | Sweeping and sprinkling logs: route, date | CSV |
| R6.4 Industry | Consented units (UPPCB): category, location, stack info | CSV/GeoJSON |
| R6.5 Traffic | ICCC/ATCS counts or speeds: link, 15-min | CSV |
