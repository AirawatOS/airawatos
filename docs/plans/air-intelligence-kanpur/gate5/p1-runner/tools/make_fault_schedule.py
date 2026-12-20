"""Pre-generates the weekly synthetic-fault schedule (protocol 7). Run once, before P1; output is frozen config.
The anchor itself is drawn at run time (from the anchors eligible at the week's first refit) with the week's seed."""
import json, sys
import numpy as np
import pandas as pd

MASTER_SEED = 20261220
FAULTS = ["gain_x0.4", "gain_x2", "drift_2pct_per_day", "timing_shift_+1h", "frozen"]
rng = np.random.default_rng(MASTER_SEED)
weeks = pd.date_range("2026-10-05", "2027-03-29", freq="7D", tz="UTC")   # Mondays, ISO 2026-W41 .. 2027-W13
order = []
while len(order) < len(weeks):
    order += list(rng.permutation(FAULTS))
out = {"schema": "p1-fault-schedule-1", "master_seed": MASTER_SEED, "generated": "2026-12-20",
       "faults": FAULTS, "anchor_rule": "rng(seed).integers over the sorted anchors classed anchor_eligible (network-level, v1.1) at the first refit on/after onset; if none, the sorted non-gated candidate anchors with weight > 0",
       "injection": {"gain_x0.4": "x * 0.4", "gain_x2": "x * 2", "drift_2pct_per_day": "x * (1 + sign*0.02)^(days since onset)",
                     "timing_shift_+1h": "value at t replaced by value at t-1 (reports 1 h late)", "frozen": "last value before onset repeated"},
       "qa_policy": "injected values keep the original QA mask (worst case: QA misses the fault)",
       "weeks": []}
for i, w in enumerate(weeks):
    iso = w.isocalendar()
    seed = int(rng.integers(1, 2**31 - 1))
    out["weeks"].append({"iso_week": f"{iso[0]}-W{iso[1]:02d}", "onset": w.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "end": (w + pd.Timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ"), "seed": seed, "fault": order[i],
                         "drift_sign": int(rng.choice([-1, 1]))})
json.dump(out, open(sys.argv[1], "w"), indent=1)
print(len(out["weeks"]), "weeks")
