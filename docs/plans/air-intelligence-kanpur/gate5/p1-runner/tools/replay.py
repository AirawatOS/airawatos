"""Replay the immutable snapshot through the runner, hour by hour, via the real file interface.

Stream (simulated registry): readings from G2_sensor_hour.parquet with stored_at = observed_at + 1h25m (low-cost)
or + 1h20m (CPCB); CAMS city value (median over the snapshot's per-sensor CAMS cell values = one value per hour) with
stored_at = hour + 10 min. The stream starts on the warm-up start (7 Oct). Each run at HH:30 gets readings.csv with
the last 21 days, PLUS rows stored up to 2 h after now (the runner must drop them: this exercises its availability
filter), cams.csv likewise, and now.txt.

Usage: python tools/replay.py --snap DIR --work DIR --out DIR --runs-from 2026-10-15T00:30Z --runs-to 2026-11-30T23:30Z
       [--start-hour 2026-10-15T00:00Z]"""
import argparse, json, os, sys, time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from p1runner.runner import Runner  # noqa: E402

LC_DELAY = pd.Timedelta(minutes=85); CP_DELAY = pd.Timedelta(minutes=80); CAMS_DELAY = pd.Timedelta(minutes=10)


def build_stream(snap, warm_start="2026-10-07"):
    g = pd.read_parquet(f"{snap}/G2_sensor_hour.parquet", columns=["sensor_id", "hour_utc", "y_pm25", "sen_network", "reg_cams_pm25"])
    s = pd.read_parquet(f"{snap}/sensors.parquet", columns=["sensor_id", "lat", "lon"]).set_index("sensor_id")
    g = g[g.hour_utc >= pd.Timestamp(warm_start, tz="UTC")]
    r = pd.DataFrame({"sensor_id": g.sensor_id.values, "origin": g.sen_network.values,
                      "lat": s.lat.reindex(g.sensor_id).values, "lon": s.lon.reindex(g.sensor_id).values,
                      "observed_at": g.hour_utc.values, "pm25": g.y_pm25.values})
    r["observed_at"] = pd.to_datetime(r.observed_at, utc=True)
    r["stored_at"] = r.observed_at + pd.to_timedelta(np.where(r.origin == "caaqms", 80, 85), unit="min")
    c = g.groupby("hour_utc").reg_cams_pm25.median().rename("pm25").reset_index().rename(columns={"hour_utc": "hour"})
    c["stored_at"] = c.hour + CAMS_DELAY
    return r.sort_values(["observed_at", "sensor_id"]).reset_index(drop=True), c


def fmt(t):
    return t.dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def write_inputs(in_dir, R, C, now, window_days=21, future_h=2):
    os.makedirs(in_dir, exist_ok=True)
    lo = now - pd.Timedelta(days=window_days); hi = now + pd.Timedelta(hours=future_h)
    r = R[(R.observed_at >= lo) & (R.stored_at <= hi)].copy()
    r["observed_at"] = fmt(r.observed_at); r["stored_at"] = fmt(r.stored_at)
    r.to_csv(f"{in_dir}/readings.csv", index=False, float_format="%.6g")
    c = C[(C.hour >= lo) & (C.stored_at <= hi)].copy()
    c["hour"] = fmt(c.hour); c["stored_at"] = fmt(c.stored_at)
    c.to_csv(f"{in_dir}/cams.csv", index=False)
    open(f"{in_dir}/now.txt", "w").write(now.strftime("%Y-%m-%dT%H:%M:%SZ") + "\n")


def replay(snap, work, out, runs_from, runs_to, start_hour=None, log=print):
    if start_hour:
        os.environ["P1_START_HOUR"] = start_hour
    R, C = build_stream(snap)
    t0 = time.time(); n = 0
    for now in pd.date_range(runs_from, runs_to, freq="h"):
        write_inputs(f"{work}/in", R, C, now)
        s = Runner(f"{work}/in", out).run(); n += 1
        if s["refitted"] or n % 24 == 0:
            log(f"[{time.time() - t0:7.0f}s] {s['now']} lines={s['lines_written']} faults={s['fault_lines_written']} refit={s['refitted']} dropped_future={s['input']['readings_dropped_stored_after_cut']}")
    return R, C


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--snap", required=True); ap.add_argument("--work", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--runs-from", required=True); ap.add_argument("--runs-to", required=True); ap.add_argument("--start-hour")
    a = ap.parse_args()
    replay(a.snap, a.work, a.out, a.runs_from, a.runs_to, a.start_hour, log=lambda *x: print(*x, flush=True))
