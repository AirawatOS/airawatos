"""C7 — Preliminary pollution diagnosis framework (Gate 4). Evidence → ranked hypotheses, never source percentages.
Separates CONDITIONS that change concentrations (accumulation: low mixing height, calm wind) from SOURCES (transported
regional pollution, crop/biomass fire smoke, traffic, other local sources) and from SENSOR ARTEFACTS.
Available evidence for Kanpur: CAMS regional PM2.5, ERA5 mixing height, iDSS area wind, FIRMS upwind fire index, OSM roads
(roads only — no land use, industry, construction or traffic data exist for Kanpur in the registry), low-cost sensors.
Analyses:
  A. City level (daily): how much of the day-to-day variation is associated with each evidence group (standardised
     log-linear coefficients + drop-one ΔR²; association, not apportionment).
  B. Sensor level: each sensor's persistent local excess (calibrated / city median) vs major-road length nearby; diurnal
     shape of the local excess (rush-hour signature) vs road density; wind-sector dependence (direction to a local source).
  C. Event diagnosis for one day: ranked hypotheses for the highest local-excess sensors, with supporting and
     contradicting evidence, uncertainty, and an explicit 'unknown'."""
import gzip, hashlib, json
import numpy as np, pandas as pd

SNAP = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v2-post-recovery-20261220"; OUT = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/gate4/c7_diagnosis"
SEED = 3; rng = np.random.default_rng(SEED)
G2 = pd.read_parquet(f"{SNAP}/G2_sensor_hour.parquet"); S = pd.read_parquet(f"{SNAP}/sensors.parquet").set_index("sensor_id")
LC = ["airveda", "aurassure"]


def km(lat1, lon1, lat2, lon2):
    p = np.pi / 180; a = 0.5 - np.cos((lat2 - lat1) * p) / 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * (1 - np.cos((lon2 - lon1) * p)) / 2
    return 12742 * np.arcsin(np.sqrt(a))


# ---- roads ----
MAJOR = {"motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}
segs = []
for l in gzip.open(f"{OUT}/kmc_osm_feature.jsonl.gz", "rt"):
    if not l.startswith("{"): continue
    try: o = json.loads(l.replace("\\\\", "\\"))
    except Exception: continue
    c = np.array(o["geometry"]["coordinates"], float)
    if len(c) < 2: continue
    mid = (c[1:] + c[:-1]) / 2; ln = km(c[:-1, 1], c[:-1, 0], c[1:, 1], c[1:, 0])
    segs.append(pd.DataFrame({"lon": mid[:, 0], "lat": mid[:, 1], "km": ln, "major": o.get("feature") in MAJOR}))
R_ = pd.concat(segs)
road = {}
for sid, s in S.iterrows():
    d = km(s.lat, s.lon, R_.lat.values, R_.lon.values)
    road[sid] = {"major_km_500m": float(R_.km.values[(d < 0.5) & R_.major.values].sum()), "major_km_1km": float(R_.km.values[(d < 1.0) & R_.major.values].sum()),
                 "all_km_500m": float(R_.km.values[d < 0.5].sum())}
road = pd.DataFrame(road).T

# ---- calibrated local excess (same daily network gain as C2/C5: pairs within 2 km of CPCB, prior 7 days, anchor
#      ehaej1m3 excluded — independent fault evidence from C6/C8) ----
ok = G2[G2.qa_pm25.eq("ok")].copy(); ref = ok[ok.sen_network.eq("caaqms")].pivot_table(index="hour_utc", columns="sensor_id", values="y_pm25")
NEAR = S[(~S.reference_grade) & (S.nearest_ref_km < 2.0) & S.network.isin(LC)].drop(index=["idss-ehaej1m3"], errors="ignore")
P = []
for sid, r in NEAR.iterrows():
    a = ok[ok.sensor_id == sid].set_index("hour_utc").y_pm25; c = ref.get(r.nearest_ref)
    if c is None: continue
    z = pd.concat([a, c], axis=1, keys=["s", "c"]).dropna(); z["net"] = r.network; P.append(z)
P = pd.concat(P); P["day"] = P.index.floor("D"); P["lr"] = np.log(P.s.clip(1) / P.c.clip(1)); gain = {}
for d in pd.date_range("2026-10-01", "2026-11-30", freq="D", tz="UTC"):
    w = P[(P.day < d) & (P.day >= d - pd.Timedelta(days=7))]
    for n, g in w.groupby("net"):
        if len(g) >= 24: gain[(d, n)] = float(np.exp(g.lr.median()))
L = ok[ok.sen_network.isin(LC) & (ok.hour_utc >= "2026-10-08")].copy(); L["day"] = L.hour_utc.dt.floor("D")
L["g"] = [gain.get((d, n), np.nan) for d, n in zip(L.day, L.sen_network)]; L = L.dropna(subset=["g"]); L["cal"] = L.y_pm25 / L.g
L["city"] = L.groupby("hour_utc").cal.transform("median"); L["lx"] = np.log(L.cal / L.city)       # local excess (log)
L["ist_h"] = L.hour_utc.dt.tz_convert("Asia/Kolkata").dt.hour

# ---- A. city level ----
city = L.groupby("hour_utc").agg(city=("cal", "median")).join(G2.groupby("hour_utc").agg(cams=("reg_cams_pm25", "first"), pblh=("atm_pblh_m", "first"),
        ws=("atm_wind_speed_ms", "first"), wd=("atm_wind_from_deg", "first"), fire=("emi_fire_index_upwind", "first")))
D = city.resample("D").mean().dropna(); D["y"] = np.log(D.city); D["l_cams"] = np.log(D.cams); D["l_pblh"] = np.log(D.pblh.clip(20)); D["l_fire"] = np.log1p(D.fire)
D["westerly"] = ((D.wd > 240) & (D.wd < 330)).astype(float)
GROUPS = {"regional_transport (CAMS)": ["l_cams"], "accumulation (mixing height, wind speed)": ["l_pblh", "ws"], "fire smoke (upwind FRP)": ["l_fire"], "wind direction (westerly)": ["westerly"]}
allc = sum(GROUPS.values(), [])
Z = (D[allc] - D[allc].mean()) / D[allc].std()
def r2(cols):
    X = np.column_stack([np.ones(len(D))] + [Z[c] for c in cols]); b = np.linalg.lstsq(X, D.y, rcond=None)[0]; return 1 - ((D.y - X @ b) ** 2).sum() / ((D.y - D.y.mean()) ** 2).sum(), b
full, bfull = r2(allc)
boot = []
for _ in range(500):
    i = rng.integers(0, len(D), len(D)); X = np.column_stack([np.ones(len(D))] + [Z[c].values[i] for c in allc]); boot.append(np.linalg.lstsq(X, D.y.values[i], rcond=None)[0][1:])
boot = np.array(boot)
A = {"days": int(len(D)), "period": [str(D.index.min().date()), str(D.index.max().date())], "r2_all": round(float(full), 3),
     "standardised_coef(log city PM per 1 sd)": {c: {"coef": round(float(b), 3), "ci90": [round(float(np.percentile(boot[:, k], 5)), 3), round(float(np.percentile(boot[:, k], 95)), 3)]} for k, (c, b) in enumerate(zip(allc, bfull[1:]))},
     "drop_one_delta_r2": {g: round(float(full - r2([c for c in allc if c not in cols])[0]), 3) for g, cols in GROUPS.items()},
     "single_group_r2": {g: round(float(r2(cols)[0]), 3) for g, cols in GROUPS.items()},
     "note": "Associations with day-to-day variation of the calibrated city median. Groups are correlated (fire season = westerly = low mixing height), so ΔR² understates shared effects. NOT source shares."}

# ---- B. sensor level ----
sx = L.groupby("sensor_id").agg(lx=("lx", "median"), n=("lx", "size"), net=("sen_network", "first")).query("n >= 300").join(road)
def rush(g):
    m = g.groupby("ist_h").lx.median(); return float(m.loc[[8, 9, 10, 18, 19, 20, 21]].mean() - m.loc[[1, 2, 3, 4, 13, 14, 15]].mean()) if len(m) == 24 else np.nan
sx["rush_minus_offpeak"] = L.groupby("sensor_id").apply(rush)
def corr(a, b):
    m = np.isfinite(a) & np.isfinite(b); a, b = a[m], b[m]; r = np.corrcoef(a, b)[0, 1]
    bs = [np.corrcoef(a[i], b[i])[0, 1] for i in (rng.integers(0, len(a), len(a)) for _ in range(1000))]
    return {"r": round(float(r), 3), "ci90": [round(float(np.nanpercentile(bs, 5)), 3), round(float(np.nanpercentile(bs, 95)), 3)], "n": int(len(a))}
B = {"sensors": int(len(sx)),
     "persistent_excess_vs_major_road_km_500m": {n: corr(g.lx.values, g.major_km_500m.values) for n, g in sx.groupby("net")},
     "rush_signature_vs_major_road_km_500m": {n: corr(g.rush_minus_offpeak.values, g.major_km_500m.values) for n, g in sx.groupby("net")},
     "caveat": "Persistent excess mixes local pollution with each sensor's residual calibration error (C8: the two cannot be separated from low-cost data alone)."}
# wind-sector dependence of local excess: sensors whose excess depends strongly on wind direction (points to a local source direction)
L["sector"] = (((L.atm_wind_from_deg + 22.5) % 360) // 45).map(dict(enumerate(["N", "NE", "E", "SE", "S", "SW", "W", "NW"])))
ws = L[L.atm_wind_speed_ms > 1.0].groupby(["sensor_id", "sector"]).lx.agg(["median", "size"]).query("size >= 40")["median"].unstack()
sx["wind_sector_range"] = (ws.max(axis=1) - ws.min(axis=1)).reindex(sx.index); sx["max_sector"] = ws.idxmax(axis=1).reindex(sx.index)
B["wind_sector_range_median"] = round(float(sx.wind_sector_range.median()), 3)

# ---- C. event diagnosis on one day ----
DAY = pd.Timestamp("2026-11-07", tz="UTC"); E = L[L.day == DAY]; cday = D.loc[DAY] if DAY in D.index else None
clim = {c: (D[c].median(), D[c].quantile(0.25), D[c].quantile(0.75)) for c in ("l_cams", "l_pblh", "ws", "l_fire")}
q = lambda c, v: "high" if v > clim[c][2] else ("low" if v < clim[c][1] else "typical")
city_ev = {"city_calibrated_median": round(float(np.exp(cday.y)), 1), "cams": round(float(cday.cams), 1), "cams_level": q("l_cams", cday.l_cams),
           "mixing_height_m": round(float(cday.pblh), 0), "mixing_level": q("l_pblh", cday.l_pblh), "wind_ms": round(float(cday.ws), 2),
           "upwind_fire_index": round(float(cday.fire), 1), "fire_level": q("l_fire", cday.l_fire), "westerly": bool(cday.westerly)}
city_hyp = []
city_hyp.append({"hypothesis": "transported regional pollution", "support": [f"CAMS regional {city_ev['cams']} ({city_ev['cams_level']})"] if city_ev["cams_level"] != "low" else [],
                 "against": [] if city_ev["cams_level"] != "low" else ["CAMS regional is low"], "rank_score": {"high": 2, "typical": 1, "low": 0}[city_ev["cams_level"]]})
city_hyp.append({"hypothesis": "crop / biomass fire smoke (upwind)", "support": [f"upwind fire index {city_ev['upwind_fire_index']} ({city_ev['fire_level']})"] + (["westerly flow from the Indo-Gangetic plain"] if city_ev["westerly"] else []),
                 "against": [] if city_ev["fire_level"] != "low" else ["little upwind fire"], "rank_score": {"high": 2, "typical": 1, "low": 0}[city_ev["fire_level"]] + int(city_ev["westerly"])})
city_hyp.append({"condition": "atmospheric accumulation (not a source)", "support": [f"mixing height {city_ev['mixing_height_m']} m ({city_ev['mixing_level']})", f"wind {city_ev['wind_ms']} m/s"],
                 "against": [], "rank_score": {"low": 2, "typical": 1, "high": 0}[city_ev["mixing_level"]]})
city_hyp.append({"hypothesis": "unknown / unobserved sources (industry, waste burning, construction, traffic volume)", "support": ["no data for these sources in Kanpur"], "against": [], "rank_score": 1})
ev = E.groupby("sensor_id").agg(lx=("lx", "mean"), lx_sd=("lx", "std"), n=("lx", "size"), net=("sen_network", "first"), cal=("cal", "mean")).query("n >= 12")
ev = ev.join(sx[["lx", "rush_minus_offpeak", "wind_sector_range", "max_sector"]].rename(columns={"lx": "lx_typical"})).join(road)
ev["anom"] = ev.lx - ev.lx_typical.fillna(0)
top = ev.sort_values("lx", ascending=False).head(6); EV = []
for sid, r in top.iterrows():
    nb = S[(S.index != sid) & S.network.isin(LC)]; dd = km(S.loc[sid, "lat"], S.loc[sid, "lon"], nb.lat.values, nb.lon.values); near = nb.index[dd < 2.0]
    nb_lx = ev.lx.reindex(near).dropna()
    H = []
    H.append({"hypothesis": "sensor artefact / calibration error", "support": ([f"excess is persistent every day (typical {r.lx_typical:+.2f} log) — cannot be told from a gain error without a co-location"] if abs(r.lx_typical or 0) > 0.25 else []) + ([f"{len(nb_lx)} neighbours within 2 km do not share it (their mean {nb_lx.mean():+.2f})"] if len(nb_lx) and nb_lx.mean() < r.lx / 2 else []),
              "against": [f"neighbours within 2 km also elevated (mean {nb_lx.mean():+.2f})"] if len(nb_lx) and nb_lx.mean() >= r.lx / 2 else [], "uncertainty": "high"})
    H.append({"hypothesis": "traffic (nearby major roads)", "support": [f"{r.major_km_500m:.1f} km of major road within 500 m"] if r.major_km_500m >= 1.0 else [],
              "against": ([f"only {r.major_km_500m:.1f} km of major road within 500 m"] if r.major_km_500m < 1.0 else []) + ([f"no rush-hour signature ({r.rush_minus_offpeak:+.2f})"] if pd.notna(r.rush_minus_offpeak) and r.rush_minus_offpeak < 0.05 else []),
              "uncertainty": "high (roads only; no traffic counts)"})
    H.append({"hypothesis": "other local source in one direction (industry, waste burning, construction)", "support": [f"excess depends on wind direction (range {r.wind_sector_range:.2f} log, highest with wind from {r.max_sector})"] if pd.notna(r.wind_sector_range) and r.wind_sector_range > 0.3 else [],
              "against": [] if pd.notna(r.wind_sector_range) and r.wind_sector_range > 0.3 else ["little wind-direction dependence"], "uncertainty": "high (no industry / construction / land-use data)"})
    H.append({"hypothesis": "today-specific local event", "support": [f"today's excess {r.lx:+.2f} vs typical {r.lx_typical:+.2f}"] if r.anom > 0.3 else [], "against": [] if r.anom > 0.3 else ["today's excess is typical for this sensor"], "uncertainty": "medium"})
    H.append({"hypothesis": "unknown", "support": ["always retained"], "against": [], "uncertainty": "—"})
    for h in H: h["evidence_balance"] = len(h["support"]) - len(h["against"])
    H = sorted(H[:-1], key=lambda h: -h["evidence_balance"]) + [H[-1]]
    EV.append({"sensor": sid, "network": r.net, "today_local_excess_log": round(float(r.lx), 2), "typical_local_excess_log": round(float(r.lx_typical), 2) if pd.notna(r.lx_typical) else None,
               "calibrated_mean": round(float(r.cal), 1), "ranked_hypotheses": H})
R = {"question": "What evidence explains high concentrations, city-wide and at particular sensors, and how strong is it?", "seed": SEED,
     "evidence_available": {"regional": "CAMS", "accumulation": "ERA5 PBLH + iDSS area wind", "fire": "FIRMS upwind index", "local": "OSM roads only (36,063 segments)",
                            "missing": ["land use / built-up for Kanpur", "industrial units (UPPCB consents)", "construction permits", "traffic counts", "waste-burning reports", "emission inventory"]},
     "A_city": A, "B_sensor": B, "C_event": {"day": str(DAY.date()), "city": city_ev, "city_ranked": sorted(city_hyp, key=lambda h: -h["rank_score"]), "sensors": EV},
     "code_sha": hashlib.sha256(open(__file__, "rb").read()).hexdigest()[:12]}
json.dump(R, open(f"{OUT}/c7_results.json", "w"), indent=1, default=str); sx.to_csv(f"{OUT}/c7_sensor_evidence.csv")
json.dump({"task_type": "diagnosis", "objective": "pollution_diagnosis", "estimand": "ranked hypotheses with evidence (no shares)", "truth_set": "none (no verified source attributions exist)",
           "availability": "retrospective (ERA5)", "models": ["evidence-rules 0.1"], "seed": SEED, "code_version": "run_c7.py@" + R["code_sha"],
           "dataset_refs": [{"id": "G2_sensor_hour.parquet"}, {"id": "kmc geo.osm_feature export 2026-12-20"}]}, open(f"{OUT}/c7_config.json", "w"), indent=1)
print(json.dumps(A, indent=1)); print(json.dumps({k: v for k, v in B.items()}, indent=1)); print(json.dumps(city_ev)); [print(h) for h in R["C_event"]["city_ranked"]]
for e in EV: print(e["sensor"], e["network"], e["today_local_excess_log"], e["typical_local_excess_log"], [(h["hypothesis"][:30], h["evidence_balance"]) for h in e["ranked_hypotheses"]])
