import gzip, json, sys, math
import pandas as pd, numpy as np
from shapely.geometry import shape, Point
D = sys.argv[1]
df = pd.read_pickle(D + "/readings.pkl"); S = pd.read_csv(D + "/sensors.csv", index_col=0)
# co-located group
g = S.groupby([S.lat.round(4), S.lon.round(4)]).filter(lambda x: len(x) > 1)
print("CO-LOCATED sensors:\n", g[["origin","n","first","last","ward"]].to_string())
ids = list(g.index); sub = df[df.sensor.isin(ids)].pivot_table(index="ts", columns="sensor", values="pm25")
print("  pairwise share of hours with identical pm25:"); 
for i in range(len(ids)):
    for j in range(i+1, len(ids)):
        a, b = ids[i], ids[j]
        if a in sub and b in sub:
            both = sub[[a,b]].dropna()
            if len(both): print("   ", a[-14:], b[-14:], "overlap", len(both), "identical", round((both[a]==both[b]).mean(),3))
# identical across sensors (not co-located)
k = df.dropna(subset=["pm25"]).groupby(["t","pm25","pm10","temperature"]).sensor.apply(lambda s: tuple(sorted(s)))
k = k[k.apply(len) > 1]; pairs = k.value_counts().head(8); print("TOP identical-reading sensor sets:", pairs.to_dict())
# moved sensor
m = df.groupby("sensor").lat.nunique(); mv = m[m>1].index.tolist(); print("MOVED", mv, df[df.sensor.isin(mv)].groupby(["sensor", df.lat.round(4), df.lon.round(4)]).size().to_dict())
# wind: identical across sensors in the same hour?
w = df.dropna(subset=["wind_speed"]); per = w.groupby("t").wind_speed.nunique(); cnt = w.groupby("t").wind_speed.size()
print("WIND distinct values per hour / sensors with wind per hour (median):", per.median(), "/", cnt.median())
wd = w.groupby(["t","wind_speed","wind_dir"]).sensor.nunique(); print("WIND (speed,dir) shared by >1 sensor same hour: share of readings", round((w.merge(wd.rename("k").reset_index(), on=["t","wind_speed","wind_dir"]).k > 1).mean(), 3))
# CPCB vs nearest low-cost (within 2 km), Oct-Nov
def km(a, b, c, d): return 6371*2*math.asin(math.sqrt(math.sin(math.radians(c-a)/2)**2 + math.cos(math.radians(a))*math.cos(math.radians(c))*math.sin(math.radians(d-b)/2)**2))
P = df.pivot_table(index="ts", columns="sensor", values="pm25")
for c in S[S.origin=="caaqms"].index:
    near = sorted(((km(S.lat[c], S.lon[c], S.lat[o], S.lon[o]), o) for o in S.index if S.origin[o] not in ("caaqms",)), key=lambda x: x[0])[:3]
    for d, o in near:
        both = P[[c, o]].dropna()
        if len(both) < 50: print("  CPCB", c[-28:], "vs", S.origin[o], o[-10:], f"{d:.1f} km: overlap {len(both)}"); continue
        r = both[c].corr(both[o]); bias = (both[o]-both[c]).median(); ratio = (both[o]/both[c].clip(lower=1)).median()
        print("  CPCB", c[-28:], "vs", S.origin[o], o[-10:], f"{d:.1f} km | n {len(both)} | r {r:.2f} | median diff {bias:.1f} | median ratio {ratio:.2f}")
# wards
W = []
for l in gzip.open(D + "/geo.ward.jsonl.gz", "rt"):
    if not l.startswith("{"): continue
    r = json.loads(l.replace("\\\\", "\\")); o = r["o"]
    try: geom = shape(o["boundary"]) if o.get("boundary") else None
    except Exception as e: geom = None
    W.append(dict(id=r["_id"], name=o.get("name"), no=o.get("ward_no"), geom=geom, valid=geom.is_valid if geom else None))
W = pd.DataFrame(W); print("WARDS", len(W), "| test:", W[W.id.str.contains("test")].id.tolist(), "| no geometry:", W.geom.isna().sum(), "| invalid:", int((W.valid == False).sum()), "| ward_no present:", W.no.notna().sum())
print("  names sample:", W.name.head(6).tolist())
W = W[~W.id.str.contains("test") & W.geom.notna()]
from shapely.ops import unary_union
U = unary_union([gg.buffer(0) for gg in W.geom]); print("  union bounds", [round(x,3) for x in U.bounds], "| area km2 ~", round(U.area*111*111*math.cos(math.radians(26.45)),0))
def ward_of(la, lo):
    p = Point(lo, la)
    for _, r in W.iterrows():
        if r.geom.buffer(0).contains(p): return r["name"]
    return None
S["ward_pip"] = [ward_of(la, lo) for la, lo in zip(S.lat, S.lon)]
print("SENSORS inside a ward polygon:", S.ward_pip.notna().sum(), "of", len(S))
t = S.dropna(subset=["ward"]); t = t[t.ward_pip.notna()]
norm = lambda x: str(x).lower().replace("ward","").strip()
print("  sensors with both ward text and polygon:", len(t), "| text matches polygon name:", int(sum(norm(a) in norm(b) or norm(b) in norm(a) for a, b in zip(t.ward, t.ward_pip))))
print("  examples:", list(zip(t.ward.head(5), t.ward_pip.head(5))))
S.to_csv(D + "/sensors.csv")
