import gzip, json, sys, collections
import pandas as pd, numpy as np
D = sys.argv[1]
rows = []
for l in gzip.open(D + "/air.sensor_reading.jsonl.gz", "rt"):
    if not l.startswith("{"): continue
    r = json.loads(l.replace("\\\\", "\\")); o = r["o"]; sp = o.get("space") or {}; pt = sp.get("point") or {}
    rows.append(dict(id=r["_id"], sensor=o.get("sensor_id"), origin=o.get("origin"), source=o.get("source"), src2=(o.get("prov") or {}).get("idss_source"),
        t=o.get("observed_at"), lat=pt.get("lat"), lon=pt.get("lon"), cen=sp.get("centroid"), h3=sp.get("h3"), ward=o.get("ward"), zone=o.get("zone"),
        samples=(o.get("prov") or {}).get("samples"), station=(o.get("prov") or {}).get("station"),
        **{k: o.get(k) for k in ("pm25","pm10","pm1","no2","o3","co","so2","nh3","temperature","humidity","pressure","wind_speed","wind_dir")}))
df = pd.DataFrame(rows)
print("ROWS", len(df), "| sources", df.source.value_counts(dropna=False).to_dict())
odd = df[df.source != "idss"]; print("NON-IDSS", odd[["id","t","pm25"]].to_string()[:600])
df = df[df.source == "idss"].copy()
df["ts"] = pd.to_datetime(df.t, utc=True)
print("TIME", df.ts.min(), df.ts.max(), "| on the hour:", (df.ts.dt.minute.eq(0) & df.ts.dt.second.eq(0)).mean().round(4), "| Z suffix:", df.t.str.endswith("Z").mean())
print("DUP sensor-hour:", df.duplicated(["sensor","t"]).sum(), "| dup ids:", df.id.duplicated().sum())
# coordinates
print("LAT", df.lat.min(), df.lat.max(), "LON", df.lon.min(), df.lon.max(), "| centroid==[lon,lat]:", np.mean([abs(c[0]-lo)<1e-3 and abs(c[1]-la)<1e-3 for c,la,lo in zip(df.cen, df.lat, df.lon) if c]).round(4))
# sensors
S = df.groupby("sensor").agg(origin=("origin","first"), n=("t","size"), first=("ts","min"), last=("ts","max"), lat=("lat","first"), lon=("lon","first"),
    nloc=("lat", lambda s: s.round(5).nunique()), ward=("ward","first"))
S["covg"] = S.n / 2928
print("SENSORS", len(S), "| by origin:", S.origin.value_counts().to_dict())
print("SENSORS moved location (>1 distinct lat):", (S.nloc > 1).sum())
print("COVERAGE by origin (share of 2,928 h): ", S.groupby("origin").covg.describe()[["count","min","25%","50%","75%","max"]].round(2).to_string())
# co-located sensors
loc = S.groupby([S.lat.round(4), S.lon.round(4)]).size(); print("CO-LOCATED groups (same coords to 4dp):", int((loc > 1).sum()), "covering", int(loc[loc>1].sum()), "sensors")
# by origin x month
df["month"] = df.ts.dt.strftime("%Y-%m")
print("ORIGIN x MONTH readings\n", df.pivot_table(index="origin", columns="month", values="id", aggfunc="count", fill_value=0).to_string())
print("ORIGIN x MONTH active sensors\n", df.pivot_table(index="origin", columns="month", values="sensor", aggfunc="nunique", fill_value=0).to_string())
# field availability by origin
F = ["pm25","pm10","pm1","no2","o3","co","so2","nh3","temperature","humidity","pressure","wind_speed","wind_dir"]
print("FIELD availability (% of readings) by origin\n", (df.groupby("origin")[F].apply(lambda g: g.notna().mean()*100)).round(0).astype(int).to_string())
print("RANGES by field (p1, p50, p99, max) per origin")
for f in F:
    g = df.groupby("origin")[f].quantile([0.01,0.5,0.99]).unstack().round(2); g["max"] = df.groupby("origin")[f].max()
    print(" ", f, g.dropna(how="all").to_dict("index"))
# diurnal check of timestamps (temperature peak hour, UTC)
t = df[df.temperature.notna()].groupby(df.ts.dt.hour).temperature.mean()
print("TEMPERATURE mean by UTC hour: peak at", int(t.idxmax()), "UTC, min at", int(t.idxmin()), "UTC |", t.round(1).to_dict())
p = df[df.pm25.notna()].groupby(df.ts.dt.hour).pm25.median(); print("PM2.5 median by UTC hour: max at", int(p.idxmax()), "min at", int(p.idxmin()))
# wind
w = df[df.wind_speed.notna()]; print("WIND speed p50/p99/max", w.wind_speed.quantile([.5,.99]).round(2).tolist(), w.wind_speed.max(), "| dir range", df.wind_dir.min(), df.wind_dir.max(), "| dir multiple of 22.5:", (df.wind_dir.dropna() % 22.5 == 0).mean().round(3))
# samples per hour
print("PROV.samples by origin", df.groupby("origin").samples.describe()[["mean","50%","max"]].round(1).to_dict("index"))
# frozen runs: same pm25 for >= 6 consecutive hours of a sensor
df = df.sort_values(["sensor","ts"])
def frozen(g, col="pm25", k=6):
    v = g[col].values; best = cur = 1
    for i in range(1, len(v)):
        cur = cur + 1 if (v[i] == v[i-1] and not np.isnan(v[i])) else 1; best = max(best, cur)
    return best
fr = df.groupby("sensor").apply(frozen, include_groups=False)
print("FROZEN pm25 longest identical run: sensors with >=6h:", int((fr >= 6).sum()), "| >=24h:", int((fr >= 24).sum()), "| max", int(fr.max()))
# exact duplicates across sensors (same hour, identical pm25+pm10+temperature)
k = df.dropna(subset=["pm25"]).groupby(["t","pm25","pm10","temperature"]).sensor.nunique()
print("IDENTICAL readings across different sensors (same hour, pm25+pm10+temp):", int((k > 1).sum()), "hour-groups")
# gaps: hours with zero readings
allh = pd.date_range("2026-08-01", "2026-11-30 23:00", freq="h", tz="UTC"); have = set(df.ts)
miss = [h for h in allh if h not in have]; print("HOURS with no reading at all:", len(miss), "| days:", sorted({h.strftime('%m-%d') for h in miss})[:40])
# ward text
print("WARD text present:", df.ward.notna().mean().round(3), "| distinct", df.ward.nunique(), "| zone distinct", df.zone.nunique())
# CPCB stations
c = S[S.origin == "caaqms"]; print("CPCB stations\n", c[["n","first","last","lat","lon","ward"]].to_string())
S.to_csv(D + "/sensors.csv"); df.to_parquet(D + "/readings.parquet") if False else df.to_pickle(D + "/readings.pkl")
