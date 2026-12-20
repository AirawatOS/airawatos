import sys, pandas as pd, numpy as np
D = sys.argv[1]
R = pd.read_pickle(f"{D}/research_hourly_pm_readings.pkl"); M = pd.read_pickle(f"{D}/research_sensor_metadata.pkl")
G = pd.read_pickle(f"{D}/readings.pkl"); S = pd.read_csv(f"{D}/sensors.csv", index_col=0)
R.columns = ["hour_ist", "sid", "pm25", "event"]; R["pm25"] = pd.to_numeric(R.pm25, errors="coerce")
R["ts"] = pd.to_datetime(R.hour_ist).dt.tz_localize("Asia/Kolkata").dt.tz_convert("UTC")
R["sid_n"] = R.sid.astype(str).str.lower(); G["sid_n"] = G.sensor.str.replace("idss-", "", regex=False).str.lower()
print("RESEARCH rows", len(R), "| sensors", R.sid_n.nunique(), "| hours", R.ts.min(), "→", R.ts.max(), "| event=Yes", int((R.event == "Yes").sum()))
print("REGISTRY rows", len(G), "| sensors", G.sid_n.nunique())
rs, gs = set(R.sid_n), set(G.sid_n)
print("SENSORS both", len(rs & gs), "| research only", len(rs - gs), "| registry only", len(gs - rs), sorted(gs - rs)[:10])
# what are research-only sensors? metadata
M.columns = ["sid", "ward", "zone", "lat", "lon", "qa_ok", "total"]; M["sid_n"] = M.sid.astype(str).str.lower()
ro = M[M.sid_n.isin(rs - gs)]; print("RESEARCH-ONLY sensors: n", len(ro), "| with readings in research:", R[R.sid_n.isin(rs - gs)].shape[0], "| id patterns:", ro.sid.astype(str).str.len().value_counts().to_dict())
print("  sample ids", ro.sid.head(8).tolist())
# id pattern of registry: length
print("REGISTRY id lengths by origin", G.groupby("origin").sid_n.apply(lambda s: s.str.len().value_counts().to_dict()).to_dict())
# join on sensor + hour
J = R.merge(G[["sid_n", "ts", "pm25", "origin"]], on=["sid_n", "ts"], how="outer", suffixes=("_r", "_g"), indicator=True)
print("SENSOR-HOURS: both", int((J._merge == "both").sum()), "| research only", int((J._merge == "left_only").sum()), "| registry only", int((J._merge == "right_only").sum()))
b = J[J._merge == "both"].dropna(subset=["pm25_r", "pm25_g"])
d = b.pm25_g - b.pm25_r
print("VALUES on common sensor-hours: n", len(b), "| identical(±0.05)", round((d.abs() <= 0.05).mean(), 3), "| median abs diff", round(d.abs().median(), 2), "| r", round(b.pm25_r.corr(b.pm25_g), 3), "| median ratio reg/res", round((b.pm25_g / b.pm25_r.clip(lower=0.5)).median(), 3))
for o, g in b.groupby("origin"):
    dd = g.pm25_g - g.pm25_r; print("   ", o, "n", len(g), "identical", round((dd.abs() <= 0.05).mean(), 3), "| r", round(g.pm25_r.corr(g.pm25_g), 3), "| median diff", round(dd.median(), 2))
# hour shift test: does registry match research shifted by ±1h better?
for sh in (-1, 1):
    R2 = R.assign(ts=R.ts + pd.Timedelta(hours=sh)); bb = R2.merge(G[["sid_n", "ts", "pm25"]], on=["sid_n", "ts"]).dropna()
    print(f"  shift research by {sh:+d}h: r", round(bb.pm25_x.corr(bb.pm25_y), 3))
# research only sensor-hours: which months / which sensors (in registry set)?
ro_h = J[(J._merge == "left_only") & J.sid_n.isin(gs)]
print("RESEARCH-ONLY hours for sensors that ARE in the registry:", len(ro_h), "| by month", ro_h.ts.dt.strftime("%m").value_counts().sort_index().to_dict())
rg_h = J[J._merge == "right_only"]; print("REGISTRY-ONLY hours:", len(rg_h), "| by origin", rg_h.origin.value_counts().to_dict(), "| by month", rg_h.ts.dt.strftime("%m").value_counts().sort_index().to_dict())
# QA/QC acceptance
print("RESEARCH QA/QC accepted share (metadata):", round(pd.to_numeric(M.qa_ok).sum() / pd.to_numeric(M.total).sum(), 3))
# events
E = pd.read_pickle(f"{D}/research_event_periods.pkl"); print("EVENTS", len(E), "| sensor count dist", pd.to_numeric(E.iloc[:, 2]).describe()[["mean", "50%", "max"]].round(1).to_dict())
# coords agreement
mm = M.merge(S.reset_index().assign(sid_n=lambda x: x.sensor.str.replace("idss-", "").str.lower()), on="sid_n")
dd = ((pd.to_numeric(mm.lat_x) - mm.lat_y).abs() + (pd.to_numeric(mm.lon_x) - mm.lon_y).abs())
print("COORDS research vs registry: sensors", len(mm), "| identical (<1e-4 deg)", int((dd < 1e-4).sum()), "| max diff deg", round(dd.max(), 5))
# Missing gap days in research
allh = pd.date_range("2026-08-01", "2026-11-30 23:00", freq="h", tz="UTC"); have = set(R.ts)
print("RESEARCH hours with no reading:", sum(h not in have for h in allh))
# wind
W = pd.read_pickle(f"{D}/research_wind_data.pkl"); W.columns = ["t", "aws", "ws", "wd"]; W["ws"] = pd.to_numeric(W.ws, errors="coerce"); W["wd"] = pd.to_numeric(W.wd, errors="coerce")
print("WIND (research AWS): rows", len(W), "| stations", W.aws.nunique(), "| speed p50/p99/max", W.ws.quantile([.5, .99]).round(2).tolist(), W.ws.max(), "| dir range", W.wd.min(), W.wd.max())
