"""E3 — synthetic injection recovery (evaluation without ground-truth sources).
Each replicate takes a 28-day slice of the real data (16 d before onset for the trailing baselines, 12 d after), plants one
known effect in an in-memory copy, re-runs the frozen rules (coefficients from the full unmodified run) and compares the labels
of the injected units with (a) the target category and (b) the labels of the same units in the unmodified slice.
The snapshot files are only read. Outputs: e3_results.json, e3_events.csv, figures/e3_recovery.png"""
import json, os
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import sys
import s4lib as L
VER = sys.argv[1] if len(sys.argv) > 1 else "b"; SOFF = int(sys.argv[2]) if len(sys.argv) > 2 else 3
TAG = f"e3{VER}_seed{SOFF}"

OUT = L.HERE; FIG = os.path.join(OUT, "figures"); SEED = L.CFG["seed"]; rng = np.random.default_rng(SEED + SOFF)
IST = "Asia/Kolkata"; P0 = L.CFG["params"]; IC = L.CFG["injections"]; NREP = IC["replicates"]
D = L.load(); PV = {"rules_version": VER}; FIX = L.diagnose(D, PV)["fixed"]
idx = D["idx"]; meta = D["meta"]; cols = list(D["Y"].columns)
Dkm = L.km_matrix(meta.lat.values, meta.lon.values)
lk = np.asarray(meta.location_key.fillna("").values, dtype=object)
sib = (lk[:, None] == lk[None, :]) & ~np.eye(len(cols), dtype=bool)
nbr = (Dkm <= P0["neighbour_km"]) & ~sib & ~np.eye(len(cols), dtype=bool)
B_H, A_H = IC["window_days_before"] * 24, IC["window_days_after"] * 24
ctxv = D["ctx"]


def slice_(t0):
    a, b = t0 - B_H, t0 + A_H
    S = {}
    for k, v in D.items():
        if isinstance(v, (pd.DataFrame, pd.Series)) and k != "meta": S[k] = v.iloc[a:b].copy()
        else: S[k] = v
    S["idx"] = D["idx"][a:b]
    return S, B_H                       # onset position within slice


def city_net_median(S):
    out = pd.DataFrame(index=S["Y"].index, columns=S["Y"].columns, dtype=float)
    for n in L.LC:
        c = meta.index[meta.network == n]; out[c] = np.repeat(S["Y"][c].median(1).values[:, None], len(c), 1)
    return out


def pick_window(need_wind=False):
    for _ in range(200):
        t0 = int(rng.integers(B_H + 24 * 3, len(idx) - A_H))
        if need_wind and ctxv.atm_wind_from_deg.iloc[t0:t0 + 120].notna().mean() < 0.7: continue
        if D["Y"].iloc[t0:t0 + 120].notna().sum(1).median() < 30: continue
        return t0
    raise RuntimeError("no window")


def pick_sensor(S, t, hours, min_nb=2, require_coloc=False):
    cov = S["Y"].iloc[t:t + hours].notna().mean()
    cands = [j for j, s in enumerate(cols) if cov[s] >= 0.8 and (S["Y"].iloc[:, nbr[j]].iloc[t:t + hours].notna().mean() >= 0.8).sum() >= min_nb
             and (not require_coloc or isinstance(meta.colocation_group.iloc[j], str))]
    if require_coloc:
        cands = [j for j in range(len(cols)) if isinstance(meta.colocation_group.iloc[j], str) and cov[cols[j]] >= 0.8 and
                 (S["Y"].iloc[t:t + hours, np.where(sib[j])[0]].notna().mean() >= 0.8).sum() >= 2]
    return int(rng.choice(cands)) if cands else None


def city_eval(o_mod, o_base, t, hours, target):
    cm, cb = o_mod["city"].iloc[t:t + hours], o_base["city"].iloc[t:t + hours]
    det = float(cm.elevated.mean()); lab = cm.primary[cm.elevated].dropna()
    lab_b = cb.primary.where(cb.elevated).fillna("not_elevated")
    maj = lab.value_counts().index[0] if len(lab) else "not_elevated"
    sm, sb = o_mod["sensor_hours"], o_base["sensor_hours"]
    spurious = int(((sm.t >= t) & (sm.t < t + hours)).sum() - ((sb.t >= t) & (sb.t < t + hours)).sum())
    return {"detected_share": det, "target_share": float((lab == target).mean()) if len(lab) else 0.0, "majority": maj,
            "recovered": bool(maj == target and det >= 0.3), "baseline_target_share": float((lab_b == target).mean()),
            "labels": lab.value_counts(normalize=True).round(3).to_dict(), "spurious_sensor_hours": spurious}


def sensor_eval(o_mod, o_base, units, target, lenient=()):
    """units: list of (t, j) injected sensor-hours."""
    sm = o_mod["sensor_hours"].set_index(["t", "j"]).primary; sb = o_base["sensor_hours"].set_index(["t", "j"]).primary
    u = pd.MultiIndex.from_tuples(units, names=["t", "j"])
    got = sm.reindex(u); base = sb.reindex(u)
    det = float(got.notna().mean()); lab = got.dropna()
    maj = lab.value_counts().index[0] if len(lab) else "not_diagnosed"
    ok = (lab == target) | lab.isin(lenient)
    return {"detected_share": det, "target_share": float((lab == target).mean()) if len(lab) else 0.0, "lenient_share": float(ok.mean()) if len(lab) else 0.0,
            "majority": maj, "recovered": bool(maj == target and det >= 0.3), "recovered_lenient": bool((maj == target or maj in lenient) and det >= 0.3),
            "baseline_target_share": float((base == target).mean()), "baseline_diagnosed_share": float(base.notna().mean()),
            "labels": lab.value_counts(normalize=True).round(3).to_dict()}


def run(S, **kw):
    return L.diagnose(S, PV, fixed=FIX, **kw)


EV = []
for typ, spec in IC["types"].items():
    for rep in range(NREP):
        need_wind = typ in ("local_plume_wind_gated",)
        t0 = pick_window(need_wind); S, t = slice_(t0); M = L.copy_data(S)
        rec = {"type": typ, "rep": rep, "onset_utc": str(idx[t0])}
        if typ.startswith("regional") or typ.startswith("accumulation"):
            h = spec["hours"]; sl = slice(t, t + h)
            if typ.startswith("regional"):
                f = spec["factor"]
                for k in ("Y", "PM10", "CP"): M[k].iloc[sl] = M[k].iloc[sl] * f
                if typ == "regional_step_with_cams": M["ctx"].iloc[sl, M["ctx"].columns.get_loc("reg_cams_pm25")] *= f
                target = "regional_transport" if typ == "regional_step_with_cams" else "city_scale_unexplained"
            else:
                pf = spec["pblh_factor"]; binj = spec["beta_inj"] if spec["beta_inj"] != "empirical" else -FIX["beta_city_on_vent"]
                M["ctx"].iloc[sl, M["ctx"].columns.get_loc("atm_pblh_m")] *= pf
                gain = pf ** (-binj)
                for k in ("Y", "PM10", "CP"): M[k].iloc[sl] = M[k].iloc[sl] * gain
                if typ == "accumulation_cams_responds" or typ.endswith("cams_responds"):
                    M["ctx"].iloc[sl, M["ctx"].columns.get_loc("reg_cams_pm25")] *= pf ** FIX["beta_cams_on_vent"]
                target = "meteorological_accumulation"
            rec.update({"level": "city", "target": target, **city_eval(run(M), run(S), t, h, target)})
        else:
            if typ == "local_plume_wind_gated":
                hours = spec["days"] * 24; j = pick_sensor(S, t, hours)
                if j is None: continue
                wd = S["ctx"].atm_wind_from_deg.iloc[t:t + hours]; ws = S["ctx"].atm_wind_speed_ms.iloc[t:t + hours]
                secs = L.sector_of(wd.values); vc = pd.Series(secs[np.isfinite(secs)]).value_counts()
                sigma = float(rng.choice(vc.index[:3])) * 45
                gate = (np.abs(((wd.values - sigma) + 180) % 360 - 180) <= spec["sector_halfwidth_deg"]) & (ws.values >= 1)
                cm = city_net_median(S).iloc[t:t + hours, j].values
                add = np.where(gate, spec["amplitude"] * cm, 0.0)
                M["Y"].iloc[t:t + hours, j] += add; M["PM10"].iloc[t:t + hours, j] += add / 0.6
                units = [(t + i, j) for i in range(hours) if gate[i] and np.isfinite(S["Y"].iloc[t + i, j])]
                om = run(M); res = sensor_eval(om, run(S), units, "local_source")
                cpf = om["cpf"].iloc[j]; top = cpf.idxmax() if cpf.notna().any() else None
                res["cpf_top_sector_matches"] = bool(top == L.SECTORS[int(sigma // 45)]); res["sector"] = L.SECTORS[int(sigma // 45)]; res["hours_active"] = int(gate.sum())
                rec.update({"level": "sensor", "target": "local_source", "sensor": cols[j], **res})
            elif typ == "neighbourhood_plume":
                hours = spec["days"] * 24
                cands = [j for j in range(len(cols)) if (Dkm[j] <= spec["radius_km"]).sum() >= 4]
                jc = int(rng.choice(cands)); d = Dkm[jc]
                w = np.exp(-d ** 2 / (2 * spec["sigma_km"] ** 2)) * (d <= spec["radius_km"])
                hrs = S["Y"].index[t:t + hours].tz_convert(IST).hour
                gate = np.isin(hrs, spec["ist_hours"])
                cm = city_net_median(S).iloc[t:t + hours].values
                add = spec["amplitude"] * cm * w[None, :] * gate[:, None]
                M["Y"].iloc[t:t + hours] = M["Y"].iloc[t:t + hours].values + add; M["PM10"].iloc[t:t + hours] = M["PM10"].iloc[t:t + hours].values + add / 0.6
                tgt_j = np.where(w >= 0.5)[0]
                units = [(t + i, j) for i in range(hours) if gate[i] for j in tgt_j if np.isfinite(S["Y"].iloc[t + i, j])]
                res = sensor_eval(run(M), run(S), units, "neighbourhood_emission")
                rec.update({"level": "sensor", "target": "neighbourhood_emission", "sensor": cols[jc], "n_target_sensors": int(len(tgt_j)), **res})
            else:
                coloc = typ == "fault_colocated_gain"
                hours = spec.get("days", 1) * 24 if "days" in spec else spec["hours"]
                j = pick_sensor(S, t, hours, require_coloc=coloc)
                if j is None: continue
                sl = slice(t, t + hours)
                if typ in ("fault_gain_step", "fault_colocated_gain"):
                    M["Y"].iloc[sl, j] *= spec["factor"]; M["PM10"].iloc[sl, j] *= spec["factor"]
                    units = [(t + i, j) for i in range(hours)]
                elif typ == "fault_spikes":
                    hh = rng.choice(hours, spec["n_hours"], replace=False)
                    for i in hh: M["Y"].iloc[t + i, j] *= spec["factor"]; M["PM10"].iloc[t + i, j] *= spec["factor"]
                    units = [(t + int(i), j) for i in hh]
                elif typ == "fault_frozen":
                    v = float(np.nanmax(S["Y"].iloc[t - 24:t, j].values)); M["Y"].iloc[sl, j] = v
                    M["PM10"].iloc[sl, j] = np.nanmax(S["PM10"].iloc[t - 24:t, j].values)
                    units = [(t + i, j) for i in range(hours)]
                elif typ == "fault_rh_artefact":
                    rh = S["RH"].iloc[sl, j].values
                    g = 1 + spec["gain_per_15pct_above_85"] * np.clip(np.nan_to_num(rh) - 85, 0, None) / 15
                    M["Y"].iloc[sl, j] = S["Y"].iloc[sl, j].values * g; M["PM10"].iloc[sl, j] = S["PM10"].iloc[sl, j].values * g
                    units = [(t + i, j) for i in range(hours) if g[i] > 1.3]
                    if not units: continue
                units = [u for u in units if np.isfinite(S["Y"].iloc[u[0], u[1]])]
                res = sensor_eval(run(M), run(S), units, "sensor_artefact", lenient=("unknown",))
                rec.update({"level": "sensor", "target": "sensor_artefact", "sensor": cols[j], **res})
        EV.append(rec)
    print(typ, "done", flush=True)

E = pd.DataFrame(EV)


def wilson(k, n, z=1.645):
    if n == 0: return [None, None]
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]


summ = {}
for typ, g in E.groupby("type", sort=False):
    k = int(g.recovered.sum()); n = len(g)
    lab = {}
    for d in g["labels"]:
        for a, b in d.items(): lab[a] = lab.get(a, 0) + b / n
    s = {"target": g.target.iloc[0], "events": n, "recovered": k, "recovery_rate": round(k / n, 3), "ci90": wilson(k, n),
         "mean_detected_share": round(float(g.detected_share.mean()), 3), "mean_target_share_of_diagnosed": round(float(g.target_share.mean()), 3),
         "mean_baseline_target_share": round(float(g.baseline_target_share.mean()), 3), "mean_label_distribution": {a: round(b, 3) for a, b in sorted(lab.items(), key=lambda x: -x[1])},
         "majority_counts": g.majority.value_counts().to_dict()}
    if "recovered_lenient" in g and g.recovered_lenient.notna().any() and g.target.iloc[0] == "sensor_artefact":
        kl = int(g.recovered_lenient.fillna(False).sum()); s.update({"recovered_lenient_artefact_or_unknown": kl, "lenient_rate": round(kl / n, 3), "lenient_ci90": wilson(kl, n)})
    if "spurious_sensor_hours" in g and g.spurious_sensor_hours.notna().any(): s["mean_spurious_sensor_hours"] = round(float(g.spurious_sensor_hours.mean()), 1)
    if "cpf_top_sector_matches" in g and g.cpf_top_sector_matches.notna().any(): s["cpf_top_sector_matches_rate"] = round(float(g.cpf_top_sector_matches.dropna().mean()), 3)
    summ[typ] = s
R = {"rules_version": VER, "seed": SEED + SOFF, "replicates_per_type": NREP, "frozen_coefficients": FIX, "summary": summ,
     "definitions": {"detected_share": "share of injected units that the rules diagnose at all (city: elevated; sensor: excess >= theta_local)",
                     "recovered": "majority primary label over the diagnosed injected units equals the target AND detected_share >= 0.3",
                     "lenient (faults)": "majority is sensor_artefact OR unknown, i.e. the fault is not misattributed to an emission category",
                     "baseline_target_share": "share of the same units carrying the target label in the unmodified slice (chance / pre-existing)"}}
json.dump(R, open(os.path.join(OUT, f"{TAG}_results.json"), "w"), indent=1, default=str)
E.to_csv(os.path.join(OUT, f"{TAG}_events.csv"), index=False)

plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#c3c2b7"})
names = list(summ); v = [summ[n]["recovery_rate"] for n in names]
lo_ = [v[i] - summ[n]["ci90"][0] for i, n in enumerate(names)]; hi_ = [summ[n]["ci90"][1] - v[i] for i, n in enumerate(names)]
fig, ax = plt.subplots(figsize=(9, 4.6)); y = np.arange(len(names))
ax.barh(y, v, color="#2a78d6", height=0.55, edgecolor="white", linewidth=2, label="strict: majority = target")
lv = [summ[n].get("lenient_rate", np.nan) for n in names]
ax.plot(lv, y, "o", color="#eb6834", ms=7, label="lenient (faults): artefact or unknown")
ax.errorbar(v, y, xerr=[lo_, hi_], fmt="none", ecolor="#0b0b0b", capsize=3, lw=1)
ax.set_yticks(y); ax.set_yticklabels([f"{n.replace('_', ' ')} -> {summ[n]['target'].replace('_', ' ')}" for n in names]); ax.invert_yaxis()
ax.set_xlim(0, 1); ax.set_xlabel(f"event recovery rate ({NREP} injections each, 90% Wilson interval)"); ax.legend(frameon=False, loc="lower right")
ax.set_title(f"Synthetic injection recovery, rules v0.2-{VER}, seed {SEED + SOFF}", loc="left", fontsize=9)
fig.tight_layout(); fig.savefig(os.path.join(FIG, f"{TAG}_recovery.png"), dpi=130); plt.close(fig)
print(json.dumps(summ, indent=1, default=str))
