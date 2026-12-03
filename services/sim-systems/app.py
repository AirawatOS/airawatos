#!/usr/bin/env python3
"""sim-systems — SIMULATED ENTERPRISE SYSTEMS for development and staging (ADR-0161). One dependency-free service
hosts every simulated system from a DECLARATIVE definition (systems/<name>.json): its entities, the operations it
offers (method + path, list/get/create/update), a seed recipe for synthetic data, allowed state transitions and a
fault profile. Each system keeps its OWN state (a JSON file under DATA_DIR), never AirawatOS records. AirawatOS
reaches it only through connectors and the broker's governed egress — exactly like a real system — so replacing a
simulator with the real system changes a connector's address and credentials, nothing else.

Behaves like a real system on purpose:
  - API key per system (Authorization: Bearer …) when SIM_KEY_<SYSTEM> is set
  - paging: ?limit=&cursor= → {"items": [...], "next_cursor": ..., "total": n}
  - writes honour Idempotency-Key (replay → same response + Idempotent-Replayed: true; same key, other body → 409);
    operations may REQUIRE a key (428 without one); idempotent creates dedupe on a natural key
  - state transitions are checked (409 on a transition the system does not allow)
  - faults: latency, error rate (503), timeouts (504 after TIMEOUT_S), partial pages, duplicated list items —
    from the system's profile, changeable at POST /_admin/<system>/faults (admin key), or forced per request
    with header X-Sim-Fault: error|timeout|partial|duplicate|none (development/testing)
ENDPOINTS: GET /healthz · GET / (systems) · GET /<system> (its contract) · the system's operations · POST /_admin/<system>/reset
SYNTHETIC DATA ONLY — never deploy where real personal data is allowed."""
import base64, hashlib, json, os, random, re, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("PORT", "8120"))
SYSTEMS_DIR = os.environ.get("SYSTEMS_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "systems"))
DATA_DIR = os.environ.get("DATA_DIR", "/data")
ADMIN_KEY = os.environ.get("SIM_ADMIN_KEY", "")
TIMEOUT_S = float(os.environ.get("SIM_TIMEOUT_S", "20"))
MAX_PAGE = 200


# ---- seed generation (generic primitives; no per-system code) ------------------------------------------------
def _gen_value(spec, rng, ctx):
    """One field from a primitive. ctx: {"n": index, "row": row so far, "parent": parent row, "db": tables}."""
    if not isinstance(spec, dict):
        return spec
    k, v = next(iter(spec.items()))
    if k == "seq":
        return v.format(n=ctx["n"] + 1)
    if k == "choice":
        return rng.choice(v)
    if k == "weighted":
        r, acc = rng.random() * sum(v.values()), 0.0
        for val, w in v.items():
            acc += w
            if r <= acc:
                return val
        return list(v)[-1]
    if k == "int":
        return rng.randint(v[0], v[1])
    if k == "float":
        return round(rng.uniform(v[0], v[1]), v[2] if len(v) > 2 else 2)
    if k == "parent":
        return (ctx.get("parent") or {}).get(v)
    if k == "field":
        return ctx["row"].get(v)
    if k == "ref":                                   # {"ref": {"entity": e, "field": f, "where": {col: "$parent.x"}}}
        rows = ctx["db"].get(v["entity"], [])
        for col, want in (v.get("where") or {}).items():
            want = _resolve(want, ctx)
            rows = [r for r in rows if r.get(col) == want] or rows
        return rng.choice(rows)[v["field"]] if rows else None
    if k == "classify":                              # {"classify": {"field": "$row.mark", "bands": [[90,"A"],...]}}
        x = _resolve(v["field"], ctx)
        for lo, label in v["bands"]:
            if x is not None and x >= lo:
                return label
        return v["bands"][-1][1]
    if k == "pct_of":                                # {"pct_of": ["$row.held", "$row.pct"]}
        a, p = _resolve(v[0], ctx), _resolve(v[1], ctx)
        return int(round((a or 0) * (p or 0) / 100.0))
    if k == "date_in":                               # {"date_in": ["2026-09-01", "2026-12-15"]}
        t0 = time.mktime(time.strptime(v[0], "%Y-%m-%d")); t1 = time.mktime(time.strptime(v[1], "%Y-%m-%d"))
        return time.strftime("%Y-%m-%d", time.localtime(rng.uniform(t0, t1)))
    raise ValueError("unknown seed primitive %r" % k)


def _resolve(x, ctx):
    if isinstance(x, str) and x.startswith("$row."):
        return ctx["row"].get(x[5:])
    if isinstance(x, str) and x.startswith("$parent."):
        return (ctx.get("parent") or {}).get(x[8:])
    return x


def _seed(defn):
    """Build the initial tables from the definition's seed recipe (deterministic for a given seed)."""
    rng = random.Random(defn.get("seed", {}).get("random_seed", 42))
    db = {e: [] for e in defn["entities"]}
    names = defn.get("seed", {}).get("people", {})
    for step in defn.get("seed", {}).get("steps", []):
        ent = step["entity"]
        if "rows" in step:                           # static rows
            db[ent].extend(dict(r) for r in step["rows"]); continue
        parents = db[step["for_each"]] if step.get("for_each") else [None]
        n = len(db[ent])
        for parent in parents:
            count = step.get("count", 1) if not step.get("per") else rng.randint(*step["per"])
            for _ in range(count):
                row, ctx = {}, {"n": n, "parent": parent, "db": db}
                ctx["row"] = row
                for f, spec in step["fields"].items():
                    if isinstance(spec, dict) and "person" in spec:      # aligned English/Arabic names
                        g = row.get(spec["person"].get("gender_field", "gender")) or rng.choice(["F", "M"])
                        first = rng.choice(names.get("first_" + g, [["Sam", "سام"]]))
                        last = rng.choice(names.get("last", [["Lee", "لي"]]))
                        row[f + "_en"] = "%s %s" % (first[0], last[0]); row[f + "_ar"] = "%s %s" % (first[1], last[1])
                    else:
                        row[f] = _gen_value(spec, rng, ctx)
                db[ent].append(row); n += 1
    return db


# ---- systems --------------------------------------------------------------------------------------------------
class System:
    def __init__(self, defn):
        self.defn = defn
        self.name = defn["system"]
        self.lock = threading.Lock()
        self.dir = os.path.join(DATA_DIR, self.name)
        os.makedirs(self.dir, exist_ok=True)
        self.state_path = os.path.join(self.dir, "state.json")
        self.faults = dict(defn.get("faults") or {})
        self.ops = []
        for op in defn["operations"]:
            rx = "^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", op["path"]) + "$"
            self.ops.append((op, re.compile(rx)))
        self._load()

    def _load(self):
        if os.path.exists(self.state_path):
            with open(self.state_path) as f:
                st = json.load(f)
            self.db, self.idem = st["db"], st.get("idem", {})
        else:
            self.db, self.idem = _seed(self.defn), {}
            self._save()

    def _save(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"db": self.db, "idem": self.idem}, f, ensure_ascii=False)
        os.replace(tmp, self.state_path)

    def reset(self):
        with self.lock:
            self.db, self.idem = _seed(self.defn), {}
            self._save()

    def key_of(self, entity):
        return self.defn["entities"][entity]["key"]

    def contract(self):
        return {"system": self.name, "title": self.defn.get("title"), "simulated": True,
                "entities": {e: {"key": d["key"], "fields": d.get("fields", {}), "count": len(self.db.get(e, []))}
                             for e, d in self.defn["entities"].items()},
                "operations": [{k: op.get(k) for k in ("name", "method", "path", "kind", "entity", "filters",
                                                       "idempotent", "requires_idempotency_key", "side_effect")
                                if op.get(k) is not None} for op, _ in self.ops],
                "faults": self.faults}


def load_systems():
    out = {}
    for fn in sorted(os.listdir(SYSTEMS_DIR)):
        if fn.endswith(".json"):
            with open(os.path.join(SYSTEMS_DIR, fn), encoding="utf-8") as f:
                d = json.load(f)
            out[d["system"]] = System(d)
    return out


SYSTEMS = {}


def _cursor(n):
    return base64.urlsafe_b64encode(str(n).encode()).decode().rstrip("=")


def _uncursor(c):
    try:
        return int(base64.urlsafe_b64decode(c + "=" * (-len(c) % 4)).decode())
    except Exception:
        return 0


class H(BaseHTTPRequestHandler):
    server_version = "sim-systems/0.1"

    def log_message(self, fmt, *a):
        print("[sim] %s %s" % (self.command, self.path.split("?")[0]), flush=True)

    def _send(self, code, body, headers=None):
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Simulated-System", "true")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(raw)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1_000_000:
            raise ValueError("body too large")
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def do_GET(self): self._route("GET")
    def do_POST(self): self._route("POST")
    def do_PATCH(self): self._route("PATCH")
    def do_PUT(self): self._route("PUT")

    def _route(self, method):
        u = urlparse(self.path); parts = [p for p in u.path.split("/") if p]
        if u.path == "/healthz":
            return self._send(200, {"ok": True, "systems": sorted(SYSTEMS)})
        if not parts:
            return self._send(200, {"simulated": True, "systems": {n: s.defn.get("title") for n, s in SYSTEMS.items()}})
        if parts[0] == "_admin":
            return self._admin(method, parts[1:])
        sysm = SYSTEMS.get(parts[0])
        if not sysm:
            return self._send(404, {"error": "no such system"})
        want = os.environ.get("SIM_KEY_" + sysm.name.upper().replace("-", "_"), "")
        if want and self.headers.get("Authorization", "") != "Bearer " + want:
            return self._send(401, {"error": "invalid or missing API key"})
        sub = "/" + "/".join(parts[1:])
        if sub == "/" and method == "GET":
            return self._send(200, sysm.contract())
        for op, rx in sysm.ops:
            m = rx.match(sub)
            if m and op["method"] == method:
                return self._fault_then(sysm, op, m.groupdict(), parse_qs(u.query), method)
        return self._send(404, {"error": "no such operation", "path": sub})

    # -- faults -------------------------------------------------------------------------------------------------
    def _fault_then(self, sysm, op, params, q, method):
        f = sysm.faults; forced = (self.headers.get("X-Sim-Fault") or "").lower()
        lat = f.get("latency_ms") or [0, 0]
        if lat[1] > 0:
            time.sleep(random.uniform(lat[0], lat[1]) / 1000.0)
        if forced == "error" or (not forced and random.random() < f.get("error_rate", 0)):
            return self._send(503, {"error": "service unavailable (simulated)"}, {"Retry-After": "1"})
        if forced == "timeout" or (not forced and random.random() < f.get("timeout_rate", 0)):
            time.sleep(TIMEOUT_S)
            return self._send(504, {"error": "upstream timeout (simulated)"})
        try:
            return self._operate(sysm, op, params, q, method, forced)
        except ValueError as e:
            return self._send(400, {"error": str(e)})

    # -- operations ---------------------------------------------------------------------------------------------
    def _operate(self, sysm, op, params, q, method, forced):
        ent, kind = op.get("entity"), op["kind"]
        rows = sysm.db.get(ent, [])
        if kind == "get":
            key = op.get("by") or sysm.key_of(ent)               # the path parameter is named after the lookup field
            hit = next((r for r in rows if str(r.get(key)) == params.get(key)), None)
            return self._send(200, hit) if hit else self._send(404, {"error": "%s not found" % ent})
        if kind == "list":
            out = rows
            for col, pname in (op.get("match") or {}).items():            # path parameters → equality
                out = [r for r in out if str(r.get(col)) == params.get(pname)]
            for col in op.get("filters") or []:                          # query filters → equality / contains (names)
                vals = q.get(col)
                if vals:
                    v = vals[0]
                    out = [r for r in out if (v.lower() in str(r.get(col + "_en", "")).lower() or v in str(r.get(col + "_ar", "")))
                           ] if col in (op.get("text_filters") or []) else [r for r in out if str(r.get(col)) == v]
            limit = max(1, min(int((q.get("limit") or [50])[0]), MAX_PAGE))
            start = _uncursor((q.get("cursor") or [""])[0]) if q.get("cursor") else 0
            page = out[start:start + limit]
            if forced == "partial" or (not forced and page and random.random() < sysm.faults.get("partial_page_rate", 0)):
                page = page[: max(1, len(page) // 2)]                    # fewer items, cursor still points on
            if forced == "duplicate" or (not forced and page and random.random() < sysm.faults.get("duplicate_rate", 0)):
                page = page + page[:1]
            nxt = _cursor(start + limit) if start + limit < len(out) else None
            return self._send(200, {"items": page, "next_cursor": nxt, "total": len(out)})
        if kind in ("create", "update"):
            return self._write(sysm, op, params, method)
        return self._send(500, {"error": "unknown operation kind"})

    def _write(self, sysm, op, params, method):
        body = self._body()
        ikey = self.headers.get("Idempotency-Key")
        if op.get("requires_idempotency_key") and not ikey:
            return self._send(428, {"error": "this operation requires an Idempotency-Key header"})
        bhash = hashlib.sha256(json.dumps([op["name"], params, body], sort_keys=True).encode()).hexdigest()
        with sysm.lock:
            if ikey:
                prev = sysm.idem.get(op["name"] + ":" + ikey)
                if prev:
                    if prev["hash"] != bhash:
                        return self._send(409, {"error": "Idempotency-Key reused with a different request"})
                    return self._send(prev["code"], prev["body"], {"Idempotent-Replayed": "true"})
            code, out = (self._create if op["kind"] == "create" else self._update)(sysm, op, params, body)
            if ikey and code < 500:
                sysm.idem[op["name"] + ":" + ikey] = {"hash": bhash, "code": code, "body": out}
            if code < 300:
                sysm._save()
        return self._send(code, out)

    def _create(self, sysm, op, params, body):
        ent = op["entity"]; spec = sysm.defn["entities"][ent]; rows = sysm.db.setdefault(ent, [])
        row = {k: v for k, v in body.items() if k in spec.get("fields", {})}
        missing = [f for f in spec.get("required", []) if row.get(f) in (None, "")]
        if missing:
            return 422, {"error": "missing fields", "fields": missing}
        nk = op.get("natural_key")
        if nk:                                                           # an idempotent create dedupes on its natural key
            same = next((r for r in rows if all(str(r.get(f)) == str(row.get(f)) for f in nk)), None)
            if same:
                return 200, same
        key = spec["key"]
        if not row.get(key):
            row[key] = "%s-%06d" % (spec.get("prefix", ent[:3].upper()), len(rows) + 1)
        for f, v in (op.get("defaults") or {}).items():
            row.setdefault(f, v)
        row["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        rows.append(row)
        return 201, row

    def _update(self, sysm, op, params, body):
        ent = op["entity"]; key = sysm.key_of(ent)
        row = next((r for r in sysm.db.get(ent, []) if str(r.get(key)) == params.get(key)), None)
        if not row:
            return 404, {"error": "%s not found" % ent}
        changes = {k: v for k, v in body.items() if k in (op.get("fields") or [])}
        if not changes:
            return 422, {"error": "nothing to change", "allowed": op.get("fields") or []}
        for f, allowed in (op.get("transitions") or {}).items():
            if f in changes and changes[f] not in allowed.get(str(row.get(f)), []):
                return 409, {"error": "%s cannot change from %s to %s" % (f, row.get(f), changes[f]),
                             "allowed": allowed.get(str(row.get(f)), [])}
        row.update(changes); row["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return 200, row

    # -- admin --------------------------------------------------------------------------------------------------
    def _admin(self, method, parts):
        if not ADMIN_KEY or self.headers.get("Authorization", "") != "Bearer " + ADMIN_KEY:
            return self._send(401, {"error": "admin key required"})
        sysm = SYSTEMS.get(parts[0]) if parts else None
        if not sysm or len(parts) < 2 or method != "POST":
            return self._send(404, {"error": "POST /_admin/<system>/faults|reset"})
        if parts[1] == "faults":
            b = self._body()
            sysm.faults.update({k: v for k, v in b.items() if k in ("latency_ms", "error_rate", "timeout_rate",
                                                                    "partial_page_rate", "duplicate_rate")})
            return self._send(200, {"faults": sysm.faults})
        if parts[1] == "reset":
            sysm.reset(); return self._send(200, {"reset": True})
        return self._send(404, {"error": "unknown admin action"})


def main():
    SYSTEMS.update(load_systems())
    print("[sim] simulated systems on :%d — %s (SYNTHETIC DATA ONLY)" % (PORT, ", ".join(sorted(SYSTEMS))), flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
