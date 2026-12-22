"""Static PNGs for findings.md (reference palette: blue = highlighted, gray = context)."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import common as C

BLUE, ORANGE, AQUA, GRAY, INK, MUTED = "#2a78d6", "#eb6834", "#1baf7a", "#b4b2a9", "#1f1e1c", "#6b6a64"
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": MUTED,
                     "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True,
                     "grid.color": "#e6e4dd", "grid.linewidth": 0.6, "axes.axisbelow": True})


def J(n):
    return json.load(open(f"{C.RES}/{n}"))


def fig_a():
    a = J("a_maintenance_results.json")
    P = a["policies"]
    ci = a["paired_fault_days_vs_random"]
    order = sorted(P, key=lambda p: P[p]["mean_fault_days"])
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.8), gridspec_kw={"width_ratios": [1.4, 1]})
    y = np.arange(len(order))
    vals = [P[p]["mean_fault_days"] for p in order]
    best = {"mcda_ext", "rule", "mcda_c8"}
    ax[0].barh(y, vals, color=[BLUE if p in best else GRAY for p in order], height=0.6)
    for i, p in enumerate(order):
        c = ci.get(p)
        if c and p != "random":
            lo, hi = P["random"]["mean_fault_days"] + np.array(c["ci95"])
            ax[0].plot([lo, hi], [i, i], color=INK, lw=1)
        ax[0].text(max(vals[i], (P["random"]["mean_fault_days"] + ci[p]["ci95"][1]) if p in ci else vals[i]) + 0.4, i, f"{vals[i]:.1f}", va="center", color=INK, fontsize=8)
    ax[0].set_yticks(y, order)
    ax[0].invert_yaxis()
    ax[0].set_xlabel("mean fault-days per injected fault (lower is better)")
    ax[0].set_title("(a) Maintenance: days a fault stays undiscovered", loc="left", fontsize=10, color=INK)
    ax[1].scatter([P[p]["km_per_day"] for p in order], vals, s=36, color=[BLUE if p in best else GRAY for p in order],
                  edgecolor="white", linewidth=1.5, zorder=3)
    for p in order:
        if p in best | {"random", "round_robin", "route_budget", "route_budget_60km", "blind_mix"}:
            ax[1].annotate(p, (P[p]["km_per_day"], P[p]["mean_fault_days"]), fontsize=7, color=MUTED, xytext=(4, 2), textcoords="offset points")
    ax[1].set_xlabel("straight-line km per day (k = 5)")
    ax[1].set_ylabel("mean fault-days")
    ax[1].set_title("travel vs benefit", loc="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(f"{C.FIG}/a_policies.png", dpi=150)


def fig_b():
    b = J("bd_map_results.json")
    pr = b["b1"]["predictors"]
    order = ["past_error", "exposure", "conf_w80", "severity", "mcda", "random", "gp_sd", "dist"]
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
    y = np.arange(len(order))
    med = [pr[p]["spearman_median"] for p in order]
    ax[0].barh(y, med, color=[BLUE if p == "past_error" else GRAY for p in order], height=0.6)
    for i, p in enumerate(order):
        lo, hi = pr[p]["spearman_iqr"]
        ax[0].plot([lo, hi], [i, i], color=INK, lw=1)
    ax[0].axvline(0, color=MUTED, lw=0.8)
    ax[0].set_yticks(y, order)
    ax[0].invert_yaxis()
    ax[0].set_xlabel("weekly Spearman with realized map error (median, IQR)")
    ax[0].set_title("(b1) What predicts where the map is wrong", loc="left", fontsize=10, color=INK)
    s1, s4 = b["b2_1week"], b["d3_4weeks"]
    strat = ["random", "rule_farthest", "gp_uniform", "gp_exposure", "mcda_top", "oracle_greedy"]
    x = np.arange(len(strat))
    ax[1].bar(x - 0.2, [s1["mse_reduction_pct_mean"][s] for s in strat], 0.36, color=BLUE, label="realized, 1-week campaign")
    ax[1].bar(x + 0.2, [s1["gp_predicted_var_reduction_pct_mean"][s] for s in strat], 0.36, color=GRAY, label="GP-predicted")
    ax[1].axhline(0, color=MUTED, lw=0.8)
    ax[1].set_xticks(x, strat, rotation=30, ha="right")
    ax[1].set_ylabel("% reduction of error at other hidden sites")
    ax[1].set_title("(b2) 3 added sites barely help elsewhere", loc="left", fontsize=10, color=INK)
    ax[1].legend(frameon=False, fontsize=7)
    fig.tight_layout()
    fig.savefig(f"{C.FIG}/b_map_verification.png", dpi=150)


def fig_d():
    b = J("bd_map_results.json")["d12"]["refs_plus_lowcost"]
    d = C.load()
    cells = C.cells()
    fig, ax = plt.subplots(figsize=(6, 5))
    w = np.minimum(cells.exposure_proxy, np.quantile(cells.exposure_proxy[cells.exposure_proxy > 0], 0.99))
    sc = ax.scatter(cells.lon, cells.lat, c=w, cmap="Greys", s=22, marker="h", linewidths=0, vmin=0, vmax=w.max() * 1.1)
    m = d["meta"]
    ax.scatter(m.lon, m.lat, s=10, color=MUTED, label="low-cost sensor", zorder=3)
    ax.scatter(d["ref"].lon, d["ref"].lat, s=60, marker="s", color=INK, label="CPCB", zorder=4)
    mk = {"uniform": (BLUE, "o"), "exposure": (ORANGE, "^"), "coverage": (AQUA, "D")}
    for k, (c, mm) in mk.items():
        pts = np.array(b["sites"][k])
        ax.scatter(pts[:, 1], pts[:, 0], s=70, marker=mm, color=c, edgecolor="white", linewidth=1.5, label=f"greedy {k}", zorder=5)
    ax.set_xlim(80.15, 80.48)
    ax.set_ylim(26.35, 26.6)
    ax.legend(frameon=False, fontsize=7, loc="lower left")
    ax.set_title("(d) Six-reference placements by objective\n(shading = ward-area exposure PROXY, not population)", loc="left", fontsize=9, color=INK)
    fig.tight_layout()
    fig.savefig(f"{C.FIG}/d_placement_map.png", dpi=150)


def fig_ce():
    c = J("c_source_results.json")
    e = pd.read_csv(f"{C.RES}/e_power_table.csv")
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    meth = ["rule_max_excess", "mcda", "matched_filter", "random_site"]
    x = np.arange(len(meth))
    ax[0].bar(x - 0.2, [c["hit3_detectable"][m] for m in meth], 0.36, color=BLUE, label="hit@3 (plume within reach of a sensor)")
    ax[0].bar(x + 0.2, [c["top1_is_distractor_plume_runs"][m] for m in meth], 0.36, color=ORANGE, label="top-1 is an instrument fault")
    ax[0].set_xticks(x, meth, rotation=20, ha="right")
    ax[0].set_ylim(0, 0.5)
    ax[0].legend(frameon=False, fontsize=7)
    ax[0].set_title("(c) Source investigation (synthetic plumes)", loc="left", fontsize=10, color=INK)
    s = e[e.pre_weeks == 4]
    for dsg, col in (("pre_post_raw", GRAY), ("pre_post_residual", ORANGE), ("did_controls", BLUE)):
        q = s[s.design == dsg]
        ax[1].plot(q.post_weeks, q.power_20pct, marker="o", color=col, lw=2, ms=6, label=dsg)
    ax[1].set_xscale("log", base=2)
    ax[1].set_xticks([1, 2, 4, 8], ["1", "2", "4", "8"])
    ax[1].set_ylim(0, 1)
    ax[1].set_xlabel("post-period weeks (4 weeks before)")
    ax[1].set_ylabel("power for a 20 % local reduction")
    ax[1].legend(frameon=False, fontsize=7)
    ax[1].set_title("(e) Intervention verification (design)", loc="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(f"{C.FIG}/ce_source_intervention.png", dpi=150)


if __name__ == "__main__":
    fig_a()
    fig_b()
    fig_d()
    fig_ce()
    print("ok")


def split_example_list():
    """Separate known outages (> 7 d without usable data) into the remote-ticket queue, as in the simulation."""
    import re
    df = pd.read_csv(f"{C.RES}/a_example_ranked_list_2026-12-20.csv")
    def q(r):
        m = re.search(r"last usable (\d+) d ago", str(r))
        return "remote_ticket_queue" if m and int(m.group(1)) > 7 else "field_list"
    df["queue"] = df.reasons.map(q)
    df.to_csv(f"{C.RES}/a_example_ranked_list_2026-12-20.csv", index=False)
    return df


if __name__ == "__main__":
    split_example_list()
