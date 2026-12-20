import sys, pandas as pd, numpy as np
D = sys.argv[1]
R = pd.read_pickle(f"{D}/research_hourly_pm_readings.pkl"); R.columns = ["hour_ist", "sid", "pm25", "event"]; R["pm25"] = pd.to_numeric(R.pm25, errors="coerce")
R["ts"] = pd.to_datetime(R.hour_ist).dt.tz_localize("Asia/Kolkata").dt.tz_convert("UTC").astype("datetime64[ns, UTC]"); R["sid_n"] = R.sid.astype(str).str.lower()
G = pd.read_pickle(f"{D}/readings.pkl"); G["sid_n"] = G.sensor.str.replace("idss-", "", regex=False).str.lower(); G["ts"] = G.ts.astype("datetime64[ns, UTC]")
for name, off in (("registry hour = research start −30 min", -30), ("registry hour = research start +30 min", 30)):
    R2 = R.assign(ts=R.ts + pd.Timedelta(minutes=off)); b = R2.merge(G[["sid_n", "ts", "pm25", "origin", "samples"]], on=["sid_n", "ts"], suffixes=("_r", "_g")).dropna(subset=["pm25_r", "pm25_g"])
    d = b.pm25_g - b.pm25_r
    print(f"{name}: matched {len(b)} | r {b.pm25_r.corr(b.pm25_g):.3f} | identical ±0.05 {(d.abs()<=.05).mean():.3f} | within 10% {((d.abs()/b.pm25_r.clip(lower=1))<=.1).mean():.3f} | median diff {d.median():.2f}")
    for o, g in b.groupby("origin"):
        dd = g.pm25_g - g.pm25_r; print(f"    {o:9s} n {len(g):6d} r {g.pm25_r.corr(g.pm25_g):.3f} identical {(dd.abs()<=.05).mean():.3f} median diff {dd.median():.2f}")
# best alignment detail: coverage
R2 = R.assign(ts=R.ts - pd.Timedelta(minutes=30)); J = R2.merge(G[["sid_n", "ts", "pm25", "origin"]], on=["sid_n", "ts"], how="outer", indicator=True, suffixes=("_r","_g"))
print("ALIGN −30: both", int((J._merge=="both").sum()), "| research only", int((J._merge=="left_only").sum()), "| registry only", int((J._merge=="right_only").sum()))
ro = J[J._merge=="left_only"]; print("  research-only by month", ro.ts.dt.strftime("%m").value_counts().sort_index().to_dict())
gs = set(G.sid_n); print("  research-only rows for sensors absent from registry:", int((~ro.sid_n.isin(gs)).sum()))
# which origin for research-only (via sensor)
org = G.groupby("sid_n").origin.first(); print("  research-only by network:", ro.sid_n.map(org).fillna("not in registry").value_counts().to_dict())
rg = J[J._merge=="right_only"]; print("  registry-only by network:", rg.origin.value_counts().to_dict())
# airveda in Nov in research?
ro_av = R2[R2.sid_n.map(org) == "airveda"]; print("  research airveda rows by month:", ro_av.ts.dt.strftime("%m").value_counts().sort_index().to_dict())
cp = R2[R2.sid_n.map(org) == "caaqms"]; print("  research CPCB rows by month:", cp.ts.dt.strftime("%m").value_counts().sort_index().to_dict(), "| first", cp.ts.min())
# research daily gap days
have = set(R2.ts.dt.strftime("%m-%d")); alld = pd.date_range("2026-08-01", "2026-11-30").strftime("%m-%d"); print("  research days with no data:", [d for d in alld if d not in have])
print("  research pm25 range", R.pm25.min(), R.pm25.quantile(.5), R.pm25.max(), "| fractional values share", round((R.pm25 % 1 != 0).mean(), 3))
