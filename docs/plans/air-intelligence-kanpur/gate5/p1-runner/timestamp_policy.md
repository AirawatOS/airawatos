# P1 timestamp policy

Five different times are involved in every P1 prediction. Mixing them up is the easiest way to leak the future into a prediction, so each has one name and one meaning.

| Term | Meaning | Where it lives |
|---|---|---|
| **Physical observation time** | When the air was sampled. A low-cost sensor or CPCB analyser samples continuously and reports an hourly aggregate. | Not stored separately. It is implied by the aggregation window. |
| **Aggregation window** | The hour the value averages over. Low-cost (iDSS): the label is the **window start** as stored (`observed_at` = t, window [t, t+1 h)). CPCB: the label convention is **not documented**. The data show low-cost hour t matches CPCB label t+1 (Gate 5: lag-correlation peak at +1 h for 13 of 17 sensors), consistent with CPCB labelling by window end. | `observed_at` |
| **Label** | The timestamp the registry carries for the value (`observed_at`). P1 never re-labels data. Alignment is applied when pairing or predicting. | `observed_at`; the prediction's `target_hour` = CPCB label H |
| **Data availability (`stored_at`)** | When the value became readable in the registry: its `tx_from`. Typical values: low-cost t+1:25, CPCB t+1:20, CAMS t+0:10. A later re-ingestion creates a new version with a later `tx_from`. P1 uses the version that was stored at prediction time. | `stored_at` in readings.csv and cams.csv (= `tx_from`) |
| **Prediction issuance time** | `predicted_at` = the run's data cut (`now.txt`, taken **before** the extraction query). `written_at` is the wall-clock time the line was written. For scoring, `committed_at` = max(`predicted_at`, `written_at`). | prediction and estimate lines |

## Frozen alignment

Low-cost hour t ↔ CPCB label t+1.

- A prediction for target H (the CPCB label hour) uses low-cost hour **H−1** and CPCB labels **≤ H−1**.
- Calibration pairs are (LC_t, CPCB_t+1). A pair counts as available at label t+1, and only if both values are stored.
- Eligibility for day D uses data up to D−1 23:00 only.
- The alignment **orders values**. It never decides when a value is available; only `stored_at` does.

## How the runner enforces it

1. **Input filter.** Every row with `stored_at > predicted_at` is dropped on read (`read_inputs`) and counted in `runs/*.log` (`readings_dropped_stored_after_cut`). The as-of view keeps, per (sensor, hour), the latest version stored at or before the cut.
2. **Leakage guard.** Every line is checked before it is committed (`Runner.guard`; E lines are checked in `_run`). Abridged:

   ```python
   if rec["inputs_max_stored_at"] is not None and ts(rec["inputs_max_stored_at"]) > self.now:
       raise LeakageError(...)                      # an input stored after predicted_at
   if "lc_hour" in inp and ts(inp["lc_hour"]) >= H:
       raise LeakageError(...)                      # low-cost hour not before the target
   if any(ts(x) >= H for x in cpcb_labels_used):
       raise LeakageError(...)                      # CPCB label at/after the target
   # leave-station-out: the held-out station's CPCB, or an anchor paired with it, never enters an LSO instance
   ```

   A gain fitted after `predicted_at` also raises (`gain_for`).
3. **Truth after prediction.** `truth_known_at_prediction` is set when the CPCB value for (station, H) is already stored at issuance. Such lines are excluded from primary scoring. `score.py` also drops any row where `committed_at ≥ tx_from`.
4. **Daily refits** use data with labels before D, and only versions stored by the refit time.

The replay tests check all four independently against the simulated stream (`tests/test_replay.py`).

## Sources excluded

`atmos` is excluded from every input (amendment AM-2), with reason `atmos_timestamp_offset_unresolved`. Its registry timestamps appear offset by about 5–6 h: its daily cycle matches CPCB only when shifted +5 h (r 0.95, against −0.18 unshifted).

This is a source or labelling defect under investigation, not an exclusion for poor performance. If the defect is fixed upstream, re-inclusion is a dated amendment and never retroactive.

## Clock

All times are UTC ISO-8601 with `Z`. Hours are hour-start labels. The runner never reads the system clock for decisions: the clock is used only for `written_at`.
