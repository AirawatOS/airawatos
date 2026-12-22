"""E3 comparison: rules v0.2-a (seed+2, the design round) vs v0.2-b on the same draws (seed+2, in-sample for the revision)
and on fresh draws (seed+3, the honest estimate for v0.2-b). Writes e3_comparison.csv and figures/e3_recovery_a_vs_b.png."""
import json, os
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
H = os.path.dirname(os.path.abspath(__file__))
runs = {"v0.2-a seed+2": "e3a_seed2", "v0.2-b seed+2 (tuning draws)": "e3b_seed2", "v0.2-b seed+3 (fresh)": "e3b_seed3"}
rows = []
for lab, f in runs.items():
    for typ, v in json.load(open(os.path.join(H, f + "_results.json")))["summary"].items():
        rows.append({"run": lab, "type": typ, "target": v["target"], "events": v["events"], "recovered": v["recovered"], "rate": v["recovery_rate"],
                     "ci_lo": v["ci90"][0], "ci_hi": v["ci90"][1], "lenient_rate": v.get("lenient_rate"), "detected": v["mean_detected_share"],
                     "baseline_target_share": v["mean_baseline_target_share"], "majority_counts": json.dumps(v["majority_counts"])})
T = pd.DataFrame(rows); T.to_csv(os.path.join(H, "e3_comparison.csv"), index=False)
types = list(dict.fromkeys(T.type)); C = {"v0.2-a seed+2": "#8a8984", "v0.2-b seed+2 (tuning draws)": "#eb6834", "v0.2-b seed+3 (fresh)": "#2a78d6"}
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#c3c2b7"})
fig, ax = plt.subplots(figsize=(9.5, 6.2)); y = np.arange(len(types)); h = 0.26
for k, (lab, col) in enumerate(C.items()):
    d = T[T.run == lab].set_index("type").reindex(types)
    yy = y + (k - 1) * h
    ax.barh(yy, d.rate, height=h, color=col, edgecolor="white", linewidth=1.5, label=lab)
    ax.errorbar(d.rate, yy, xerr=[d.rate - d.ci_lo, d.ci_hi - d.rate], fmt="none", ecolor="#0b0b0b", capsize=2, lw=0.8)
tg = T.drop_duplicates("type").set_index("type").target
ax.set_yticks(y); ax.set_yticklabels([f"{t.replace('_', ' ')}\n-> {tg[t].replace('_', ' ')}" for t in types], fontsize=8); ax.invert_yaxis()
ax.set_xlim(0, 1); ax.set_xlabel("event recovery rate (majority label = target; 90% Wilson interval)")
ax.legend(frameon=False, loc="lower right"); ax.set_title("Synthetic injection recovery: rule versions and seeds (25 events per type)", loc="left", fontsize=9)
fig.tight_layout(); fig.savefig(os.path.join(H, "figures", "e3_recovery_a_vs_b.png"), dpi=130); plt.close(fig)
print(T.pivot(index="type", columns="run", values="rate").reindex(types).to_string())
