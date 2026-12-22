"""E1 — simple physical / statistical diagnostics (no classification yet).
 1 regional/local decomposition: CPCB vs CAMS; low-cost background (P10) vs median; which part tracks CAMS
 2 ventilation normalisation: elasticity of city anomaly to ventilation (PBLH x wind) anomaly
 3 wind-sector conditional probability (city and per sensor), interpolated iDSS wind
 4 upwind-downwind sensor pairs + along-wind gradient
 5 fire ring x lag association
 6 diurnal / weekday structure
 7 spatial residual persistence (autocorrelation, rank stability)
 8 vendor / reference consistency of the city anomaly
Run: aq-venv/bin/python -W ignore e1_physical_diagnostics.py"""
import json, hashlib, os
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import s4lib as L

OUT = L.HERE; FIG = os.path.join(OUT, "figures"); SEED = L.CFG["seed"]; rng = np.random.default_rng(SEED)
D = L.load(); P = L.CFG["params"]
o = L.diagnose(D, return_internal=True)
city, r, e = o["city"], o["r"], o["e"]
ctx = D["ctx"]; meta = D["meta"]; Y = D["Y"]
IST = "Asia/Kolkata"
R = {"question": "Which simple physical signatures separate regional, accumulation, neighbourhood, local and measurement effects in Kanpur Aug-Nov 2026?",
     "seed": SEED, "sha256": L.sha256s(), "sensors": {k: int(v) for k, v in meta.network.value_counts().items()}, "hours": int(len(Y))}


def day_boot(fn, days, n=500):
    u = np.unique(days); vals = []
    for _ in range(n):
        pick = rng.choice(u, len(u)); vals.append(fn(np.concatenate([np.where(days == d)[0] for d in pick])))
    vals = np.array(vals, float); return [round(float(np.nanpercentile(vals, 5)), 3), round(float(np.nanpercentile(vals, 95)), 3)]


# ---------------- 1 regional/local decomposition
d = pd.DataFrame({"cpcb": D["CP"].mean(1).where(D["CP"].notna().sum(1) >= 2), "cams": ctx.reg_cams_pm25})
dd = d.tz_convert(IST).resample("D").mean().dropna()
NL = o["NL"]
bf = {n: (np.exp(NL[n].B) - P["offset_ug"]) / (np.exp(NL[n].L) - P["offset_ug"]) for n in L.LC}
bfr = pd.DataFrame(bf).tz_convert(IST)
daily = pd.DataFrame({"dB": o["city"].dB, "dC": o["city"].dC, "dR": o["city"].dR, "incr": (o["dL"] - o["dB"]).mean(1)}).tz_convert(IST).resample("D").mean().dropna()
R["1_decomposition"] = {
    "cpcb_over_cams_daily": {"days": int(len(dd)), "median_ratio": round(float((dd.cpcb / dd.cams).median()), 2),
                             "iqr": [round(float((dd.cpcb / dd.cams).quantile(q)), 2) for q in (0.25, 0.75)], "r_log": round(float(np.corrcoef(np.log(dd.cpcb), np.log(dd.cams))[0, 1]), 3)},
    "background_fraction_P10_over_median": {n: {m: round(float(bfr[n][bfr.index.month == m].median()), 3) for m in (8, 9, 10, 11)} for n in L.LC},
    "background_fraction_by_ist_hour": {n: {int(h): round(float(v), 3) for h, v in bfr[n].groupby(bfr.index.hour).median().items()} for n in L.LC},
    "daily_anomaly_corr_with_cams": {"background_dB": round(float(daily[["dB", "dR"]].corr().iloc[0, 1]), 3), "city_dC": round(float(daily[["dC", "dR"]].corr().iloc[0, 1]), 3),
                                     "urban_increment": round(float(daily[["incr", "dR"]].corr().iloc[0, 1]), 3), "days": int(len(daily))},
    "note": "Background fraction is gain-free within a network (P10/median). CAMS (~40 km) contains Kanpur's own emissions at coarse resolution, so 'tracks CAMS' means 'regional-scale', not 'imported'."}

# ---------------- 2 ventilation normalisation
c = city.dropna(subset=["dC", "dV", "dR"]); days = c.index.tz_convert(IST).date
def slope(ix): x = c.dV.values[ix]; y = c.dC.values[ix]; return np.polyfit(x, y, 1)[0]
allix = np.arange(len(c))
mon = {}
for m in (8, 9, 10, 11):
    ix = np.where(c.index.month == m)[0]; mon[m] = round(float(slope(ix)), 3)
R["2_ventilation"] = {"elasticity_dC_on_dV_hourly": round(float(slope(allix)), 3), "ci90_dayboot": day_boot(slope, np.array(days)), "by_month": mon,
                      "frozen_coefficients": o["fixed"], "r_dC_dV": round(float(np.corrcoef(c.dC, c.dV)[0, 1]), 3),
                      "box_model_expectation": -1.0,
                      "note": "anomalies vs trailing 14-day same-hour medians; ventilation = ERA5 PBLH x iDSS-interpolated wind speed (floor 0.5 m/s). The snapshot's atm_ventilation_proxy equals PBLH exactly, so it was not used."}

# ---------------- 3 wind-sector conditional probability
ws = ctx.atm_wind_speed_ms; wd = ctx.atm_wind_from_deg
sec = pd.Series(L.sector_of(wd.values), index=ctx.index).where(ws >= P["cpf_min_ws"])
ce = city.dC; q75 = ce.quantile(0.75)
cpf_city = {L.SECTORS[int(s)]: {"cpf": round(float((ce[sec == s] >= q75).mean()), 3), "n": int(((sec == s) & ce.notna()).sum())} for s in range(8) if (sec == s).sum() >= 30}
cpfS = o["cpf"]; rng_s = (cpfS.max(1) - cpfS.min(1)).dropna()
R["3_wind_sector"] = {"wind_coverage": round(float(wd.notna().mean()), 3), "calm_share_lt_1ms": round(float((ws < 1).mean()), 3),
                      "city_anomaly_cpf_top_quartile": cpf_city,
                      "sensor_cpf_ratio_range": {"median": round(float(rng_s.median()), 2), "p90": round(float(rng_s.quantile(0.9)), 2), "n_sensors": int(len(rng_s))},
                      "sensors_with_a_sector_ratio_ge_1.5": int((cpfS.max(1) >= 1.5).sum()),
                      "limitation": "One interpolated wind per hour for the whole city (per-sensor assigned winds differ from it by a median 7-10 deg); "
                                    "no measured wind at sensors; sector of a source within a few hundred metres is not resolvable."}
# null for sensor CPF ranges: shuffle wind by whole days (keeps diurnal structure)
dayidx = np.array(ctx.index.tz_convert(IST).date); ud = np.unique(dayidx)
null_rng = []
E = e.values
for b in range(20):
    perm = dict(zip(ud, rng.permutation(ud))); src = pd.Series(np.arange(len(ctx)), index=ctx.index)
    sh = []
    for dd_ in ud:
        a = np.where(dayidx == dd_)[0]; bidx = np.where(dayidx == perm[dd_])[0]; k = min(len(a), len(bidx)); sh.append((a[:k], bidx[:k]))
    S2 = np.full(len(ctx), np.nan)
    for a, bidx in sh: S2[a] = sec.values[bidx]
    rr_ = []
    for j in range(E.shape[1]):
        y = E[:, j]; m = np.isfinite(y)
        if m.sum() < 200: continue
        qq = np.nanquantile(y, 0.75); vals = []
        for s_ in range(8):
            mm = m & (S2 == s_)
            if mm.sum() >= 30: vals.append(np.mean(y[mm] >= qq) / 0.25)
        if len(vals) >= 4: rr_.append(max(vals) - min(vals))
    null_rng.append(np.median(rr_))
R["3_wind_sector"]["sensor_cpf_range_null_day_shuffled_median"] = [round(float(np.percentile(null_rng, 5)), 2), round(float(np.percentile(null_rng, 95)), 2)]

# ---------------- 4 upwind-downwind pairs + along-wind gradient
rc = r - r.median()                       # remove each sensor's static offset (gain), keep time-varying structure
lat, lon = meta.lat.values, meta.lon.values; Dk = o["Dkm"]
pairs = []
for i in range(len(lat)):
    for j in range(i + 1, len(lat)):
        if 2 <= Dk[i, j] <= 10:
            b = L.bearing_deg(lat[i], lon[i], lat[j], lon[j])          # direction from i to j
            # wind FROM direction b+180 blows from i towards j  -> i upwind
            ang_i_up = np.abs(((wd.values - (b + 180)) + 180) % 360 - 180) <= 30
            ang_j_up = np.abs(((wd.values - b) + 180) % 360 - 180) <= 30
            okw = ws.values >= 1
            dif = rc.iloc[:, j].values - rc.iloc[:, i].values         # j minus i
            a1 = dif[ang_i_up & okw]; a2 = dif[ang_j_up & okw]
            a1, a2 = a1[np.isfinite(a1)], a2[np.isfinite(a2)]
            if len(a1) >= 30 and len(a2) >= 30:
                pairs.append({"i": Y.columns[i], "j": Y.columns[j], "km": float(Dk[i, j]), "downwind_minus_upwind": float((np.median(a1) - np.median(a2)) / 2), "n1": len(a1), "n2": len(a2),
                              "same_vendor": meta.network.iloc[i] == meta.network.iloc[j]})
PR = pd.DataFrame(pairs)
bs = [np.median(PR.downwind_minus_upwind.values[rng.integers(0, len(PR), len(PR))]) for _ in range(1000)]
# along-wind gradient per hour: slope of rc on along-wind coordinate (km, positive downwind)
x0, y0 = (lon - lon.mean()) * 111.32 * np.cos(np.radians(lat.mean())), (lat - lat.mean()) * 110.57
gr = []
for t in range(len(ctx)):
    if not (ws.values[t] >= 1) or not np.isfinite(wd.values[t]): continue
    th = np.radians(wd.values[t] + 180)                          # direction the wind blows TOWARDS
    s_ = x0 * np.sin(th) + y0 * np.cos(th); v = rc.values[t]; m = np.isfinite(v)
    if m.sum() >= 20: gr.append((ctx.index[t], np.polyfit(s_[m], v[m], 1)[0], ws.values[t]))
GR = pd.DataFrame(gr, columns=["t", "slope_per_km", "ws"]).set_index("t")
gdays = np.array(GR.index.tz_convert(IST).date)
R["4_upwind_downwind"] = {"pairs_2_10km": int(len(PR)), "median_downwind_minus_upwind_log": round(float(PR.downwind_minus_upwind.median()), 4),
                          "ci90_pair_boot": [round(float(np.percentile(bs, 5)), 4), round(float(np.percentile(bs, 95)), 4)],
                          "share_pairs_positive": round(float((PR.downwind_minus_upwind > 0).mean()), 3),
                          "corr_with_distance": round(float(np.corrcoef(PR.km, PR.downwind_minus_upwind)[0, 1]), 3),
                          "along_wind_gradient_median_log_per_km": round(float(GR.slope_per_km.median()), 4),
                          "along_wind_gradient_ci90_dayboot": day_boot(lambda ix: np.median(GR.slope_per_km.values[ix]), gdays),
                          "gradient_by_wind_speed": {str(k): round(float(v), 4) for k, v in GR.groupby(pd.cut(GR.ws, [1, 1.5, 2.5, 10]), observed=True).slope_per_km.median().items()},
                          "note": "Residuals are vs the network median with each sensor's period median removed. Pair differences are halved (i-up minus j-up). Wind is interpolated, so a wrong direction dilutes the contrast towards zero."}

# ---------------- 5 fire ring x lag
fc = {f"{rg}|{lg}": ctx[f"emi_fire_frp_{rg}_{lg}"] for rg in L.RINGS for lg in L.LAGS}
F = pd.DataFrame(fc).tz_convert(IST).resample("D").mean()
Fa = np.log1p(F) - np.log1p(F).rolling(14, min_periods=5).median().shift(1)      # anomaly vs trailing 14 days
dd2 = pd.DataFrame({"dC": city.dC, "dR": city.dR, "dV": city.dV}).tz_convert(IST).resample("D").mean()
J = dd2.join(Fa).dropna(subset=["dC", "dR", "dV"])
fr = {}
for k in fc:
    z = J[["dC", "dR", "dV", k]].dropna()
    if len(z) < 30 or z[k].std() == 0: continue
    def pc(ix, col):
        zz = z.iloc[ix]; resid = lambda a: a - np.polyval(np.polyfit(zz.dV, a, 1), zz.dV)
        return np.corrcoef(resid(zz[col]), resid(zz[k]))[0, 1]
    zd = np.arange(len(z))
    fr[k] = {"n_days": int(len(z)), "pcorr_city_given_vent": round(float(pc(zd, "dC")), 3), "ci90": day_boot(lambda ix: pc(ix, "dC"), zd, 300),
             "pcorr_cams_given_vent": round(float(pc(zd, "dR")), 3)}
R["5_fire_ring_lag"] = {"daily_partial_corr": fr, "note": "FRP anomaly (log1p, vs trailing 14 d) vs city / CAMS anomaly, partialled on ventilation anomaly. Fire season coincides with falling mixing height, Diwali and the 3 Nov low-cost step: association only."}

# ---------------- 6 diurnal / weekday
incr = (o["dL"] - o["dB"]).mean(1)                    # urban increment anomaly (median - P10)
lev = pd.DataFrame({n: NL[n].L - NL[n].B for n in L.LC}).mean(1).tz_convert(IST)     # urban increment level (log median/P10)
cityL = pd.DataFrame({n: NL[n].L for n in L.LC}).mean(1).tz_convert(IST)
cams = np.log(ctx.reg_cams_pm25).tz_convert(IST)
ratio = (cityL - cams)
dow = lev.index.dayofweek
diwali = (lev.index >= pd.Timestamp("2026-11-06", tz=IST)) & (lev.index < pd.Timestamp("2026-11-11", tz=IST))
def wkd(series):
    s = series[~diwali].dropna(); dy = np.array(s.index.date)
    f = lambda ix: np.nanmedian(s.values[ix][s.index.dayofweek[ix] < 6]) - np.nanmedian(s.values[ix][s.index.dayofweek[ix] == 6])
    return {"weekday_minus_sunday": round(float(f(np.arange(len(s)))), 4), "ci90_dayboot": day_boot(f, dy, 300)}
eI = e.copy(); eI.index = eI.index.tz_convert(IST)
hp = eI.groupby(eI.index.hour).median()
rush = (hp.loc[[8, 9, 10, 19, 20, 21, 22]].mean() - hp.loc[[2, 3, 4, 13, 14, 15]].mean()).dropna()
R["6_diurnal_weekday"] = {"urban_increment_log_by_ist_hour": {int(h): round(float(v), 3) for h, v in lev.groupby(lev.index.hour).median().items()},
                          "city_over_cams_log_by_ist_hour": {int(h): round(float(v), 3) for h, v in ratio.groupby(ratio.index.hour).median().items()},
                          "urban_increment_weekday_vs_sunday": wkd(lev), "city_over_cams_weekday_vs_sunday": wkd(ratio),
                          "sensor_rush_signature_of_excess": {"median": round(float(rush.median()), 3), "share_gt_0.05": round(float((rush > 0.05).mean()), 3), "n": int(len(rush))},
                          "note": "Diwali window 6-10 Nov IST excluded from weekday tests; 17 Sundays only."}

# ---------------- 7 residual persistence
def acf(X, lag):
    a = X.values; b = X.shift(lag).values; out = []
    for j in range(a.shape[1]):
        m = np.isfinite(a[:, j]) & np.isfinite(b[:, j])
        if m.sum() > 200: out.append(np.corrcoef(a[m, j], b[m, j])[0, 1])
    return round(float(np.median(out)), 3)
wk = r.tz_convert(IST).resample("W").median()
rk = [wk.iloc[i].rank().corr(wk.iloc[i + 1].rank()) for i in range(len(wk) - 1)]
R["7_persistence"] = {"acf_residual_r": {f"lag_{l}h": acf(r, l) for l in (1, 3, 24, 168)}, "acf_episodic_e": {f"lag_{l}h": acf(e, l) for l in (1, 3, 24, 168)},
                      "weekly_rank_spearman_median": round(float(np.nanmedian(rk)), 3), "weekly_rank_spearman_range": [round(float(np.nanmin(rk)), 3), round(float(np.nanmax(rk)), 3)],
                      "persistent_offset_abs_median": round(float(o["persistent"].offset_log.abs().median()), 3),
                      "persistent_labels": o["persistent"].label.value_counts().to_dict(),
                      "note": "r = log sensor - log network median; e = r minus its trailing 14-day median. High weekly rank stability means most spatial contrast is persistent: local source or calibration, not separable without co-location."}

# ---------------- 8 vendor / reference consistency
cc = city[["dC_airveda", "dC_aurassure", "dCp"]]
R["8_consistency"] = {"corr_hourly_anomaly": {"airveda_vs_aurassure": round(float(cc.dC_airveda.corr(cc.dC_aurassure)), 3),
                                              "airveda_vs_cpcb": round(float(cc.dC_airveda.corr(cc.dCp)), 3), "aurassure_vs_cpcb": round(float(cc.dC_aurassure.corr(cc.dCp)), 3)},
                      "n_hours_all_three": int(cc.dropna().shape[0])}
json.dump(R, open(os.path.join(OUT, "e1_results.json"), "w"), indent=1, default=str)
PR.to_csv(os.path.join(OUT, "e1_upwind_downwind_pairs.csv"), index=False)

# ---------------- figures
C1, C2, C3, C4, MUT = "#2a78d6", "#eb6834", "#1baf7a", "#6250d6", "#8a8984"
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#c3c2b7", "axes.grid": True, "grid.color": "#ecebe8", "grid.linewidth": 0.6})
dl = pd.DataFrame({"city": city.dC, "cpcb": city.dCp, "cams_adj": city.dR_adj, "vent": city.dV, "fire": ctx.emi_fire_index_upwind}).tz_convert(IST).resample("D").mean()
fig, ax = plt.subplots(3, 1, figsize=(10, 7), sharex=True)
ax[0].plot(dl.index, dl.city, color=C1, lw=2, label="low-cost city anomaly"); ax[0].plot(dl.index, dl.cpcb, color=C2, lw=2, label="CPCB anomaly")
ax[0].plot(dl.index, dl.cams_adj, color=C3, lw=2, label="CAMS anomaly (ventilation-adjusted)"); ax[0].set_ylabel("log anomaly vs\ntrailing 14 d"); ax[0].legend(frameon=False, ncol=3, loc="upper left")
ax[1].plot(dl.index, dl.vent, color=C4, lw=2); ax[1].set_ylabel("ventilation anomaly\n(log PBLH x wind)")
ax[2].plot(dl.index, dl.fire, color=C2, lw=2); ax[2].set_ylabel("FIRMS upwind\nfire index")
for a in ax:
    a.axvline(pd.Timestamp("2026-11-08", tz=IST), color=MUT, ls="--", lw=1); a.axvline(pd.Timestamp("2026-11-03", tz=IST), color=MUT, ls=":", lw=1)
ax[0].text(pd.Timestamp("2026-11-08 12:00", tz=IST), ax[0].get_ylim()[1] * 0.85, "Diwali", color=MUT); ax[0].text(pd.Timestamp("2026-10-27", tz=IST), ax[0].get_ylim()[1] * 0.85, "3 Nov step", color=MUT)
fig.suptitle("Daily evidence series, Kanpur Aug–Nov 2026", x=0.01, ha="left"); fig.tight_layout(); fig.savefig(os.path.join(FIG, "e1_daily_evidence.png"), dpi=130); plt.close(fig)

fig = plt.figure(figsize=(10, 3.6))
for k, (title, vals) in enumerate([("City anomaly: P(top quartile | sector)", {s: v["cpf"] for s, v in cpf_city.items()})] +
                                  [(f"Sensor {s[-8:]}: CPF ratio", cpfS.loc[s].to_dict()) for s in cpfS.max(1).sort_values(ascending=False).index[:2]]):
    a = fig.add_subplot(1, 3, k + 1, projection="polar"); a.set_theta_zero_location("N"); a.set_theta_direction(-1)
    th_ = [np.radians(45 * L.SECTORS.index(s)) for s in vals]; a.bar(th_, [np.nan_to_num(v) for v in vals.values()], width=np.radians(40), color=C1, edgecolor="white", linewidth=2)
    a.set_title(title, fontsize=9); a.set_xticks(np.radians(np.arange(0, 360, 45))); a.set_xticklabels(L.SECTORS)
fig.text(0.01, 0.01, "Wind = iDSS interpolation (assigned, not measured); wind FROM sector; hours with wind >= 1 m/s.", fontsize=8, color=MUT)
fig.tight_layout(); fig.savefig(os.path.join(FIG, "e1_wind_cpf.png"), dpi=130); plt.close(fig)
print(json.dumps({k: v for k, v in R.items() if k not in ("sha256",)}, indent=1, default=str)[:9000])
