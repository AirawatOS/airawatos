"""Air Intelligence (Kanpur) — offline integration layer, Stage 1.

Builds, from registry exports only (nothing is written back):
  qa_readings  — every reading + basic observation-quality flags (screening BEFORE estimation)
  sensors      — one row per sensor: network, reference grade, co-location group, ward (polygon vs text), in-AOI
  G1 context   — per sample point × hour: ERA5, CAMS, lags, city fire exposure, area wind proxy
  G2 sensor    — per sensor × hour: target + feature groups, neighbourhood features with leave-out policies
  G3 spatial   — per H3 cell (configurable res) × hour: context + neighbourhood estimates inputs
Each table is Parquet + a lineage manifest (inputs, hashes, config, code hash, counts, timings).

Usage: python aq_build.py <export dir> <out dir> [--g3-res 8]
"""
import argparse, gzip, hashlib, json, math, os, resource, sys, time
from datetime import datetime, timezone
import numpy as np, pandas as pd, h3
from shapely.geometry import shape, Point, mapping
from shapely.ops import unary_union

VERSION = "aq-build 0.2.0"   # 0.2.0: observation-window provenance; research workbook as a separate, labelled source
H = pd.Timedelta(hours=1)
T0, T1 = pd.Timestamp("2026-08-01T00:00Z"), pd.Timestamp("2026-11-30T23:00Z")
HOURS = pd.date_range(T0, T1, freq="h")
KANPUR = (26.46, 80.33)                     # city reference point for regional (fire) exposure

# ---------- basic observation QA (pre-estimation) ----------
QA_SPEC = {
    "version": "qa-basic 0.1.0",
    "range": {"pm25": (0.5, 999.0), "pm10": (1.0, 1999.0), "pm1": (0.5, 999.0), "temperature": (-5, 50), "humidity": (1, 100)},
    "caps": {("aurassure", "pm10"): 1000.0, ("airveda", "humidity"): 98.0, ("aurassure", "humidity"): 100.0},
    "network_unusable": {"atmos": ["no2", "o3", "so2", "co", "temperature", "pressure"]},
    "repeat_hours": 3, "frozen_hours": 6,
    "spike_ratio": 3.0, "spike_abs": 150.0,
    "gap_hours": 6,
}
CONF_W = {"h": 1.0, "n": 0.8, "l": 0.3}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load(path):
    for l in gzip.open(path, "rt"):
        if l.startswith("{"):
            yield json.loads(l.replace("\\\\", "\\"))


def km(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def bearing(lat1, lon1, lat2, lon2):
    """Initial bearing FROM point 1 TO point 2, degrees clockwise from north."""
    p1, p2, dl = np.radians(lat1), np.radians(lat2), np.radians(lon2 - lon1)
    y = np.sin(dl) * np.cos(p2); x = np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(dl)
    return (np.degrees(np.arctan2(y, x)) + 360) % 360


# ---------- loaders ----------
def load_readings(D):
    rows = []
    for r in load(f"{D}/air.sensor_reading.jsonl.gz"):
        o = r["o"]; sp = o.get("space") or {}; pt = sp.get("point") or {}; pv = o.get("prov") or {}
        rows.append(dict(record_id=r["_id"], sensor_id=o.get("sensor_id"), network=o.get("origin"), source=o.get("source"),
                         hour_utc=o.get("observed_at"), lat=pt.get("lat"), lon=pt.get("lon"), h3_9=sp.get("h3"),
                         ward_text=o.get("ward"), zone_text=o.get("zone"), samples=pv.get("samples"), prov_method=pv.get("method"),
                         prov_window_start=pv.get("window_start"), prov_window_end=pv.get("window_end"), record_version=r.get("_version"),
                         **{k: o.get(k) for k in ("pm25", "pm10", "pm1", "no2", "o3", "co", "so2", "nh3", "temperature", "humidity", "pressure", "wind_speed", "wind_dir")}))
    df = pd.DataFrame(rows)
    excluded = df[df.source != "idss"].record_id.tolist()                # demo/test records (7) — excluded, listed in the manifest
    df = df[df.source == "idss"].copy()
    df["hour_utc"] = pd.to_datetime(df.hour_utc, utc=True)
    # 0.2.0 observation window: the registry value summarises the UTC clock hour [hour, hour+1). Records written by
    # kanpur-idss ≤0.2.2 do not state it (prov.window_* absent) — it is derived from the driver's documented behaviour.
    df["obs_window_start"] = pd.to_datetime(df.prov_window_start, utc=True).fillna(df.hour_utc)
    df["obs_window_end"] = pd.to_datetime(df.prov_window_end, utc=True).fillna(df.hour_utc + H)
    df["obs_window_basis"] = "utc_clock_hour"
    df["obs_window_stated"] = df.prov_window_start.notna()
    df["obs_aggregation"] = np.where(df.samples.fillna(0) <= 1, "single sample in window", "mean of plausible samples")
    df["obs_sample_count"] = df.samples
    df["obs_source_system"] = "registry:air.sensor_reading (iDSS live API via kanpur-idss)"
    return df, excluded


def load_research(D):
    """The iDSS research workbook (port 4001 historical snapshot, created 2026-12-18) as a SEPARATE source: IST clock-hour
    aggregates. Never merged into registry observations; an APPROXIMATE alignment key to registry UTC hours is provided
    and labelled (the two windows overlap by 30 minutes, they are not the same observation)."""
    R = pd.read_pickle(f"{D}/research_hourly_pm_readings.pkl"); R.columns = ["hour_ist", "sensor_raw", "pm25", "event"]
    R["pm25"] = pd.to_numeric(R.pm25, errors="coerce")
    R["sensor_id"] = "idss-" + R.sensor_raw.astype(str).str.lower()
    R["obs_window_start"] = pd.to_datetime(R.hour_ist).dt.tz_localize("Asia/Kolkata").dt.tz_convert("UTC")
    R["obs_window_end"] = R.obs_window_start + H
    R["obs_window_basis"] = "ist_clock_hour"
    R["obs_aggregation"] = "hourly value from the iDSS export (aggregation method and sample count not provided)"
    R["obs_sample_count"] = np.nan
    R["obs_source_system"] = "iDSS research workbook (port 4001 historical snapshot, created 2026-12-18)"
    R["label_event_confirmed"] = R.event.map({"Yes": True, "No": False})
    R["label_event_basis"] = "iDSS legacy local-event rule (consecutive high-anomaly hours + nearby sensors rising) — unverified, model-generated"
    R["approx_registry_hour_utc"] = R.obs_window_start - pd.Timedelta(minutes=30)
    R["alignment"] = "approximate: research window starts 30 min after the registry UTC hour"
    return R.drop(columns=["hour_ist", "event", "sensor_raw"])


def load_series(D, name, fields):
    rows = []
    for r in load(f"{D}/{name}.jsonl.gz"):
        o = r["o"]; c = o.get("cell_ref") or {}
        if "/series/" not in r["_id"]:
            continue
        rows.append(dict(point_h3=c.get("h3_id"), plon=(c.get("centroid") or [None, None])[0], plat=(c.get("centroid") or [None, None])[1],
                         hour_utc=o.get("observed_at"), native_km=o.get("native_resolution_km"), **{f: o.get(f) for f in fields}))
    df = pd.DataFrame(rows); df["hour_utc"] = pd.to_datetime(df.hour_utc, utc=True)
    return df


def load_fires(D):
    rows = []
    for r in load(f"{D}/signal.fire.jsonl.gz"):
        o = r["o"]; pv = o.get("prov") or {}
        rows.append(dict(fire_id=r["_id"], satellite=o.get("satellite"), firms_source=pv.get("firms_source"), t=o.get("occurred_at"),
                         lat=o["point"]["lat"], lon=o["point"]["lon"], frp=o.get("frp_mw"), conf=o.get("confidence"), daynight=o.get("daynight")))
    f = pd.DataFrame(rows); f["t"] = pd.to_datetime(f.t, utc=True)
    keep = f.firms_source.isin(["VIIRS_SNPP_SP", "VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT"])   # NOAA-21/MODIS test sets excluded (PQ-545)
    return f[keep].copy(), f[~keep].fire_id.tolist()


def load_wards(D):
    W = []
    for r in load(f"{D}/geo.ward.jsonl.gz"):
        if r["_id"].endswith("/test-x"):
            continue
        o = r["o"]; W.append(dict(ward_id=r["_id"], ward_name=o.get("name"), ward_no=str(o.get("ward_no")) if o.get("ward_no") is not None else None, geom=shape(o["boundary"]).buffer(0)))
    return W


# ---------- QA ----------
def qa_screen(df):
    df = df.sort_values(["sensor_id", "hour_utc"]).reset_index(drop=True)
    flags = [[] for _ in range(len(df))]

    def add(mask, flag):
        for i in np.flatnonzero(mask.values if hasattr(mask, "values") else mask):
            flags[i].append(flag)
    for f, (lo, hi) in QA_SPEC["range"].items():
        v = df[f]; add(v.notna() & ((v < lo) | (v > hi)), f"{f}:out_of_range")
    for (net, f), cap in QA_SPEC["caps"].items():
        add((df.network == net) & (df[f] >= cap), f"{f}:at_cap")
    for net, fields in QA_SPEC["network_unusable"].items():
        for f in fields:
            add((df.network == net) & df[f].notna(), f"{f}:unusable_network_units")
    add(df.pm10.notna() & df.pm25.notna() & (df.pm25 > df.pm10 * 1.05) & (df.pm10 > 5), "pm25_gt_pm10")
    add(df.wind_speed.notna(), "wind:assigned_not_measured")
    g = df.groupby("sensor_id", sort=False)
    prev_t = g.hour_utc.shift(1); gap = (df.hour_utc - prev_t) / H
    add(gap > QA_SPEC["gap_hours"], "after_gap")
    # repeats / frozen: consecutive identical pm25 in consecutive hours
    same = (df.pm25 == g.pm25.shift(1)) & (gap == 1)
    run_id = (~same).cumsum(); run_len = same.groupby(run_id).transform("size") * same + 0
    run_len = df.groupby(run_id).pm25.transform("size")
    add((run_len >= QA_SPEC["frozen_hours"]), "pm25:frozen")
    add((run_len >= QA_SPEC["repeat_hours"]) & (run_len < QA_SPEC["frozen_hours"]), "pm25:repeat")
    # single-hour spike vs both neighbours (consecutive hours only)
    p, n = g.pm25.shift(1), g.pm25.shift(-1); nx = (g.hour_utc.shift(-1) - df.hour_utc) / H
    base = np.maximum(p, n)
    sp = df.pm25.notna() & p.notna() & n.notna() & (gap == 1) & (nx == 1) & (df.pm25 > base * QA_SPEC["spike_ratio"]) & (df.pm25 - base > QA_SPEC["spike_abs"])
    add(sp, "pm25:spike")
    df["qa_flags"] = ["|".join(sorted(set(x))) for x in flags]
    reject = df.qa_flags.str.contains("pm25:out_of_range|pm25:frozen")
    suspect = df.qa_flags.str.contains("pm25:spike|pm25:repeat|pm25_gt_pm10|after_gap")
    df["qa_pm25"] = np.where(reject, "reject", np.where(suspect, "suspect", "ok"))
    df.loc[df.pm25.isna(), "qa_pm25"] = "missing"
    df["qa_weight"] = df.qa_pm25.map({"ok": 1.0, "suspect": 0.5, "reject": 0.0, "missing": 0.0})
    return df


# ---------- sensors ----------
def sensor_table(df, W, aoi_bbox):
    S = df.groupby("sensor_id").agg(network=("network", "first"), lat=("lat", "median"), lon=("lon", "median"), n_hours=("hour_utc", "size"),
                                     first=("hour_utc", "min"), last=("hour_utc", "max"), ward_text=("ward_text", lambda s: s.dropna().mode().iloc[0] if s.notna().any() else None)).reset_index()
    S["reference_grade"] = S.network.eq("caaqms")
    S["colocation_group"] = S.groupby([S.lat.round(4), S.lon.round(4)]).sensor_id.transform(lambda s: ("coloc-" + s.min()[-6:]) if len(s) > 1 else None)
    S["location_key"] = S.lat.round(3).astype(str) + "," + S.lon.round(3).astype(str)          # ~110 m — for leave-location-out
    S["in_aoi"] = S.lon.between(aoi_bbox[0], aoi_bbox[2]) & S.lat.between(aoi_bbox[1], aoi_bbox[3])
    wn, wno = [], []
    for la, lo in zip(S.lat, S.lon):
        pt = Point(lo, la); hit = next((w for w in W if w["geom"].contains(pt)), None)
        wn.append(hit["ward_name"] if hit else None); wno.append(hit["ward_no"] if hit else None)
    S["ward_pip_name"], S["ward_pip_no"] = wn, wno
    txt_no = S.ward_text.str.extract(r"(\d+)")[0]
    S["ward_mismatch"] = np.where(S.ward_pip_no.notna() & txt_no.notna(), txt_no != S.ward_pip_no, None)
    # nearest CPCB station + distance (for reference pairing)
    ref = S[S.reference_grade]
    d = km(S.lat.values[:, None], S.lon.values[:, None], ref.lat.values[None, :], ref.lon.values[None, :])
    S["nearest_ref"] = ref.sensor_id.values[d.argmin(1)]; S["nearest_ref_km"] = d.min(1).round(3)
    return S


# ---------- G1 ----------
def build_g1(era, cams):
    g = era.merge(cams[["point_h3", "hour_utc", "pm25", "pm10", "no2", "o3", "so2", "native_km"]], on=["point_h3", "hour_utc"], suffixes=("", "_cams"))
    g = g.rename(columns={"pblh_m": "atm_pblh_m", "temperature_2m": "atm_t2m_c", "humidity_2m": "atm_rh2m_pct", "native_km": "atm_native_km",
                          "pm25": "reg_cams_pm25", "pm10": "reg_cams_pm10", "no2": "reg_cams_no2", "o3": "reg_cams_o3", "so2": "reg_cams_so2", "native_km_cams": "reg_cams_native_km"})
    g = g.sort_values(["point_h3", "hour_utc"])
    gg = g.groupby("point_h3")
    for lag in (1, 3, 6, 24):
        g[f"reg_cams_pm25_lag{lag}"] = gg.reg_cams_pm25.shift(lag)
    for lag in (3, 24):
        g[f"atm_pblh_m_lag{lag}"] = gg.atm_pblh_m.shift(lag)
    g["reg_cams_pm25_mean24"] = gg.reg_cams_pm25.transform(lambda s: s.rolling(24, min_periods=12).mean())
    g["atm_pblh_m_mean24"] = gg.atm_pblh_m.transform(lambda s: s.rolling(24, min_periods=12).mean())
    g["atm_ventilation_proxy"] = g.atm_pblh_m      # wind not ingested from ERA5 → no ventilation coefficient (BLH × wind) yet
    g["available_at_era5"] = g.hour_utc + pd.Timedelta(days=5)        # ERA5T latency (retrospective use only)
    g["available_at_cams"] = g.hour_utc                                # archived CAMS; operational CAMS = forecast (different error)
    return g


# ---------- fire exposure (city level, hourly) ----------
def fire_exposure(F, wind_hourly, cfg):
    """Regional fire exposure for Kanpur per hour. Fires are 140–846 km away (p10–p90) so per-sensor differences are negligible;
    one city-level series is attached to every target. Wind convention: meteorological — wind_dir is the direction the wind
    blows FROM. A fire is upwind when the bearing target→fire ≈ wind-from direction: alignment = cos(bearing − wind_from)."""
    F = F.copy()
    F["d_km"] = km(KANPUR[0], KANPUR[1], F.lat.values, F.lon.values)
    F["brg"] = bearing(KANPUR[0], KANPUR[1], F.lat.values, F.lon.values)
    F["w_conf"] = F.conf.map(CONF_W).fillna(0.5)
    F["hour"] = F.t.dt.floor("h")
    out = pd.DataFrame(index=HOURS)
    bands = cfg["bands_km"]; lags = cfg["lag_hours"]; L, tau = cfg["L_km"], cfg["tau_h"]
    fh = {h: g for h, g in F.groupby("hour")}
    det_days = set(F.t.dt.strftime("%Y-%m-%d"))
    recs = []
    for t in HOURS:
        row = {"hour_utc": t}
        win = [fh[h] for h in pd.date_range(t - pd.Timedelta(hours=lags[-1]), t, freq="h") if h in fh]
        X = pd.concat(win) if win else F.iloc[0:0]
        dt = (t - X.hour) / H
        base = X.frp * X.w_conf
        for lo, hi in zip([0] + bands[:-1], bands):
            m = (X.d_km >= lo) & (X.d_km < hi)
            for lg0, lg1 in zip([0] + lags[:-1], lags):
                mm = m & (dt >= lg0) & (dt < lg1 if lg1 != lags[-1] else dt <= lg1)
                row[f"emi_fire_frp_{lo}_{hi}km_{lg0}_{lg1}h"] = float(base[mm].sum())
        wf = wind_hourly.get(t)
        decay = base * np.exp(-X.d_km / L) * np.exp(-dt / tau)
        row["emi_fire_index"] = float(decay.sum())
        if wf is None or np.isnan(wf):
            row["emi_fire_index_upwind"] = np.nan
        else:
            align = np.cos(np.radians(X.brg - wf)).clip(lower=0)
            row["emi_fire_index_upwind"] = float((decay * align).sum())
        row["emi_fire_satellite"] = (X.satellite.mode().iloc[0] if len(X) else None)
        # observation status: zero detections across the whole box on a day ⇒ unknown (no overpass info yet), not "none"
        day = t.strftime("%Y-%m-%d"); prev = (t - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        row["emi_fire_obs_status"] = "observed" if (day in det_days or prev in det_days) else "unknown"
        recs.append(row)
    E = pd.DataFrame(recs)
    E["emi_fire_satellite_switch"] = (E.hour_utc >= pd.Timestamp("2026-11-03T00:00Z")).astype(int)   # SNPP → NOAA-20
    unk = E.emi_fire_obs_status == "unknown"
    for c in [c for c in E.columns if c.startswith("emi_fire_frp_") or c.startswith("emi_fire_index")]:
        E.loc[unk, c] = np.nan
    return E


def area_wind(df):
    """Hourly area wind (vector mean of iDSS-assigned wind; FROM direction kept). A local proxy, NOT long-range transport."""
    w = df.dropna(subset=["wind_speed", "wind_dir"]).copy()
    u = -w.wind_speed * np.sin(np.radians(w.wind_dir)); v = -w.wind_speed * np.cos(np.radians(w.wind_dir))   # toward-components
    w["u"], w["v"] = u, v
    a = w.groupby("hour_utc").agg(u=("u", "mean"), v=("v", "mean"), n=("u", "size"), spd=("wind_speed", "median"))
    a["atm_wind_from_deg"] = (np.degrees(np.arctan2(-a.u, -a.v)) + 360) % 360            # back to FROM direction
    a["atm_wind_speed_ms"] = a.spd; a["atm_wind_n_sensors"] = a.n
    return a[["atm_wind_from_deg", "atm_wind_speed_ms", "atm_wind_n_sensors"]]


# ---------- neighbourhood features with leave-out policies ----------
def loo_features(G2, S, policies):
    """For each sensor-hour: citywide median / cohort median / IDW of OTHER sensors' QA-ok PM2.5. Medians are recomputed with the
    excluded set removed (exact), not by sum/count subtraction."""
    pos = S.set_index("sensor_id")[["lat", "lon", "colocation_group", "location_key", "network"]]
    ok = G2[(G2.qa_pm25 == "ok") & G2.y_pm25.notna()]
    by_hour = {t: g for t, g in ok.groupby("hour_utc")}
    out = {p: {"med": np.full(len(G2), np.nan), "idw": np.full(len(G2), np.nan), "n": np.zeros(len(G2), int), "near3": np.full(len(G2), np.nan),
               "cohort": np.full(len(G2), np.nan)} for p in policies}
    cohort = set(S[(S.n_hours >= 0.6 * len(HOURS)) & ~S.reference_grade].sensor_id)        # fixed cohort: present ≥60% of hours, low-cost
    G2 = G2.reset_index(drop=True)
    idx_by_hour = G2.groupby("hour_utc").indices
    for t, rows in idx_by_hour.items():
        nb = by_hour.get(t)
        if nb is None or len(nb) == 0:
            continue
        nb_ids = nb.sensor_id.values; nb_v = nb.y_pm25.values.astype(float)
        nb_lat = pos.lat.reindex(nb_ids).values; nb_lon = pos.lon.reindex(nb_ids).values
        nb_grp = pos.colocation_group.reindex(nb_ids).values; nb_loc = pos.location_key.reindex(nb_ids).values; nb_net = pos.network.reindex(nb_ids).values
        nb_ref = np.array([pos.network.get(i) == "caaqms" for i in nb_ids]); nb_coh = np.array([i in cohort for i in nb_ids])
        for i in rows:
            sid = G2.sensor_id.iat[i]; me = pos.loc[sid]
            d = km(me.lat, me.lon, nb_lat, nb_lon)
            for p in policies:
                excl = nb_ids == sid
                if p == "leave_location_out": excl = excl | (nb_loc == me.location_key)
                if p == "leave_group_out" and isinstance(me.colocation_group, str): excl = excl | (nb_grp == me.colocation_group)
                if p == "leave_network_out": excl = excl | (nb_net == me.network)
                m = ~excl & ~nb_ref                       # neighbourhood features use low-cost peers only; reference kept as truth
                if m.sum() == 0:
                    continue
                v = nb_v[m]; dd = np.maximum(d[m], 0.05)
                out[p]["med"][i] = np.median(v); out[p]["n"][i] = m.sum()
                w = 1 / dd ** 2; out[p]["idw"][i] = (w * v).sum() / w.sum()
                k = np.argsort(dd)[:3]; out[p]["near3"][i] = v[k].mean()
                mc = m & nb_coh
                if mc.sum() >= 5: out[p]["cohort"][i] = np.median(nb_v[mc])
    for p in policies:
        s = p.replace("leave_", "lo_").replace("_out", "")
        G2[f"nbr_city_median__{s}"] = out[p]["med"]; G2[f"nbr_idw__{s}"] = out[p]["idw"]
        G2[f"nbr_near3_mean__{s}"] = out[p]["near3"]; G2[f"nbr_cohort_median__{s}"] = out[p]["cohort"]; G2[f"nbr_n__{s}"] = out[p]["n"]
    return G2


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out"); ap.add_argument("--g3-res", type=int, default=8)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    timings = {}; t0 = time.time()
    code_hash = sha256(__file__)
    inputs = {n: {"file": f"{n}.jsonl.gz", "sha256": sha256(f"{a.src}/{n}.jsonl.gz")} for n in ("air.sensor_reading", "cell.boundary_layer", "cell.cams", "signal.fire", "geo.ward")}
    aoi = json.loads(open(f"{a.src}/space_aoi.jsonl").readline()); aoi_bbox = aoi["bbox"]

    df, excl_readings = load_readings(a.src); timings["load_readings_s"] = time.time() - t0
    t = time.time(); df = qa_screen(df); timings["qa_s"] = time.time() - t
    W = load_wards(a.src); S = sensor_table(df, W, aoi_bbox)
    df.to_parquet(f"{a.out}/qa_readings.parquet", index=False); S.to_parquet(f"{a.out}/sensors.parquet", index=False)
    if os.path.exists(f"{a.src}/research_hourly_pm_readings.pkl"):
        load_research(a.src).to_parquet(f"{a.out}/research_readings_ist.parquet", index=False)

    t = time.time()
    era = load_series(a.src, "cell.boundary_layer", ["pblh_m", "temperature_2m", "humidity_2m"])
    cams = load_series(a.src, "cell.cams", ["pm25", "pm10", "no2", "o3", "so2"])
    G1 = build_g1(era, cams)
    wind = area_wind(df)
    F, excl_fires = load_fires(a.src)
    fcfg = {"bands_km": [50, 150, 400, 900], "lag_hours": [24, 48, 72], "L_km": 300.0, "tau_h": 24.0}
    E = fire_exposure(F, wind.atm_wind_from_deg.to_dict(), fcfg)
    G1 = G1.merge(wind, left_on="hour_utc", right_index=True, how="left").merge(E, on="hour_utc", how="left")
    G1["hour_ist"] = G1.hour_utc.dt.tz_convert("Asia/Kolkata")
    G1.to_parquet(f"{a.out}/G1_context.parquet", index=False); timings["g1_s"] = time.time() - t

    # ---- G2 ----
    t = time.time()
    pts = G1.drop_duplicates("point_h3")[["point_h3", "plat", "plon"]]
    d = km(S.lat.values[:, None], S.lon.values[:, None], pts.plat.values[None, :], pts.plon.values[None, :])
    S["ctx_point"] = pts.point_h3.values[d.argmin(1)]; S["ctx_point_km"] = d.min(1).round(2)
    G2 = df.rename(columns={"pm25": "y_pm25", "pm10": "y_pm10"})[["record_id", "record_version", "sensor_id", "hour_utc", "y_pm25", "y_pm10", "temperature", "humidity", "qa_flags", "qa_pm25", "qa_weight",
                                                                   "obs_window_start", "obs_window_end", "obs_window_basis", "obs_window_stated", "obs_aggregation", "obs_sample_count", "obs_source_system"]]
    G2 = G2.rename(columns={"temperature": "sen_temperature_c", "humidity": "sen_humidity_pct"})
    G2 = G2.merge(S[["sensor_id", "network", "reference_grade", "colocation_group", "location_key", "in_aoi", "ward_pip_no", "ward_text", "ward_mismatch", "nearest_ref", "nearest_ref_km", "ctx_point", "ctx_point_km"]], on="sensor_id", how="left")
    G2 = G2.rename(columns={"network": "sen_network", "reference_grade": "sen_reference_grade", "colocation_group": "sen_colocation_group", "location_key": "sen_location_key",
                            "in_aoi": "loc_in_aoi", "ward_pip_no": "loc_ward_no", "ward_text": "loc_ward_text", "ward_mismatch": "loc_ward_mismatch",
                            "nearest_ref": "sen_nearest_ref", "nearest_ref_km": "sen_nearest_ref_km"})
    G2 = G2.merge(G1.drop(columns=["plat", "plon", "hour_ist"]), left_on=["ctx_point", "hour_utc"], right_on=["point_h3", "hour_utc"], how="left").drop(columns=["point_h3"])
    G2["hour_ist"] = G2.hour_utc.dt.tz_convert("Asia/Kolkata")
    G2["cal_hour_ist"] = G2.hour_ist.dt.hour; G2["cal_dow_ist"] = G2.hour_ist.dt.dayofweek
    G2["cal_diwali_window"] = G2.hour_ist.between(pd.Timestamp("2026-11-06", tz="Asia/Kolkata"), pd.Timestamp("2026-11-11", tz="Asia/Kolkata")).astype(int)
    timings["g2_join_s"] = time.time() - t
    t = time.time()
    policies = ["leave_self_out", "leave_location_out", "leave_group_out", "leave_network_out"]
    G2 = loo_features(G2, S, policies); timings["g2_neighbourhood_s"] = time.time() - t
    G2.to_parquet(f"{a.out}/G2_sensor_hour.parquet", index=False)

    # ---- G3 (configurable resolution) ----
    t = time.time()
    from shapely.geometry import box
    cells = sorted(h3.geo_to_cells(mapping(box(*aoi_bbox)), a.g3_res))
    cl = np.array([h3.cell_to_latlng(c) for c in cells])
    d = km(cl[:, 0][:, None], cl[:, 1][:, None], pts.plat.values[None, :], pts.plon.values[None, :])
    C = pd.DataFrame({"cell": cells, "clat": cl[:, 0], "clon": cl[:, 1], "ctx_point": pts.point_h3.values[d.argmin(1)], "ctx_point_km": d.min(1).round(2)})
    ok = G2[(G2.qa_pm25 == "ok") & ~G2.sen_reference_grade]
    spos = S.set_index("sensor_id")
    recs = []
    for tt, g in ok.groupby("hour_utc"):
        la = spos.lat.reindex(g.sensor_id).values; lo = spos.lon.reindex(g.sensor_id).values; v = g.y_pm25.values
        dd = np.maximum(km(C.clat.values[:, None], C.clon.values[:, None], la[None, :], lo[None, :]), 0.05)
        w = 1 / dd ** 2
        recs.append(pd.DataFrame({"cell": C.cell.values, "hour_utc": tt, "nbr_idw_pm25": (w * v).sum(1) / w.sum(1),
                                  "nbr_nearest_km": dd.min(1).round(2), "nbr_n_within_3km": (dd < 3).sum(1), "nbr_city_median": np.median(v)}))
    G3 = pd.concat(recs, ignore_index=True).merge(C[["cell", "ctx_point", "ctx_point_km"]], on="cell")
    G3 = G3.merge(G1[["point_h3", "hour_utc", "reg_cams_pm25", "atm_pblh_m", "atm_t2m_c", "atm_rh2m_pct", "emi_fire_index", "emi_fire_index_upwind", "emi_fire_obs_status"]],
                  left_on=["ctx_point", "hour_utc"], right_on=["point_h3", "hour_utc"], how="left").drop(columns=["point_h3"])
    G3["h3_res"] = a.g3_res
    G3.to_parquet(f"{a.out}/G3_cell_hour_res{a.g3_res}.parquet", index=False); timings["g3_s"] = time.time() - t

    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6      # macOS: bytes
    groups = {g: sorted(c for c in G2.columns if c.startswith(g + "_")) for g in ("reg", "atm", "nbr", "loc", "emi", "sen", "qa", "cal", "y", "obs")}
    manifest = {"builder": VERSION, "code_sha256": code_hash, "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "inputs": inputs, "aoi": aoi["id"], "aoi_bbox": aoi_bbox, "period_utc": [str(T0), str(T1)],
                "excluded": {"readings_demo_test": excl_readings, "fires_test_sets": len(excl_fires), "wards": ["ds:kmc:geo/ward/test-x"]},
                "qa_spec": {**QA_SPEC, "caps": {f"{n}:{f}": v for (n, f), v in QA_SPEC["caps"].items()}}, "fire_config": fcfg, "leave_out_policies": policies, "g3_res": a.g3_res, "g3_cells": len(cells),
                "feature_groups_g2": groups,
                "rows": {"qa_readings": len(df), "sensors": len(S), "G1": len(G1), "G2": len(G2), "G3": len(G3)},
                "files": {f: {"bytes": os.path.getsize(f"{a.out}/{f}"), "sha256": sha256(f"{a.out}/{f}")} for f in sorted(os.listdir(a.out)) if f.endswith(".parquet")},
                "timings_s": {k: round(v, 1) for k, v in timings.items()} | {"total": round(time.time() - t0, 1)}, "peak_rss_mb": round(peak_mb)}
    json.dump(manifest, open(f"{a.out}/manifest.json", "w"), indent=1, default=str)
    print(json.dumps({k: manifest[k] for k in ("rows", "timings_s", "peak_rss_mb", "g3_cells")}, indent=1))
    print("files:", {f: round(v["bytes"] / 1e6, 1) for f, v in manifest["files"].items()})
    print("qa_pm25:", df.qa_pm25.value_counts().to_dict())


if __name__ == "__main__":
    main()
