"""Completeness matrix: registry (UTC-hour windows) vs research workbook (IST clock-hour windows, aligned approximately:
research window [h:30, h+1:30) UTC ↔ registry window [h, h+1) UTC — labelled APPROXIMATE, never treated as identical)."""
import sys, pandas as pd, numpy as np
D, OUT = sys.argv[1], sys.argv[2]
G = pd.read_pickle(f"{D}/readings.pkl"); G["sid"] = G.sensor.str.replace("idss-", "", regex=False).str.lower()
G = G[G.pm25.notna()]
R = pd.read_pickle(f"{D}/research_hourly_pm_readings.pkl"); R.columns = ["hour_ist", "sid", "pm25", "event"]
R["sid"] = R.sid.astype(str).str.lower(); R["pm25"] = pd.to_numeric(R.pm25, errors="coerce"); R = R[R.pm25.notna()]
R["win_start_utc"] = pd.to_datetime(R.hour_ist).dt.tz_localize("Asia/Kolkata").dt.tz_convert("UTC")
R["approx_reg_hour"] = (R.win_start_utc - pd.Timedelta(minutes=30)).astype("datetime64[ns, UTC]")
G["hour"] = G.ts.astype("datetime64[ns, UTC]")
net = pd.concat([G.groupby("sid").origin.first()])
M = pd.MultiIndex.from_product([sorted(set(G.sid) | set(R.sid)), pd.date_range("2026-08-01", "2026-11-30 23:00", freq="h", tz="UTC")], names=["sid", "hour"])
F = pd.DataFrame(index=M).reset_index()
F["in_registry"] = F.set_index(["sid", "hour"]).index.isin(G.set_index(["sid", "hour"]).index)
F["in_research"] = F.set_index(["sid", "hour"]).index.isin(R.set_index(["sid", "approx_reg_hour"]).index)
F["network"] = F.sid.map(net).fillna("not_in_registry")
F["day"] = F.hour.dt.strftime("%Y-%m-%d")
F["status"] = np.select([F.in_registry & F.in_research, F.in_research & ~F.in_registry, F.in_registry & ~F.in_research], ["both", "research_only", "registry_only"], "neither")
F.to_parquet(f"{OUT}/completeness_sensor_hour.parquet", index=False)
day = F.groupby(["network", "sid", "day"]).status.value_counts().unstack(fill_value=0).reset_index()
day.to_csv(f"{OUT}/completeness_sensor_day.csv", index=False)
print("STATUS totals:", F.status.value_counts().to_dict())
nd = F[F.status != "neither"].groupby(["network", F.hour.dt.strftime("%m")]).status.value_counts().unstack(fill_value=0)
print("BY NETWORK × MONTH (sensor-hours):\n", nd.to_string())
# missing periods: runs of research_only per sensor (≥ 6 h) — where research proves data existed
ro = F[F.status == "research_only"].sort_values(["sid", "hour"])
ro["gap"] = ro.groupby("sid").hour.diff() != pd.Timedelta(hours=1)
ro["run"] = ro.gap.cumsum()
runs = ro.groupby("run").agg(sid=("sid", "first"), network=("network", "first"), start=("hour", "min"), end=("hour", "max"), hours=("hour", "size"))
runs = runs[runs.hours >= 6].sort_values(["network", "start"])
runs.to_csv(f"{OUT}/missing_periods.csv", index=False)
print("MISSING PERIODS (research-only runs ≥6 h):", len(runs), "| hours", int(runs.hours.sum()))
print(runs.groupby("network").agg(periods=("hours", "size"), hours=("hours", "sum"), first=("start", "min"), last=("end", "max")).to_string())
# daily pattern for Airveda / Aurassure: share of research hours present in registry, by day
for n in ("airveda", "aurassure", "caaqms", "atmos"):
    x = F[(F.network == n) & F.in_research].groupby("day").in_registry.mean()
    lows = x[x < 0.5]
    print(f"{n}: days where <50% of research sensor-hours are in the registry: {len(lows)} | first {lows.index.min() if len(lows) else '-'} | last {lows.index.max() if len(lows) else '-'}")
# hour-of-day pattern for registry-missing (research-only) — a time-window bug would show at day edges
h = F[F.status == "research_only"].hour.dt.hour.value_counts().sort_index()
print("research-only by UTC hour:", h.to_dict())
# Aurassure partial days: is the gap whole-sensor-day or scattered hours?
a = day[(day.network == "aurassure")].copy(); a["tot"] = a[["both", "research_only"]].sum(1) if "research_only" in a else 0
part = a[(a.get("research_only", 0) > 0) & (a.get("both", 0) > 0)]; whole = a[(a.get("research_only", 0) > 0) & (a.get("both", 0) == 0)]
print("aurassure sensor-days with research-only hours: partial", len(part), "| whole-day missing", len(whole))
