"""C6 data loading (read-only) -- builds in-memory wide hourly matrices from the immutable G2 snapshot."""
import hashlib
import numpy as np
import pandas as pd

SNAP = "/Users/manishsv/.claude/jobs/8ad4875a/tmp/aq-snap-v2-post-recovery-20261220"
G2 = f"{SNAP}/G2_sensor_hour.parquet"
COLS = ["sensor_id", "hour_utc", "y_pm25", "y_pm10", "qa_pm25", "qa_flags", "sen_network", "sen_humidity_pct",
        "sen_temperature_c", "sen_nearest_ref", "sen_nearest_ref_km", "reg_cams_pm25", "atm_t2m_c", "atm_rh2m_pct"]


def sha_from_sums(name):
    for line in open(f"{SNAP}/SHA256SUMS"):
        h, f = line.split()
        if f == name:
            return h
    return None


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load():
    d = pd.read_parquet(G2, columns=COLS)
    idx = pd.date_range("2026-08-01", "2026-11-30 23:00", freq="h", tz="UTC")
    meta = d.groupby("sensor_id").agg(net=("sen_network", "first"), ref=("sen_nearest_ref", "first"),
                                      ref_km=("sen_nearest_ref_km", "first"))
    def wide(col, nets):
        x = d[d.sen_network.isin(nets)].pivot_table(index="hour_utc", columns="sensor_id", values=col, aggfunc="first")
        return x.reindex(idx)
    lc = ["airveda", "aurassure"]
    X = wide("y_pm25", lc)
    q = d[d.sen_network.isin(lc)].pivot_table(index="hour_utc", columns="sensor_id", values="qa_pm25", aggfunc="first").reindex(idx)
    ok = (q == "ok") & X.notna()
    W = {"X": X, "ok": ok, "PM10": wide("y_pm10", lc), "RH": wide("sen_humidity_pct", lc),
         "TEMP": wide("sen_temperature_c", lc), "CPCB": wide("y_pm25", ["caaqms"])}
    cq = d[d.sen_network == "caaqms"].pivot_table(index="hour_utc", columns="sensor_id", values="qa_pm25", aggfunc="first").reindex(idx)
    W["CPCB"] = W["CPCB"].where(cq == "ok")
    for k in ("PM10", "RH", "TEMP"):
        W[k] = W[k].reindex(columns=X.columns)
    ctx = d.groupby("hour_utc")[["reg_cams_pm25", "atm_t2m_c", "atm_rh2m_pct"]].median().reindex(idx)
    W["CAMS"] = ctx.reg_cams_pm25; W["ERA5_T"] = ctx.atm_t2m_c; W["ERA5_RH"] = ctx.atm_rh2m_pct
    W["net"] = meta.net.reindex(X.columns); W["meta"] = meta
    flags = d[d.sen_network.isin(lc)].groupby("sensor_id").agg(
        n=("y_pm25", "count"), bad=("qa_pm25", lambda s: s.isin(["suspect", "reject"]).mean()),
        frozen=("qa_flags", lambda s: s.str.contains("pm25:frozen").sum()),
        oor=("qa_flags", lambda s: s.str.contains("pm25:out_of_range").sum()),
        pm10cap=("qa_flags", lambda s: s.str.contains("pm10:at_cap").sum()),
        rhcap=("qa_flags", lambda s: s.str.contains("humidity:at_cap").sum()),
        repeat=("qa_flags", lambda s: s.str.contains("pm25:repeat").sum()))
    W["flags"] = flags
    W["qa_flags_wide"] = d[d.sen_network.isin(lc)].pivot_table(index="hour_utc", columns="sensor_id", values="qa_flags", aggfunc="first").reindex(idx)
    return W


def clean_sensors(flags, max_bad=0.08, min_n=700):
    """Sensors believed clean: <8% suspect/reject PM2.5 hours, no PM2.5 frozen/out-of-range QA flag, >=700 h."""
    c = flags[(flags.bad < max_bad) & (flags.frozen == 0) & (flags.oor == 0) & (flags.n >= min_n)]
    return sorted(c.index)


def pop_hash(ids):
    h = hashlib.sha256()
    for r in sorted(map(str, ids)):
        h.update(r.encode()); h.update(b"\n")
    return "sha256:" + h.hexdigest()
