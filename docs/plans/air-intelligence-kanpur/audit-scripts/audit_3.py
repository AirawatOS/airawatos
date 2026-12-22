import gzip, json, sys, math, re
import pandas as pd, numpy as np
from shapely.geometry import shape, Point
D = sys.argv[1]
def load(name):
    out = []
    for l in gzip.open(f"{D}/{name}.jsonl.gz", "rt"):
        if l.startswith("{"): out.append(json.loads(l.replace("\\\\", "\\")))
    return out
# ward number check
W = [(r["o"].get("name"), r["o"].get("ward_no"), shape(r["o"]["boundary"]).buffer(0)) for r in load("geo.ward") if "test" not in r["_id"]]
S = pd.read_csv(D + "/sensors.csv", index_col=0)
def wno(la, lo):
    p = Point(lo, la)
    for n, no, g in W:
        if g.contains(p): return no
S["ward_no_pip"] = [wno(a, b) for a, b in zip(S.lat, S.lon)]
t = S.dropna(subset=["ward", "ward_no_pip"]); num = t.ward.str.extract(r"(\d+)")[0]
print("WARD number: text vs polygon ward_no agree", int((num == t.ward_no_pip.astype(str)).sum()), "of", len(t), "| sample", list(zip(t.ward.head(6), t.ward_no_pip.head(6))))
print("  ward_no values sample", sorted({str(no) for _, no, _ in W})[:12])
# ERA5 + CAMS
for name, fields in (("cell.boundary_layer", ["pblh_m","temperature_2m","humidity_2m"]), ("cell.cams", ["pm25","pm10","no2","o3","so2"])):
    R = load(name); rows = [dict(id=r["_id"], h3=(r["o"].get("cell_ref") or {}).get("h3_id"), t=r["o"].get("observed_at"), cen=(r["o"].get("cell_ref") or {}).get("centroid"), nat=r["o"].get("native_resolution_km"), method=r["o"].get("method"), **{f: r["o"].get(f) for f in fields}) for r in R]
    X = pd.DataFrame(rows); ser = X[X.id.str.contains("/series/")]; other = X[~X.id.str.contains("/series/")]
    print(f"{name}: total {len(X)} | series {len(ser)} | non-series {len(other)} {other.id.tolist()[:3]}")
    ser = ser.assign(ts=pd.to_datetime(ser.t, utc=True))
    print("  points", ser.h3.nunique(), "| hours", ser.ts.nunique(), "| range", ser.ts.min(), ser.ts.max(), "| dup point-hour", int(ser.duplicated(["h3","t"]).sum()), "| native km", ser.nat.unique().tolist(), "| method", ser.method.unique().tolist())
    cents = ser.drop_duplicates("h3").cen.tolist(); print("  sample point centroids [lon,lat]:", [[round(c[0],3), round(c[1],3)] for c in cents])
    for f in fields: print("   ", f, "null%", round(ser[f].isna().mean()*100,2), "| p1/p50/p99/max", ser[f].quantile([.01,.5,.99]).round(1).tolist(), ser[f].max())
    # spatial variance across the 9 points per hour (are they distinct?)
    f0 = fields[0]; sd = ser.groupby("t")[f0].agg(lambda s: s.nunique()); print(f"  distinct {f0} values across points per hour (median):", sd.median())
# fires
R = load("signal.fire"); F = pd.DataFrame([dict(id=r["_id"], sat=r["o"].get("satellite"), src=(r["o"].get("prov") or {}).get("firms_source"), t=r["o"].get("occurred_at"), lat=r["o"]["point"]["lat"], lon=r["o"]["point"]["lon"], frp=r["o"].get("frp_mw"), conf=r["o"].get("confidence"), dn=r["o"].get("daynight")) for r in R])
F["ts"] = pd.to_datetime(F.t, utc=True); F["month"] = F.ts.dt.strftime("%m")
print("FIRES", len(F), "| by source:", F.src.value_counts().to_dict())
keep = F[F.src.isin(["VIIRS_SNPP_SP","VIIRS_SNPP_NRT","VIIRS_NOAA20_NRT"])]
print("  analysis set (excl. test sets):", len(keep), "| by month x source\n", keep.pivot_table(index="month", columns="src", values="id", aggfunc="count", fill_value=0).to_string())
print("  daily count gaps (days with 0 detections) per month:", {m: int(31 - g.ts.dt.date.nunique()) for m, g in keep.groupby("month")})
last_snpp = keep[keep.sat == "N"].ts.max(); first_n20 = keep[keep.sat == "N20"].ts.min(); print("  last Suomi-NPP", last_snpp, "| first NOAA-20", first_n20)
print("  confidence:", keep.conf.value_counts().to_dict(), "| day/night", keep.dn.value_counts().to_dict())
print("  FRP MW p50/p90/p99/max", keep.frp.quantile([.5,.9,.99]).round(1).tolist(), keep.frp.max(), "| null", int(keep.frp.isna().sum()))
d = keep.apply(lambda r: 6371*2*math.asin(math.sqrt(math.sin(math.radians(r.lat-26.46)/2)**2+math.cos(math.radians(26.46))*math.cos(math.radians(r.lat))*math.sin(math.radians(r.lon-80.33)/2)**2)), axis=1)
b = keep.apply(lambda r: (math.degrees(math.atan2(math.radians(r.lon-80.33)*math.cos(math.radians(26.46)), math.radians(r.lat-26.46)))+360) % 360, axis=1)
print("  distance from Kanpur km: p10/p50/p90", d.quantile([.1,.5,.9]).round(0).tolist(), "| within 50 km:", int((d<50).sum()), "| within 100 km:", int((d<100).sum()))
sect = pd.cut(b, [0,45,90,135,180,225,270,315,360], labels=["N-NE","NE-E","E-SE","SE-S","S-SW","SW-W","W-NW","NW-N"], include_lowest=True)
print("  bearing from Kanpur:", sect.value_counts().sort_index().to_dict())
print("  spatial dupes (same sat, time, lat/lon 3dp):", int(keep.duplicated(["sat","t",keep.lat.round(3),keep.lon.round(3)]).sum()))
