"""E2 — evidence-rule diagnosis on real data, its stability, and agreement with physically expected patterns.
Outputs: e2_results.json, e2_city_hour_labels.csv, e2_sensor_hour_labels.csv.gz, e2_persistent_sensor_labels.csv, figures/e2_*.png
Run: aq-venv/bin/python -W ignore e2_classify.py"""
import json, os
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import s4lib as L

OUT = L.HERE; FIG = os.path.join(OUT, "figures"); SEED = L.CFG["seed"]; rng = np.random.default_rng(SEED + 1)
IST = "Asia/Kolkata"; P0 = L.CFG["params"]
D = L.load()
base = L.diagnose(D)
FIX = base["fixed"]
city, SH, PS = base["city"], base["sensor_hours"], base["persistent"]
R = {"rules_version": P0.get("rules_version"), "seed": SEED, "sha256": L.sha256s(), "frozen_coefficients": FIX, "base": L.label_freq(city, SH)}
CAT_CITY = ["regional_transport", "meteorological_accumulation", "city_scale_unexplained", "network_measurement", "mixed_unknown"]
CAT_SEN = ["neighbourhood_emission", "local_source", "sensor_artefact", "unknown"]

# ---- support frequencies (moderate or strong) per category among elevated city-hours
ce = city[city.elevated & city.dC.notna()]
sup = lambda col: round(float(ce[col].isin(["strong", "moderate"]).mean()), 4)
R["base"]["city_support_moderate_or_strong"] = {"regional_transport": sup("s_regional"), "meteorological_accumulation": sup("s_accumulation"),
    "fire_qualifier": sup("s_fire"), "city_scale_unexplained": sup("s_unexplained"), "measurement_mismatch": sup("s_measurement")}
R["base"]["city_contradicted"] = {"regional": round(float(ce.c_regional.mean()), 4), "accumulation": round(float(ce.c_accumulation.mean()), 4), "fire": round(float(ce.c_fire.mean()), 4)}
R["base"]["city_amplitude_mismatch_share"] = round(float(ce.amplitude_mismatch.mean()), 4)
R["base"]["city_measurement_testable_share"] = round(float(ce.measurement_testable.mean()), 4)
R["base"]["city_elevated_share_of_hours"] = round(float(city.elevated[city.dC.notna()].mean()), 4)
R["base"]["city_mean_explained_fraction"] = {"regional": round(float(ce.f_reg.mean()), 3), "accumulation": round(float(ce.f_acc.mean()), 3), "unexplained": round(float(ce.f_unexpl.mean()), 3)}
R["base"]["sensor_unknown_reasons"] = (lambda u: {"fewer_than_2_neighbours": round(float((u.n_nb < 2).mean()), 3),
                                                  "intermediate_share": round(float(((u.n_nb >= 2) & (u.share >= P0["share_local"]) & (u.share < P0["share_neighbourhood"])).mean()), 3),
                                                  "isolated_single_hour": round(float(u.artefact_evidence.str.contains("isolated").mean()), 3)})(SH[SH.primary == "unknown"])
R["base"]["sensor_artefact_evidence_counts"] = SH.artefact_evidence[SH.artefact_evidence != ""].str.split("|").explode().value_counts().to_dict()
R["base"]["persistent_labels"] = PS.label.value_counts().to_dict()
# sensor-hours with a defined episodic excess (denominator for the diagnosed rate)
o_int = L.diagnose(D, fixed=FIX, return_internal=True); ne = int(np.isfinite(o_int["e"].values).sum())
R["base"]["sensor_hours_with_excess_defined"] = ne; R["base"]["sensor_diagnosed_rate"] = round(len(SH) / ne, 4)
# sensor-day episodes: a sensor-day's label = most frequent primary among its diagnosed hours
SH["day"] = SH.hour_utc.dt.tz_convert(IST).dt.date
ep = SH.groupby(["sensor_id", "day"]).primary.agg(lambda x: x.value_counts().index[0])
R["base"]["sensor_day_episodes"] = {"n": int(len(ep)), "share": {k: round(float(v), 4) for k, v in ep.value_counts(normalize=True).items()}}

# ---- bootstrap by day
cdays = np.array(ce.index.tz_convert(IST).date); sdays = np.array(SH.day)
ud = np.unique(np.concatenate([cdays, sdays]))
bc, bsn = [], []
cg = {d: ce.primary.values[cdays == d] for d in ud}; sg = {d: SH.primary.values[sdays == d] for d in ud}
for _ in range(L.CFG["sensitivity"]["bootstrap_days_reps"]):
    pick = rng.choice(ud, len(ud))
    a = np.concatenate([cg[d] for d in pick]); b = np.concatenate([sg[d] for d in pick])
    bc.append({k: np.mean(a == k) for k in CAT_CITY}); bsn.append({k: np.mean(b == k) for k in CAT_SEN})
bc, bsn = pd.DataFrame(bc), pd.DataFrame(bsn)
R["bootstrap_by_day"] = {"city_primary_ci90": {k: [round(float(bc[k].quantile(0.05)), 4), round(float(bc[k].quantile(0.95)), 4)] for k in CAT_CITY},
                         "sensor_primary_ci90": {k: [round(float(bsn[k].quantile(0.05)), 4), round(float(bsn[k].quantile(0.95)), 4)] for k in CAT_SEN},
                         "days": int(len(ud))}


def kappa(a, b):
    a, b = np.asarray(a), np.asarray(b); cats = np.union1d(a, b); po = np.mean(a == b)
    pe = sum(np.mean(a == c) * np.mean(b == c) for c in cats); return round(float((po - pe) / (1 - pe)) if pe < 1 else 1.0, 3)


def compare(o, label):
    c2, s2 = o["city"], o["sensor_hours"]
    m = city.elevated & c2.elevated & city.primary.notna() & c2.primary.notna()
    a, b = city.primary[m], c2.primary[m]
    dmaj = lambda c: c[c.elevated & c.primary.notna()].groupby(c[c.elevated & c.primary.notna()].index.tz_convert(IST).date).primary.agg(lambda x: x.value_counts().index[0])
    d1, d2 = dmaj(city), dmaj(c2); dix = d1.index.intersection(d2.index)
    k1 = SH.set_index(["t", "j"]).primary; k2 = s2.set_index(["t", "j"]).primary; ix = k1.index.intersection(k2.index)
    res = {"variant": label, **L.label_freq(c2, s2),
           "city_common_elevated_hours": int(m.sum()), "city_agreement": round(float((a == b).mean()), 4) if m.sum() else None, "city_kappa": kappa(a, b) if m.sum() else None,
           "city_elevated_jaccard": round(float((city.elevated & c2.elevated).sum() / max(1, (city.elevated | c2.elevated).sum())), 4),
           "city_day_majority_agreement": round(float((d1[dix] == d2[dix]).mean()), 4) if len(dix) else None, "city_day_kappa": kappa(d1[dix], d2[dix]) if len(dix) else None,
           "sensor_common_hours": int(len(ix)), "sensor_agreement": round(float((k1[ix] == k2[ix]).mean()), 4) if len(ix) else None,
           "sensor_kappa": kappa(k1[ix], k2[ix]) if len(ix) else None,
           "sensor_diagnosed_jaccard": round(float(len(ix) / max(1, len(k1.index.union(k2.index)))), 4)}
    return res


SENS = []
SENS.append(compare(L.diagnose(D, {"rules_version": "a"}, fixed=FIX), "rules v0.2-a (pre-injection design)"))
for bv, bc_ in ((0.5, 0.7), (1.0, 1.5)):
    SENS.append(compare(L.diagnose(D, {"beta_vent_hi": bv, "beta_cams_hi": bc_}, fixed=FIX), f"upper elasticities vent {bv} / cams {bc_}"))
TH = ["theta_elevated", "theta_regional", "theta_ventilation", "theta_unexplained", "theta_measurement", "theta_local"]
for sc in L.CFG["sensitivity"]["threshold_scale"]:
    SENS.append(compare(L.diagnose(D, {k: P0[k] * sc for k in TH}, fixed=FIX), f"all thresholds x{sc}"))
    for k in TH:
        SENS.append(compare(L.diagnose(D, {k: P0[k] * sc}, fixed=FIX), f"{k} x{sc}"))
for kmv in (2.0, 4.0):
    SENS.append(compare(L.diagnose(D, {"neighbour_km": kmv}, fixed=FIX), f"neighbour radius {kmv} km"))
Das = L.copy_data(D); Das["Y"] = D["Y"].copy(); Das["Y"].loc[D["Y"].index >= pd.Timestamp("2026-10-01", tz="UTC")] = np.nan
FIX_AS = L.diagnose(Das)["fixed"]; R["coefficients_fit_aug_sep_only"] = FIX_AS
SENS.append(compare(L.diagnose(D, fixed=FIX_AS), "coefficients fitted on Aug-Sep only"))
SENS.append(compare(L.diagnose(D, {"baseline_days": 7}, fixed=FIX), "baseline 7 days"))
SENS.append(compare(L.diagnose(D, {"baseline_days": 28, "persist_window_h": 672}, fixed=FIX), "baseline 28 days"))
for w in L.CFG["sensitivity"]["wind_variants"]:
    SENS.append(compare(L.diagnose(D, wind=w, fixed=FIX), f"wind: {w}"))
# alignment: (a) CPCB compared at lag 0 instead of t+1; (b) all context (CAMS/ERA5/wind/FIRMS) shifted +-1 h vs sensors
D0 = L.copy_data(D); D0["CP"] = D["CP"].shift(1)
SENS.append(compare(L.diagnose(D0, fixed=FIX), "CPCB alignment lag 0 (instead of t+1)"))
for k in L.CFG["sensitivity"]["alignment_shift_h"]:
    Dk = L.copy_data(D); Dk["ctx"] = D["ctx"].shift(k); Dk["WD_s"] = D["WD_s"].shift(k); Dk["WS_s"] = D["WS_s"].shift(k)
    SENS.append(compare(L.diagnose(Dk, fixed=FIX), f"context shifted {k:+d} h vs sensors"))
    Dk2 = L.copy_data(D); Dk2["CP"] = D["CP"].shift(k)
    SENS.append(compare(L.diagnose(Dk2, fixed=FIX), f"CPCB shifted a further {k:+d} h"))
R["sensitivity"] = SENS

# ---- split-network internal consistency (city level): Airveda-only vs Aurassure-only diagnosis
def subset(net):
    Dn = L.copy_data(D); keep = D["meta"].index[D["meta"].network == net]
    for k in ("Y", "PM10", "RH", "SUS", "WD_s", "WS_s"): Dn[k] = D[k][keep]
    Dn["meta"] = D["meta"].loc[keep]; return Dn
oa, ob = L.diagnose(subset("airveda"), fixed=FIX)["city"], L.diagnose(subset("aurassure"), fixed=FIX)["city"]
m = oa.elevated & ob.elevated
R["split_network_city"] = {"hours_elevated_airveda": int(oa.elevated.sum()), "hours_elevated_aurassure": int(ob.elevated.sum()), "both": int(m.sum()),
                           "elevated_jaccard": round(float(m.sum() / max(1, (oa.elevated | ob.elevated).sum())), 3),
                           "primary_agreement": round(float((oa.primary[m] == ob.primary[m]).mean()), 3), "kappa": kappa(oa.primary[m], ob.primary[m]),
                           "note": "network_measurement cannot be assigned from vendor disagreement in a single-network run, only from CPCB."}
# ---- CPCB as the city signal (Oct 7 - Nov 30)
oc = L.diagnose(D, {"city_signal": "cpcb"}, fixed=FIX)["city"]
m = city.elevated & oc.elevated
R["cpcb_signal_city"] = {"hours_elevated_lowcost_in_cpcb_period": int((city.elevated & oc.dC.notna()).sum()), "hours_elevated_cpcb": int(oc.elevated.sum()), "both": int(m.sum()),
                         "primary_agreement": round(float((city.primary[m] == oc.primary[m]).mean()), 3), "kappa": kappa(city.primary[m], oc.primary[m]),
                         "cpcb_primary_share": oc[oc.elevated].primary.value_counts(normalize=True).round(4).to_dict()}

# ---- physically expected patterns
ci = city.copy(); ci.index = ci.index.tz_convert(IST)
dw = ci.loc["2026-11-08 19:00":"2026-11-09 02:59"]
SHi = SH.copy(); SHi["ist"] = SHi.hour_utc.dt.tz_convert(IST)
dws = SHi[(SHi.ist >= pd.Timestamp("2026-11-08 19:00", tz=IST)) & (SHi.ist < pd.Timestamp("2026-11-09 03:00", tz=IST))]
cpi = D["CP"].copy(); cpi.index = cpi.index.tz_convert(IST)
R["expected_diwali_night"] = {
    "hours": int(len(dw)), "elevated_hours": int(dw.elevated.sum()),
    "dC_lowcost_max": round(float(dw.dC.max()), 2), "dC_cpcb_max": round(float(dw.dCp.max()), 2), "cams_adj_max": round(float(dw.dR_adj.max()), 2),
    "cpcb_peak_ug": round(float(cpi.loc["2026-11-08 19:00":"2026-11-09 02:59"].mean(1).max()), 0),
    "breadth_median": round(float(dw.breadth.median()), 2),
    "primary_by_hour": {str(k.strftime("%d %H:%M")): v for k, v in dw.primary.items()},
    "unexplained_support_hours": int(dw.s_unexplained.isin(["strong", "moderate"]).sum()),
    "amplitude_mismatch_hours": int(dw.amplitude_mismatch.sum()),
    "sensor_hours_diagnosed": int(len(dws)), "sensor_primary_share": dws.primary.value_counts(normalize=True).round(3).to_dict(),
    "expectation": "city-wide (breadth high), not in CAMS, not explained by ventilation alone -> city_scale_unexplained; sensor excesses mostly shared or unknown, few local"}
# crop-fire periods: upwind fire index quartiles
fire = ce.fire_up
hi, lo = fire >= fire.quantile(0.75), fire <= fire.quantile(0.25)
R["expected_crop_fire"] = {
    "elevated_hours_high_fire": int(hi.sum()), "elevated_hours_low_fire": int(lo.sum()),
    "regional_support_high_vs_low_fire": [round(float(ce.s_regional[hi].isin(["strong", "moderate"]).mean()), 3), round(float(ce.s_regional[lo].isin(["strong", "moderate"]).mean()), 3)],
    "fire_qualifier_high_fire": round(float(ce.s_fire[hi].isin(["strong", "moderate"]).mean()), 3),
    "city_elevated_rate_high_vs_low_fire_hours": [round(float(city.elevated[city.fire_up >= fire.quantile(0.75)].mean()), 3), round(float(city.elevated[city.fire_up <= fire.quantile(0.25)].mean()), 3)],
    "background_fraction_high_vs_low_fire": None,
    "expectation": "more regional (and fire-qualified) support during high upwind FRP periods; season confounded with mixing height and Diwali"}
# background fraction (P10/median) in high vs low fire hours
NL = o_int["NL"]; bfr = pd.DataFrame({n: (np.exp(NL[n].B) - 5) / (np.exp(NL[n].L) - 5) for n in L.LC}).mean(1)
R["expected_crop_fire"]["background_fraction_high_vs_low_fire"] = [round(float(bfr[city.fire_up >= fire.quantile(0.75)].median()), 3), round(float(bfr[city.fire_up <= fire.quantile(0.25)].median()), 3)]
# 3 Nov step: network-measurement during 3-8 Nov vs rest of CPCB period
cp_per = ce[ce.dCp.notna()]; ist_d = cp_per.index.tz_convert(IST)
w = (ist_d >= pd.Timestamp("2026-11-03", tz=IST)) & (ist_d < pd.Timestamp("2026-11-09", tz=IST))
R["expected_3nov_step"] = {"elevated_hours_3_8_nov": int(w.sum()), "network_measurement_share_3_8_nov": round(float((cp_per.primary[w] == "network_measurement").mean()), 3),
                           "measurement_support_share_3_8_nov": round(float(cp_per.s_measurement[w].isin(["strong", "moderate"]).mean()), 3),
                           "network_measurement_share_other_cpcb_days": round(float((cp_per.primary[~w] == "network_measurement").mean()), 3),
                           "mean_lowcost_minus_cpcb_anomaly_3_8_nov": round(float((cp_per.dC - cp_per.dCp)[w].mean()), 3),
                           "expectation": "known common low-cost response step on 3 Nov (C6): low-cost anomaly exceeds CPCB anomaly for ~1-2 weeks"}
# season / time of day
mon = ci.index.month
R["expected_season_time"] = {"elevated_rate_by_month": {int(k): round(float(v), 3) for k, v in ci.elevated[ci.dC.notna()].groupby(mon[ci.dC.notna()]).mean().items() if k <= 11},
                             "accumulation_primary_share_night_vs_day": [round(float((ce.primary[(ce.index.tz_convert(IST).hour >= 18) | (ce.index.tz_convert(IST).hour < 7)] == "meteorological_accumulation").mean()), 3),
                                                                         round(float((ce.primary[(ce.index.tz_convert(IST).hour >= 9) & (ce.index.tz_convert(IST).hour < 17)] == "meteorological_accumulation").mean()), 3)]}
# co-location site: the one place where a single-device excess can be checked against twins at the same spot
meta = D["meta"]; colo = meta.index[meta.colocation_group.notna()]
r_int, sibm = o_int["e"], o_int["sib"]
rows = []
for s in colo:
    j = list(D["Y"].columns).index(s); sibs = [D["Y"].columns[k] for k in np.where(sibm[j])[0]]
    x = r_int[s]; hiT = x >= P0["theta_local"]
    sm = r_int[sibs].median(1)
    rows.append({"sensor": s, "network": meta.loc[s, "network"], "hours_excess": int(hiT.sum()),
                 "siblings_share": int((hiT & (sm >= x / 2)).sum()), "siblings_flat": int((hiT & (sm < P0["theta_local"] / 3)).sum())})
CO = pd.DataFrame(rows)
R["colocation_internal_check"] = {"devices": rows, "total_excess_hours": int(CO.hours_excess.sum()),
                                  "share_confirmed_by_twins": round(float(CO.siblings_share.sum() / max(1, CO.hours_excess.sum())), 3),
                                  "share_not_seen_by_twins": round(float(CO.siblings_flat.sum() / max(1, CO.hours_excess.sum())), 3),
                                  "note": "At the 6-device site, an excess not seen by co-located twins cannot be air; this bounds how often single-sensor excesses are measurement artefacts (one site only)."}
# cross-vendor confirmation of neighbourhood labels
nh = SH[SH.primary == "neighbourhood_emission"]
R["base"]["neighbourhood_cross_vendor_share"] = round(float((nh.neighbourhood == 3).mean()), 3)

json.dump(R, open(os.path.join(OUT, "e2_results.json"), "w"), indent=1, default=str)
cols = ["dC", "dC_airveda", "dC_aurassure", "dCp", "dB", "dR", "dR_adj", "dV", "acc", "reg", "unexpl", "breadth", "fire_up", "elevated",
        "s_regional", "s_accumulation", "s_fire", "s_unexplained", "s_measurement", "amplitude_mismatch", "elevation_doubtful", "primary"]
city[cols].round(4).to_csv(os.path.join(OUT, "e2_city_hour_labels.csv"))
SH.drop(columns=["t", "j"]).round(4).to_csv(os.path.join(OUT, "e2_sensor_hour_labels.csv.gz"), index=False)
PS.round(4).to_csv(os.path.join(OUT, "e2_persistent_sensor_labels.csv"))

# ---- figures
C = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#8a8984"]
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#c3c2b7"})
fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
for a, cats, shares, ci_, title in [(ax[0], CAT_CITY, R["base"]["city_primary_share"], R["bootstrap_by_day"]["city_primary_ci90"], f"City: elevated hours (n={R['base']['city_elevated_hours']})"),
                                   (ax[1], CAT_SEN, R["base"]["sensor_primary_share"], R["bootstrap_by_day"]["sensor_primary_ci90"], f"Sensor: diagnosed sensor-hours (n={R['base']['sensor_hours_diagnosed']})")]:
    v = [shares.get(k, 0) for k in cats]; lo_ = [v[i] - ci_[k][0] for i, k in enumerate(cats)]; hi_ = [ci_[k][1] - v[i] for i, k in enumerate(cats)]
    sens = [[s["city_primary_share" if a is ax[0] else "sensor_primary_share"].get(k, 0) for s in SENS] for k in cats]
    y = np.arange(len(cats))
    a.barh(y, v, color=C[0], height=0.55, edgecolor="white", linewidth=2)
    a.errorbar(v, y, xerr=[lo_, hi_], fmt="none", ecolor="#0b0b0b", capsize=3, lw=1)
    for i, sv in enumerate(sens): a.plot([min(sv), max(sv)], [i + 0.38, i + 0.38], color=C[1], lw=2)
    a.set_yticks(y); a.set_yticklabels([k.replace("_", " ") for k in cats]); a.invert_yaxis(); a.set_xlabel("share of diagnosed units"); a.set_title(title, loc="left", fontsize=9)
fig.text(0.01, 0.01, "Bar = base rules; black = 90% day-bootstrap interval; orange = range across all sensitivity variants (thresholds, radius, baseline, wind, alignment).", fontsize=8, color="#52514e")
fig.tight_layout(rect=(0, 0.05, 1, 1)); fig.savefig(os.path.join(FIG, "e2_category_shares.png"), dpi=130); plt.close(fig)

dwin = ci.loc["2026-11-08 12:00":"2026-11-09 12:00"]
fig, ax = plt.subplots(figsize=(9, 3.4))
ax.plot(dwin.index, dwin.dC, color=C[0], lw=2, label="low-cost city anomaly"); ax.plot(dwin.index, dwin.dCp, color=C[1], lw=2, label="CPCB anomaly (t+1)")
ax.plot(dwin.index, dwin.dR_adj, color=C[2], lw=2, label="CAMS anomaly (vent.-adj.)"); ax.plot(dwin.index, -dwin.dV, color=C[3], lw=2, label="minus ventilation anomaly")
for t, p in dwin.primary.items():
    if isinstance(p, str): ax.text(t, -1.25, {"city_scale_unexplained": "U", "meteorological_accumulation": "A", "regional_transport": "R", "network_measurement": "M", "mixed_unknown": "?"}[p], ha="center", fontsize=8, color="#52514e")
ax.set_ylim(-1.4, 3); ax.legend(frameon=False, ncol=2, loc="upper left"); ax.set_ylabel("log anomaly")
ax.set_title("Diwali night 8–9 Nov 2026 (IST). Letters: primary city label (U unexplained, A accumulation, R regional, M measurement, ? mixed)", loc="left", fontsize=9)
fig.tight_layout(); fig.savefig(os.path.join(FIG, "e2_diwali_night.png"), dpi=130); plt.close(fig)
print(json.dumps({k: v for k, v in R.items() if k not in ("sha256", "sensitivity")}, indent=1, default=str))
print(pd.DataFrame(SENS)[["variant", "city_elevated_hours", "city_agreement", "city_kappa", "city_day_majority_agreement", "city_day_kappa", "sensor_hours_diagnosed", "sensor_agreement", "sensor_kappa"]].to_string())
