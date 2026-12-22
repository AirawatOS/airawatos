"""S4 pollution diagnosis: shared data loading and the evidence-rule diagnosis (air-diagnosis 0.2 candidate, 'evidence-rules 0.2').

Everything is offline and read-only on the immutable v3 snapshot. Data are held as wide hour x sensor matrices so the whole
diagnosis can be re-run quickly on modified copies (synthetic injections, sensitivity variants).

Two subject levels, both producing evidence categories with strengths; 'unknown' is always allowed:
  CITY-HOUR  (is the whole city elevated, and why?)   regional_transport | meteorological_accumulation | city_scale_unexplained
                                                       | network_measurement | mixed_unknown   (+ fire qualifier)
  SENSOR-HOUR (is one place elevated relative to the city, and why?)
                                                       neighbourhood_emission | local_source | sensor_artefact | unknown
  SENSOR-PERIOD (persistent offset of one sensor vs its network)
                                                       neighbourhood_persistent | local_persistent | calibration_offset_like | unknown
No rule produces a source share. Wind is the iDSS interpolation (assigned, not measured)."""
import json, os, warnings
import numpy as np, pandas as pd

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "s4_config.json")))
SNAP = CFG["snapshot"]
LC = tuple(CFG["networks"])
SECTORS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
RINGS = ["0_50km", "50_150km", "150_400km", "400_900km"]
LAGS = ["0_24h", "24_48h", "48_72h"]


def sha256s():
    out = {}
    for l in open(os.path.join(SNAP, "SHA256SUMS")):
        h, f = l.split()
        out[f] = h
    return out


def km_matrix(lat, lon):
    p = np.pi / 180
    la1, la2 = lat[:, None] * p, lat[None, :] * p
    a = 0.5 - np.cos(la2 - la1) / 2 + np.cos(la1) * np.cos(la2) * (1 - np.cos((lon[None, :] - lon[:, None]) * p)) / 2
    return 12742 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def bearing_deg(lat1, lon1, lat2, lon2):
    """bearing from point 1 to point 2 (degrees clockwise from north)."""
    p = np.pi / 180
    y = np.sin((lon2 - lon1) * p) * np.cos(lat2 * p)
    x = np.cos(lat1 * p) * np.sin(lat2 * p) - np.sin(lat1 * p) * np.cos(lat2 * p) * np.cos((lon2 - lon1) * p)
    return (np.degrees(np.arctan2(y, x)) + 360) % 360


def load():
    t0, t1 = CFG["period_utc"]
    idx = pd.date_range(t0, t1, freq="h", tz="UTC")
    cols = ["sensor_id", "hour_utc", "y_pm25", "y_pm10", "sen_humidity_pct", "qa_pm25", "qa_flags", "sen_network"]
    g = pd.read_parquet(f"{SNAP}/G2_sensor_hour.parquet", columns=cols)
    g = g[(g.hour_utc >= idx[0]) & (g.hour_utc <= idx[-1])]
    S = pd.read_parquet(f"{SNAP}/sensors.parquet").set_index("sensor_id")
    keep = S[S.network.isin(LC) & S.in_aoi].index
    lc = g[g.sensor_id.isin(keep) & g.qa_pm25.isin(["ok", "suspect"])]
    piv = lambda d, v: d.pivot_table(index="hour_utc", columns="sensor_id", values=v, aggfunc="first").reindex(idx)
    Y = piv(lc, "y_pm25")
    cols_ = Y.columns[Y.notna().sum() >= 200]                      # sensors with at least 200 usable hours
    Y = Y[cols_]
    PM10 = piv(lc, "y_pm10").reindex(columns=cols_)
    RH = piv(lc, "sen_humidity_pct").reindex(columns=cols_)
    SUS = piv(lc.assign(s=lc.qa_pm25.eq("suspect").astype(float)), "s").reindex(columns=cols_).fillna(0).astype(bool)
    ref = g[g.sen_network.eq("caaqms") & g.qa_pm25.eq("ok")]
    CP = piv(ref, "y_pm25")
    CP_al = CP.shift(-1)                                           # CPCB label t+1 -> aligned with low-cost hour t
    G1 = pd.read_parquet(f"{SNAP}/G1_context.parquet")
    num = G1.select_dtypes("number").columns.drop(["plon", "plat"])
    ctx = G1.groupby("hour_utc")[list(num)].mean().reindex(idx)
    # area wind: one value per hour (identical at all points) -> take first, not a mean of angles
    w1 = G1.groupby("hour_utc")[["atm_wind_from_deg", "atm_wind_speed_ms"]].first().reindex(idx)
    ctx["atm_wind_from_deg"], ctx["atm_wind_speed_ms"] = w1.atm_wind_from_deg, w1.atm_wind_speed_ms
    q = pd.read_parquet(f"{SNAP}/qa_readings.parquet", columns=["sensor_id", "hour_utc", "wind_dir", "wind_speed"])
    q = q[q.sensor_id.isin(cols_)]
    WD_s = q.pivot_table(index="hour_utc", columns="sensor_id", values="wind_dir", aggfunc="first").reindex(idx).reindex(columns=cols_)
    WS_s = q.pivot_table(index="hour_utc", columns="sensor_id", values="wind_speed", aggfunc="first").reindex(idx).reindex(columns=cols_)
    cols_ = pd.Index(np.asarray(cols_, dtype=object)); Y.columns = cols_
    meta = S.loc[cols_, ["network", "lat", "lon", "location_key", "colocation_group", "nearest_ref_km"]].copy()
    return {"idx": idx, "Y": Y, "PM10": PM10, "RH": RH, "SUS": SUS, "CP": CP_al, "ctx": ctx, "meta": meta, "WD_s": WD_s, "WS_s": WS_s}


def copy_data(D):
    return {k: (v.copy() if hasattr(v, "copy") else v) for k, v in D.items()}


# ---------------------------------------------------------------- helpers
def tsh(X, days=14, minn=5):
    """trailing same-hour-of-day median (days before t only): removes the diurnal cycle, causal."""
    if isinstance(X, pd.Series):
        A = np.stack([X.shift(24 * k).values for k in range(1, days + 1)])
        c = np.isfinite(A).sum(0); m = np.nanmedian(A, 0); m[c < minn] = np.nan
        return pd.Series(m, index=X.index)
    A = np.stack([X.shift(24 * k).values for k in range(1, days + 1)])
    c = np.isfinite(A).sum(0); m = np.nanmedian(A, 0); m[c < minn] = np.nan
    return pd.DataFrame(m, index=X.index, columns=X.columns)


def sector_of(deg):
    return np.where(np.isfinite(deg), ((np.nan_to_num(deg) + 22.5) % 360 // 45), np.nan)


def ventilation(ctx, P, ws=None):
    ws = ctx.atm_wind_speed_ms if ws is None else ws
    ws_clim = ws.groupby(ws.index.hour).transform("median")       # gap fill: same-UTC-hour median (recorded as a gap)
    wsf = ws.fillna(ws_clim).clip(lower=P["ws_floor"])
    return np.log(ctx.atm_pblh_m.clip(lower=20) * wsf), ws.isna()


def network_levels(Y, meta, P):
    out = {}
    for n in LC:
        c = meta.index[meta.network == n]
        X = Y[c]
        cnt = X.notna().sum(1)
        med = X.median(1); p10 = X.quantile(P["background_pct"] / 100, axis=1)
        ok = cnt >= P["min_network_sensors"]
        out[n] = pd.DataFrame({"L": np.log(med + P["offset_ug"]).where(ok), "B": np.log(p10 + P["offset_ug"]).where(ok), "n": cnt})
    return out


# ---------------------------------------------------------------- diagnosis
def diagnose(D, P=None, wind="area", fixed=None, return_internal=False):
    """Run evidence-rules 0.2. `wind` in {area, per_sensor_assigned, rotate_30, lag_3h, no_wind}.
    `fixed` may carry frozen coefficients (beta) so injected runs use the deployed parameters, not refits."""
    P = dict(CFG["params"], **(P or {}))
    Y, meta, ctx = D["Y"], D["meta"], D["ctx"]
    off = P["offset_ug"]
    # ---- wind variant
    wd = ctx.atm_wind_from_deg.copy(); ws = ctx.atm_wind_speed_ms.copy()
    if wind == "rotate_30": wd = (wd + 30) % 360
    if wind == "lag_3h": wd, ws = wd.shift(3), ws.shift(3)
    if wind == "no_wind": wd = wd * np.nan; ws = ws * np.nan
    # ---- city level
    NL = network_levels(Y, meta, P)
    dL = pd.DataFrame({n: NL[n].L - tsh(NL[n].L, P["baseline_days"], P["baseline_min"]) for n in LC})
    dB = pd.DataFrame({n: NL[n].B - tsh(NL[n].B, P["baseline_days"], P["baseline_min"]) for n in LC})
    dC = dL.mean(1); dBg = dB.mean(1)
    disc_vendor = dL["airveda"] - dL["aurassure"]
    cpn = D["CP"].notna().sum(1)
    Lc = np.log(D["CP"].mean(1) + off).where(cpn >= 2)
    dCp = Lc - tsh(Lc, P["baseline_days"], P["baseline_min"])
    if P.get("city_signal") == "cpcb":
        dC = dCp.copy()
    R = np.log(ctx.reg_cams_pm25.clip(lower=1)); dR = R - tsh(R, P["baseline_days"], P["baseline_min"])
    V, ws_gap = ventilation(ctx, P, ws if wind != "no_wind" else None)
    if wind == "no_wind":
        V = np.log(ctx.atm_pblh_m.clip(lower=20)); ws_gap = ws_gap | True
    dV = V - tsh(V, P["baseline_days"], P["baseline_min"])
    if fixed is None:
        m = np.isfinite(dR) & np.isfinite(dV) & np.isfinite(dC)
        bRV = float(np.polyfit(dV[m], dR[m], 1)[0])
        dRa = dR - bRV * dV
        X = np.column_stack([np.ones(m.sum()), dV[m], dRa[m]])
        b = np.linalg.lstsq(X, dC[m], rcond=None)[0]
        fixed = {"beta_cams_on_vent": bRV, "beta_city_on_vent": float(b[1]), "beta_city_on_cams_adj": float(b[2]), "n_fit_hours": int(m.sum())}
    dRa = dR - fixed["beta_cams_on_vent"] * dV
    acc = (fixed["beta_city_on_vent"] * dV).clip(lower=0)        # beta < 0: lower ventilation -> higher concentration
    reg = (fixed["beta_city_on_cams_adj"] * dRa).clip(lower=0)
    vb = P.get("rules_version", "b") == "b"
    # v0.2-b: the empirical elasticities are attenuated (ERA5 31 km PBLH, interpolated wind, CAMS 40 km): the 'unexplained'
    # residual is taken after physically plausible UPPER responses, so 'unexplained' means 'not explainable even then'
    acc_hi = (-P["beta_vent_hi"] * dV).clip(lower=0) if vb else acc
    reg_hi = (P["beta_cams_hi"] * dRa).clip(lower=0) if vb else reg
    unexpl = dC - np.maximum(acc, acc_hi) - np.maximum(reg, reg_hi)
    # breadth: share of sensors above their own same-hour baseline
    lY = np.log(Y + off)
    aS = lY - tsh(lY, P["baseline_days"], P["baseline_min"])
    breadth = (aS >= P["theta_elevated"] / 2).sum(1) / aS.notna().sum(1).replace(0, np.nan)
    fire = ctx.emi_fire_index_upwind
    fq = float(fire.quantile(P["fire_quantile"])); fq25 = float(fire.quantile(0.25))
    city = pd.DataFrame({"dC": dC, "dC_airveda": dL["airveda"], "dC_aurassure": dL["aurassure"], "dB": dBg, "dCp": dCp,
                         "dR": dR, "dR_adj": dRa, "dV": dV, "ws_gap": ws_gap, "acc": acc, "reg": reg, "acc_hi": acc_hi, "reg_hi": reg_hi, "unexpl": unexpl,
                         "breadth": breadth, "fire_up": fire, "disc_vendor": disc_vendor})
    city["elevated"] = city.dC >= P["theta_elevated"]
    th_e = P["theta_elevated"]
    f = lambda x: (x.clip(lower=0) / city.dC.where(city.dC > 0)).clip(upper=1)
    city["f_reg"], city["f_acc"], city["f_unexpl"] = f(city.reg), f(city.acc), f(city.unexpl)
    st = lambda frac: np.select([frac >= 0.6, frac >= 0.3, frac > 0.05], ["strong", "moderate", "weak"], "not_supported")
    st2 = lambda frac, frac_hi: np.select([frac >= 0.6, (frac >= 0.3) | (frac_hi >= 0.6), frac > 0.05], ["strong", "moderate", "weak"], "not_supported")
    city["f_acc_hi"], city["f_reg_hi"] = f(city.acc_hi), f(city.reg_hi)
    # regional_transport
    reg_sup = (city.dR_adj >= P["theta_regional"]) & (city.dB >= P["theta_regional"] / 2)
    city["s_regional"] = np.where(reg_sup, st2(city.f_reg, city.f_reg_hi), np.where(city.dR_adj >= P["theta_regional"], "weak", "not_supported"))
    city["c_regional"] = (city.dR_adj <= 0) | (city.dB < 0.1)
    # meteorological accumulation
    acc_sup = city.dV <= -P["theta_ventilation"]
    city["s_accumulation"] = np.where(acc_sup, st2(city.f_acc, city.f_acc_hi), np.where(city.dV < 0, "weak", "not_supported"))
    city["c_accumulation"] = city.dV >= 0
    # fire (qualifier of regional transport)
    city["s_fire"] = np.select([reg_sup & (city.fire_up >= fq), (city.fire_up >= fq)], ["moderate", "weak"], "not_supported")
    city["c_fire"] = city.fire_up <= fq25
    # network-level measurement
    mm = P["theta_measurement"]
    cp_dis = (city.dC - city.dCp)
    city["s_measurement"] = np.select([(cp_dis.abs() >= 2 * mm) | (city.disc_vendor.abs() >= 2 * mm), (cp_dis.abs() >= mm) | (city.disc_vendor.abs() >= mm)],
                                      ["strong", "moderate"], "not_supported")
    city["c_measurement"] = (cp_dis.abs() < mm / 2) & (city.disc_vendor.abs() < mm / 2)
    city["measurement_testable"] = city.dCp.notna() | city.disc_vendor.notna()
    # the elevation itself is in doubt only if the reference does not confirm it, or one vendor alone carries it;
    # otherwise a low-cost vs reference mismatch is an amplitude qualifier (e.g. Diwali: CPCB rises more than low-cost)
    vend_only = (city[["dC_airveda", "dC_aurassure"]].max(1) >= th_e) & (city[["dC_airveda", "dC_aurassure"]].min(1) < th_e / 2)
    city["elevation_doubtful"] = ((city.dCp < th_e / 2) & city.dCp.notna()) | vend_only
    city["amplitude_mismatch"] = (city.s_measurement != "not_supported") & ~city.elevation_doubtful
    # city-scale unexplained (e.g. festival fireworks, city-wide burning, unmodelled transport)
    unx = (city.unexpl >= P["theta_unexplained"])
    city["s_unexplained"] = np.where(unx & (city.breadth >= P["breadth_citywide"]), st(city.f_unexpl), np.where(unx, "weak", "not_supported"))
    # primary label for elevated hours
    rank = {"strong": 3, "moderate": 2, "weak": 1, "not_supported": 0}
    prim = []
    for r in city.itertuples():
        if not r.elevated or not np.isfinite(r.dC): prim.append(None); continue
        doubt = r.elevation_doubtful and r.s_measurement != "not_supported"
        if doubt and r.s_measurement == "strong": prim.append("network_measurement"); continue
        cand = {"regional_transport": (rank[r.s_regional], r.f_reg), "meteorological_accumulation": (rank[r.s_accumulation], r.f_acc),
                "city_scale_unexplained": (rank[r.s_unexplained], r.f_unexpl)}
        best = max(cand.items(), key=lambda kv: (kv[1][0], np.nan_to_num(kv[1][1])))
        if doubt: prim.append("network_measurement")
        elif best[1][0] >= 2: prim.append(best[0])
        else: prim.append("mixed_unknown")
    city["primary"] = prim
    # ---------------------------------------------------------------- sensor level
    sid = np.asarray(Y.columns, dtype=object)
    lat, lon = meta.lat.values, meta.lon.values
    Dkm = km_matrix(lat, lon)
    lk = np.asarray(meta.location_key.fillna("").values, dtype=object)
    sib = (lk[:, None] == lk[None, :]) & ~np.eye(len(sid), dtype=bool)
    nbr = (Dkm <= P["neighbour_km"]) & ~sib & ~np.eye(len(sid), dtype=bool)
    nets = np.asarray(meta.network.values, dtype=object)
    city_net = pd.DataFrame({s: np.exp(NL[nets[i]].L) - off for i, s in enumerate(sid)})
    r = lY - np.log(city_net + off)
    p = r.shift(1).rolling(P["persist_window_h"], min_periods=P["persist_min_h"]).median()
    e = r - p
    E = e.values; th = P["theta_local"]
    # neighbour summaries
    nb_med = np.full(E.shape, np.nan); nb_n = np.zeros(E.shape, int); nb_hi = np.zeros(E.shape, int); nb_hi_xv = np.zeros(E.shape, bool)
    sib_med = np.full(E.shape, np.nan); sib_n = np.zeros(E.shape, int)
    for j in range(len(sid)):
        k = np.where(nbr[j])[0]
        if len(k):
            sub = E[:, k]; nb_n[:, j] = np.isfinite(sub).sum(1); nb_med[:, j] = np.nanmedian(sub, 1)
            hi = sub >= th / 2; nb_hi[:, j] = hi.sum(1)
            xv = nets[k] != nets[j]; nb_hi_xv[:, j] = hi[:, xv].any(1) if xv.any() else False
        k = np.where(sib[j])[0]
        if len(k):
            sub = E[:, k]; sib_n[:, j] = np.isfinite(sub).sum(1); sib_med[:, j] = np.nanmedian(sub, 1)
    # artefact evidence
    Yv = Y.values
    same = np.vstack([np.zeros((1, Yv.shape[1]), bool), np.diff(Yv, axis=0) == 0])
    rep3 = same & np.vstack([np.zeros((1, Yv.shape[1]), bool), same[:-1]])
    rep = rep3 | np.vstack([rep3[1:], np.zeros((1, Yv.shape[1]), bool)]) | np.vstack([rep3[2:], np.zeros((2, Yv.shape[1]), bool)])
    ratio_bad = (Y.values > 1.05 * D["PM10"].values) & np.isfinite(D["PM10"].values)
    RHv = D["RH"].values
    # per-sensor humidity response of the residual (hygroscopic growth artefact)
    rh_flag = np.zeros(len(sid), bool); rh_slope = np.full(len(sid), np.nan)
    for j in range(len(sid)):
        x = np.clip(RHv[:, j] - P["rh_onset"], 0, None) / 10; y = E[:, j]; m = np.isfinite(x) & np.isfinite(y)
        if m.sum() > 200 and np.std(x[m]) > 0:
            b, a = np.polyfit(x[m], y[m], 1); res = y[m] - (a + b * x[m])
            se = np.sqrt(np.sum(res ** 2) / (m.sum() - 2) / np.sum((x[m] - x[m].mean()) ** 2))
            rh_slope[j] = b; rh_flag[j] = (b >= P["rh_flag_slope"]) and (b / se >= P["rh_flag_t"])
    Hh = pd.DataFrame(E >= th / 2, index=Y.index)
    duty = Hh.rolling(P["step_window_h"], center=True, min_periods=24).mean().values
    sd48 = pd.DataFrame(E, index=Y.index).rolling(P["step_window_h"], center=True, min_periods=24).std().values
    if vb:   # a gain/offset step raises the level without adding variance; plumes are intermittent and add variance
        sd_typ = np.nanmedian(sd48, axis=0)
        step_like = (duty >= P["step_duty"]) & (sd48 <= P["step_sd_rel"] * sd_typ[None, :])
    else:
        step_like = (duty >= P["step_duty"]) & (sd48 < P["step_sd"])
    Yp = pd.DataFrame(Yv)
    adj = np.nanmedian(np.stack([Yp.shift(k).values for k in (-2, -1, 1, 2)]), 0)
    spike = vb & (Yv >= P["spike_ratio"] * adj) & np.isfinite(adj)
    prevE = np.vstack([np.full((1, E.shape[1]), np.nan), E[:-1]]); nextE = np.vstack([E[1:], np.full((1, E.shape[1]), np.nan)])
    isolated = (np.nan_to_num(prevE, nan=-9) < th / 3) & (np.nan_to_num(nextE, nan=-9) < th / 3)
    # wind-sector conditional probability (CPF) of high excess per sensor
    if wind == "per_sensor_assigned":
        WDm = D["WD_s"].values; WSm = D["WS_s"].values
    else:
        WDm = np.repeat(wd.values[:, None], len(sid), 1); WSm = np.repeat(ws.values[:, None], len(sid), 1)
    SEC = sector_of(WDm)
    calm = ~(np.nan_to_num(WSm, nan=0) >= P["cpf_min_ws"])
    SEC = np.where(calm, np.nan, SEC)
    cpf = np.full((len(sid), 8), np.nan)
    for j in range(len(sid)):
        y = E[:, j]; m = np.isfinite(y)
        if m.sum() < 200: continue
        q75 = np.nanquantile(y, 0.75)
        for s_ in range(8):
            mm_ = m & (SEC[:, j] == s_)
            if mm_.sum() >= P["cpf_min_n"]: cpf[j, s_] = np.mean(y[mm_] >= q75) / 0.25
    cpf_now = np.full(E.shape, np.nan)
    for j in range(len(sid)):
        sj = SEC[:, j]; ok = np.isfinite(sj)
        cpf_now[ok, j] = cpf[j, sj[ok].astype(int)]
    # ---- label diagnosed sensor-hours: e >= theta_local
    T_, J_ = np.where(np.isfinite(E) & (E >= th))
    rows = []
    sus = D["SUS"].values
    for t, j in zip(T_, J_):
        ev_e = E[t, j]
        art, art_ev = 0, []
        if rep[t, j]: art = max(art, 3); art_ev.append("repeated_value_3h")
        if sib_n[t, j] >= 2 and np.isfinite(sib_med[t, j]) and sib_med[t, j] < th / 3: art = max(art, 3); art_ev.append("colocated_siblings_not_elevated")
        if sus[t, j]: art = max(art, 2); art_ev.append("qa_suspect")
        if ratio_bad[t, j]: art = max(art, 2); art_ev.append("pm25_gt_pm10")
        if rh_flag[j] and np.isfinite(RHv[t, j]) and RHv[t, j] >= P["rh_artefact_hour"]: art = max(art, 2); art_ev.append("humidity_response_sensor_at_high_rh")
        if step_like[t, j]: art = max(art, 2); art_ev.append("step_like_constant_excess_48h")
        if isolated[t, j]: art = max(art, 1); art_ev.append("isolated_single_hour")
        if spike[t, j]: art = max(art, 1); art_ev.append("spike_vs_adjacent_hours")
        art_con = []
        if sib_n[t, j] >= 2 and np.isfinite(sib_med[t, j]) and sib_med[t, j] >= ev_e / 2: art_con.append("colocated_siblings_also_elevated")
        n_nb = nb_n[t, j]; share = nb_med[t, j] / ev_e if n_nb >= P["min_neighbours"] else np.nan
        nh, lo = 0, 0
        if n_nb >= P["min_neighbours"]:
            shared = (nb_hi[t, j] >= 2) and (share >= P["share_neighbourhood"] or (vb and nb_hi[t, j] / n_nb >= P["nb_frac_neighbourhood"]))
            if shared: nh = 3 if nb_hi_xv[t, j] else 2
            elif share < P["share_local"] and (not vb or nb_hi[t, j] == 0):
                lo = 2
                if np.isfinite(cpf_now[t, j]) and cpf_now[t, j] >= P["cpf_ratio_local"] and not isolated[t, j]: lo = 3
                if isolated[t, j] or spike[t, j]: lo = 1
        if art == 3: prim = "sensor_artefact"
        elif nh >= 2: prim = "neighbourhood_emission"
        elif art == 2: prim = "unknown" if lo == 3 else "sensor_artefact"
        elif lo >= 2: prim = "local_source"
        else: prim = "unknown"
        rows.append((t, j, ev_e, n_nb, share, nb_hi[t, j], cpf_now[t, j], art, nh, lo, "|".join(art_ev), "|".join(art_con), prim))
    SH = pd.DataFrame(rows, columns=["t", "j", "excess_log", "n_nb", "share", "nb_high", "cpf_now", "artefact", "neighbourhood", "local",
                                     "artefact_evidence", "artefact_against", "primary"])
    SH["hour_utc"] = Y.index[SH.t.values]; SH["sensor_id"] = sid[SH.j.values]; SH["network"] = nets[SH.j.values]
    # ---------------------------------------------------------------- persistent (sensor-period) level
    per = []
    rr = r.copy(); rr.index = rr.index.tz_convert("Asia/Kolkata")
    cityL = pd.DataFrame({n: NL[n].L for n in LC})
    for j, s in enumerate(sid):
        x = rr[s].dropna()
        if len(x) < 500: continue
        ps = float(x.median())
        hp = x.groupby(x.index.hour).median(); A_d = float(hp.max() - hp.min()) if len(hp) == 24 else np.nan
        secs = pd.Series(SEC[:, j], index=Y.index).reindex(Y.index)
        sw = pd.Series(r[s].values, index=Y.index).groupby(secs.values).agg(["median", "size"])
        sw = sw[sw["size"] >= P["cpf_min_n"]]["median"]
        W = float(sw.max() - sw.min()) if len(sw) >= 4 else np.nan
        lc_ = cityL[nets[j]].reindex(Y.index); m = np.isfinite(lc_.values) & np.isfinite(r[s].values)
        k_add = float(np.polyfit(lc_.values[m], r[s].values[m], 1)[0]) if m.sum() > 200 else np.nan
        wk = x.groupby(x.index.dayofweek < 6).median(); sun = float(wk.get(True, np.nan) - wk.get(False, np.nan))
        per.append((s, nets[j], ps, A_d, W, k_add, sun, rh_slope[j], bool(rh_flag[j])))
    PS = pd.DataFrame(per, columns=["sensor_id", "network", "offset_log", "diurnal_amp", "wind_range", "additive_slope", "weekday_minus_sunday", "rh_slope", "rh_flag"]).set_index("sensor_id")
    labs, evs = [], []
    for s, row in PS.iterrows():
        j = list(sid).index(s); k = [sid[i] for i in np.where(nbr[j])[0] if sid[i] in PS.index]
        nb_off = float(PS.loc[k, "offset_log"].median()) if len(k) >= P["min_neighbours"] else np.nan
        if abs(row.offset_log) < P["persistent_offset"]: labs.append("no_persistent_offset"); evs.append(""); continue
        ev = []
        if np.isfinite(nb_off) and np.sign(nb_off) == np.sign(row.offset_log) and abs(nb_off) >= abs(row.offset_log) / 2:
            labs.append("neighbourhood_persistent"); evs.append(f"neighbours median offset {nb_off:+.2f}"); continue
        loc_ev = (np.nan_to_num(row.diurnal_amp) >= 0.2) + (np.nan_to_num(row.wind_range) >= 0.25) + (np.nan_to_num(row.additive_slope) <= -0.1)
        cal_ev = (np.nan_to_num(row.diurnal_amp, nan=1) < 0.12) + (np.nan_to_num(row.wind_range, nan=1) < 0.15) + (abs(np.nan_to_num(row.additive_slope, nan=1)) < 0.1)
        if row.rh_flag: cal_ev += 1; ev.append("humidity response")
        if row.offset_log > 0 and loc_ev >= 2 and cal_ev <= 1: labs.append("local_persistent")
        elif cal_ev >= 2 and loc_ev == 0: labs.append("calibration_offset_like")
        else: labs.append("unknown")
        evs.append(f"local evidence {int(loc_ev)}/3, calibration evidence {int(cal_ev)}; neighbours {nb_off:+.2f}" + ("; " + ",".join(ev) if ev else ""))
    PS["label"], PS["evidence"] = labs, evs
    out = {"city": city, "sensor_hours": SH, "persistent": PS, "fixed": fixed, "cpf": pd.DataFrame(cpf, index=sid, columns=SECTORS),
           "fire_q": fq}
    if return_internal:
        out.update({"r": r, "e": e, "p": p, "nbr": nbr, "sib": sib, "Dkm": Dkm, "dL": dL, "dB": dB, "aS": aS, "NL": NL, "SEC": SEC})
    return out


def label_freq(city, SH):
    ce = city[city.elevated & city.dC.notna()]
    cf = ce.primary.value_counts(normalize=True).to_dict()
    sf = SH.primary.value_counts(normalize=True).to_dict() if len(SH) else {}
    return {"city_elevated_hours": int(len(ce)), "city_hours_with_dC": int(city.dC.notna().sum()), "city_primary_share": {k: round(v, 4) for k, v in cf.items()},
            "sensor_hours_diagnosed": int(len(SH)), "sensor_primary_share": {k: round(v, 4) for k, v in sf.items()}}
