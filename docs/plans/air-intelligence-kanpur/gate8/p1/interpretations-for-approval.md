# P1: five choices for your approval (Air Intelligence, Kanpur)

**For:** the owner, before P1 starts. **Date:** 21 December 2026. **Status: APPROVED by the owner on 22 December 2026, all five as recommended (option A).**

**Why these exist.** The protocol says *what* to predict and how to score it. In five places it can be read more than one way, and the runner had to pick one reading. The picks are listed here so that you decide them, not the code.

**What was not used to pick them.** None was chosen by looking at results:
- The November replays (v2 and v3) were run after the choices were written into the configuration, and nothing was changed afterwards.
- No accuracy figure was computed from the 24-hour dry run (20–21 December). So December data has not influenced any choice either.

**How to approve.**
- If you approve all five as recommended, nothing changes in the code. P1 can start at the first hourly run after your approval (`p1-protocol-FROZEN.md` §12).
- If you pick an alternative for any of them, the runner must be changed, rebuilt and re-tested, followed by a new dry run of at least 24 hours. That delays the start by about 1–2 days.

**Already settled (not open):** the models M0–M8 and the fallback estimate E, the alignment (low-cost hour *t* paired with CPCB hour *t+1*), the eligibility rules v1.1, the acceptance criteria A1–A6, the statistics (24 h and 168 h blocks, 2,000 resamples, seed 20261220, 2 µg/m³ threshold for M8 against M7), the exclusion of Atmos, and the 8-week duration.

## Summary

| # | Question | Recommended (already implemented) | Main alternative | What you give up with the recommendation |
|---|---|---|---|---|
| 1 | How M7 combines several reference sensors into one correction factor | **Weighted median** | Weighted mean | A slightly less smooth factor. It can step when two sensors' weights cross. |
| 2 | Which Aurassure hours count as "stuck at the ceiling" | **Exactly 700, or ≥ 3 flat hours at ≥ 650** | Any 3 h ≥ 650, or exactly 700 only | It may miss a stuck value that wobbles by more than 2%. |
| 3 | Whose past errors set the width of the uncertainty band | **The held-out station's own past errors** | The other two stations' past errors | Band widths use that station's past measurements (its predictions never do). |
| 4 | What happens to the simple baselines when low-cost data are missing | **Baselines are still issued; the gap is shown separately** | No prediction at all for that hour | Nothing material. You already directed this (AM-3). |
| 5 | How old a value may be and still be used | **CPCB 24 h, CAMS 6 h, and 3 h for persistence in E** | No limit, or 3 h everywhere | M1 sometimes uses a value a few hours old. This is recorded and reported. |

## 1. M7: one correction factor from several reference sensors

**The question.** M7 corrects each low-cost network with one factor learnt from the sensors near a CPCB station. Several sensors contribute, each with a reliability weight. How should they be combined?

| | Option A: weighted median (**recommended**) | Option B: weighted mean |
|---|---|---|
| How it works | All the hourly sensor-to-CPCB ratios are pooled, each carrying its sensor's weight. The middle value is taken. Sensors marked faulty or restricted are left out. | The ratios are averaged first per sensor, then the sensor averages are weighted. |
| Strength | One bad sensor with a low weight hardly moves the factor. This is what amendment AM-1 says. | The factor changes smoothly from day to day. |
| Weakness | With only two good sensors, the factor sits near the heavier one, so it can jump when their weights cross. | Every sensor pulls the factor in proportion to its weight, including a slightly wrong one. |
| Evidence (retrospective, November) | About 0.4 µg/m³ apart on the same 1,602 hours. That is too small to choose on, and choosing on it would be tuning. | |

**Consequence if approved.** No change. Each M7 line records the sensors used, their weights and the sensors left out, so a jump can always be explained.

## 2. Aurassure ceiling: which hours are "stuck"

**The question.** Some Aurassure sensors stop rising at about 650–700 (a ceiling in the device or the vendor's processing). These hours are not real measurements, and they should not enter the calibration. Which hours should be flagged?

| | Option A: exactly 700, or ≥ 3 flat hours at ≥ 650 (**recommended**) | Option B: any 3 hours at ≥ 650 | Option C: exactly 700 only |
|---|---|---|---|
| What is flagged | The value 700.0, or 3+ consecutive hours all ≥ 650 that vary by ≤ 2% | Every run of 3+ hours at ≥ 650 | Only 700.0 |
| Risk | It may miss a stuck value that wobbles by more than 2% | It removes genuine winter peaks. Raw 650 is about CPCB 240, because Aurassure reads about 2.7× high, so the worst pollution hours would be dropped exactly when they matter most. | It misses the plateau at about 652 seen on one sensor |
| November (retrospective) | 583 hours flagged (2.2% of low-cost hours) | more | fewer |

**Consequence if approved.** No change. The weekly report gives the share of flagged hours. The vendor is told about the ceiling.

## 3. Uncertainty band: whose past errors set its width

**The question.** M6, M7 and M8 each give an 80% band: "the true value should fall inside it 8 times in 10". Its width is learnt from the model's own recent errors (the last 14 days, computed daily). Each prediction is made for a station *without* using that station's data. So should the band also ignore that station's past errors?

| | Option A: the held-out station's own past errors (**recommended**, what the protocol text says) | Option B: pool the other two stations' past errors |
|---|---|---|
| What it uses | Errors measured at that station **in the past**, only after they were stored and before the daily refit | Errors at the other two stations |
| Strength | The band adapts to how hard that site is: Nehru Nagar is harder than NSI. November coverage was 0.84 (target 0.75–0.85). | The station's data are not used anywhere, not even for the band width. |
| Weakness | The band width (only the width) uses the station's own past truth | The bands would probably be too wide at one station and too narrow at another, so A2 (coverage) becomes harder to read |

**Consequence if approved.** No change. The report states plainly that band widths use the station's past truth, while predictions, correction factors and eligibility never do. The leakage guard and tests enforce the rest.

**Note for the first days of P1.** A band needs at least 3 days of P1's own errors. So **for about the first 4 days there are no bands**: the dry run also had none. A2 is judged only on the hours that have a band, and the report gives that count.

## 4. When low-cost data are missing (you directed this; please confirm)

**The question.** If the low-cost data for the previous hour have not arrived, should the hour get no prediction at all, or should the models that do not need low-cost data still be issued?

| | Option A: baselines still issued, the gap shown separately (**recommended**; amendment AM-3, as you directed) | Option B: no prediction for that hour |
|---|---|---|
| What happens | M0, M1, M2 and M2c are issued every hour. M3–M8 are issued once the low-cost hour arrives. If it is still missing 2 hours later, they are recorded as "not available, low-cost hour not stored", with that reason. The fallback estimate E then uses M1. | Every model is missing for that hour |
| Effect on A6 (≥ 90% of hours) | A6 measures whether the *pipeline* ran. Low-cost outages are reported separately, as source availability. | A6 mixes pipeline failures with supplier outages |
| Seen in the dry run | The iDSS interruption on 21 Dec (05:25–07:25 UTC) hit 2 target hours. The baselines were issued on time, and E fell back to M1 (6 station-hours). | Those 2 hours would have had nothing at all |

**Consequence if approved.** No change. This confirms AM-3, which is already implemented.

## 5. How old a value may be

**The question.** When the newest value is late, how old a value may a model still use?

| | Option A (**recommended**) | Option B: no limit | Option C: 3 h everywhere |
|---|---|---|---|
| CPCB (M0, M1) | up to 24 h old | any age | up to 3 h |
| CAMS (M2, M2c) | up to 6 h old | any age | up to 3 h |
| Persistence in the fallback E | up to 3 h | — | 3 h |
| Effect | The baselines stay available through short CPCB outages. Each line records the age (`other_station_age_h`, `stations_offline`), and the report has a "reference offline" group. E never shows persistence older than 3 h. | After a multi-day station outage, M1 would interpolate days-old values | The baselines would drop out exactly when a reference is unhealthy, so A1 and A5 would be judged on fewer hours |
| Seen in the dry run | Nehru Nagar sent no CPCB values for 08:00–10:00 UTC on 21 Dec. M1 used values 2–4 h old for those hours, and they are flagged. CAMS was 1 h old twice (20 Dec 17:00 and 21 Dec 15:00). | | |

**Consequence if approved.** No change. The weekly report shows how much of M1's performance rests on stale values.

## Approval record

| # | Choice | Decision (A = recommended) | Date |
|---|---|---|---|
| 1 | M7 combination: weighted median | **A (approved)** | 2026-12-22 |
| 2 | Aurassure ceiling rule | **A (approved)** | 2026-12-22 |
| 3 | Band width from the held-out station's own past errors | **A (approved)** | 2026-12-22 |
| 4 | Baselines issued when low-cost data are missing (AM-3) | **A (approved)** | 2026-12-22 |
| 5 | Staleness limits 24 h / 6 h / 3 h | **A (approved)** | 2026-12-22 |

Once approved, these five become part of the frozen protocol (`p1-protocol-FROZEN.md` §6). Any later change is a dated amendment and never applies to results already scored.
