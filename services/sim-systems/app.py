#!/usr/bin/env python3
"""sim-systems — SIMULATED ENTERPRISE SYSTEMS for development and staging (ADR-0161). One dependency-free service
hosts every simulated system from a DECLARATIVE definition (systems/<name>.json): its entities, the operations it
offers (method + path, list/get/create/update), a seed recipe for synthetic data, allowed state transitions and a
fault profile. Each system keeps its OWN state (a JSON file under DATA_DIR), never AirawatOS records. AirawatOS
reaches it only through connectors and the broker's governed egress — exactly like a real system — so replacing a
simulator with the real system changes a connector's address and credentials, nothing else.

Behaves like a real system on purpose:
  - API key per system (Authorization: Bearer …) when SIM_KEY_<SYSTEM> is set; a READ-ONLY key
    (SIM_KEY_<SYSTEM>_READONLY) may read but every write is refused 403 — the authorisation-failure case
  - paging: ?limit=&cursor= → {"items": [...], "next_cursor": ..., "total": n} — or the system's OWN style
    (S5 "format": page numbers, offsets, its own envelope, its own error body), like different vendors
  - writes honour Idempotency-Key (replay → same response + Idempotent-Replayed: true; same key, other body → 409);
    operations may REQUIRE a key (428 without one); idempotent creates dedupe on a natural key
  - state transitions are checked (409 on a transition the system does not allow)
  - S5: business rules on writes ("checks": e.g. amount ≤ the budget's available), effects on other rows ("effects":
    commit the budget), and writes that finish LATER ("completes_later": 202 now, done or failed after a delay)
  - faults: latency, error rate (503), timeouts (504 after TIMEOUT_S), partial pages, duplicated list items —
    from the system's profile, changeable at POST /_admin/<system>/faults (admin key), or forced per request
    with header X-Sim-Fault: error|timeout|partial|duplicate|forbidden|later-fail|none (development/testing)
ENDPOINTS: GET /healthz · GET / (systems) · GET /<system> (its contract) · the system's operations ·
POST /_admin/<system>/reset|faults|settle
SYNTHETIC DATA ONLY — never deploy where real personal data is allowed."""
import base64, calendar, hashlib, hmac, json, os, random, re, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("PORT", "8120"))
SYSTEMS_DIR = os.environ.get("SYSTEMS_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "systems"))
DATA_DIR = os.environ.get("DATA_DIR", "/data")
ADMIN_KEY = os.environ.get("SIM_ADMIN_KEY", "")
TIMEOUT_S = float(os.environ.get("SIM_TIMEOUT_S", "20"))
LATER_SCALE = float(os.environ.get("SIM_LATER_SCALE", "1"))   # scales "completes_later" delays (0 in tests)
# Separate INSTANCES per environment (ADR-0161 S5, owner 2026-12-07): SIM_INSTANCES="dev,staging" serves every system
# again under /<instance>/<system>/…, each with its OWN state (seeded from the same population) — like a vendor's
# separate sandbox per environment, so tests in one environment never change another's data. The unprefixed paths
# remain the shared default instance. Each environment's mapping (MAPPING_JSON) points at its own instance.
INSTANCE_NAMES = [x.strip() for x in os.environ.get("SIM_INSTANCES", "").split(",") if x.strip()]
MAX_PAGE = 200
DEFS = {}                                                    # system name → definition (for seeding across systems)
_SEEDED = {}                                                 # system name → its deterministic seed tables (cache)


# ---- seed generation (generic primitives; no per-system code) ------------------------------------------------
def _num(x):
    try:
        v = float(x) if ("." in str(x) or "e" in str(x).lower() or "n" in str(x).lower()) else int(x)
    except (TypeError, ValueError, OverflowError):
        return None
    return v if v == v and v not in (float("inf"), float("-inf")) else None     # NaN / ±inf are not numbers here


def _gen_value(spec, rng, ctx):
    """One field from a primitive. ctx: {"n": index, "row": row so far, "parent": parent row, "db": tables}."""
    if isinstance(spec, str):
        return _resolve(spec, ctx) if spec.startswith(("$row.", "$parent.")) else spec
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
                return _typed(val)
        return _typed(list(v)[-1])
    if k == "int":
        return rng.randint(v[0], v[1])
    if k == "float":
        return round(rng.uniform(v[0], v[1]), v[2] if len(v) > 2 else 2)
    if k == "parent":
        return (ctx.get("parent") or {}).get(v)
    if k == "field":
        return ctx["row"].get(v)
    if k == "ref":                                   # {"ref": {"entity": e, "field": f, "where": {col: "$parent.x"}, "system": s}}
        db = _seeded(v["system"]) if v.get("system") else ctx["db"]
        rows = db.get(v["entity"], [])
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
    if k == "mul":                                   # {"mul": [a, b, (decimals)]} — operands are values, "$…" or primitives
        a, b = _gen_value(v[0], rng, ctx), _gen_value(v[1], rng, ctx)
        r = (_num(a) or 0) * (_num(b) or 0)
        return round(r, v[2]) if len(v) > 2 else (int(round(r)) if float(r).is_integer() else round(r, 2))
    if k == "add":                                   # {"add": [a, b, …]}
        return round(sum((_num(_gen_value(x, rng, ctx)) or 0) for x in v), 2)
    if k == "template":                              # {"template": "PO-{year}-{n:05d}", "args": {"year": "$row.x"}}
        args = {a: _gen_value(s, rng, ctx) for a, s in (spec.get("args") or {}).items()}
        return v.format(n=ctx["n"] + 1, **args)
    if k == "map":                                   # {"map": ["$row.building", {"Engineering": "ENG", …}]}
        return v[1].get(str(_gen_value(v[0], rng, ctx)), v[2] if len(v) > 2 else None)
    if k == "add_time":                              # {"add_time": ["$row.start", {"minutes": 90}]} (ISO date or date-time)
        base, d = str(_gen_value(v[0], rng, ctx)), v[1]
        fmt = "%Y-%m-%dT%H:%M" if "T" in base else "%Y-%m-%d"
        t = calendar.timegm(time.strptime(base[:16] if "T" in base else base[:10], fmt))   # UTC: same seed on any host
        g = lambda u: _num(_gen_value(d.get(u, 0), rng, ctx)) or 0
        t += g("minutes") * 60 + g("hours") * 3600 + g("days") * 86400
        return time.strftime(fmt, time.gmtime(t))
    if k == "date_in":                               # {"date_in": ["2026-09-01", "2026-12-15", ("%d/%m/%Y")]}
        t0 = calendar.timegm(time.strptime(v[0], "%Y-%m-%d")); t1 = calendar.timegm(time.strptime(v[1], "%Y-%m-%d"))
        return time.strftime(v[2] if len(v) > 2 else "%Y-%m-%d", time.gmtime(rng.uniform(t0, t1)))   # UTC, host-independent
    raise ValueError("unknown seed primitive %r" % k)


def _typed(x):
    """weighted keys are strings in JSON; give numbers and booleans back their type."""
    if x in ("true", "false"):
        return x == "true"
    n = _num(x)
    return n if n is not None and str(x).lstrip("-").replace(".", "", 1).isdigit() else x


def _resolve(x, ctx):
    if isinstance(x, str) and x.startswith("$row."):
        return ctx["row"].get(x[5:])
    if isinstance(x, str) and x.startswith("$parent."):
        return (ctx.get("parent") or {}).get(x[8:])
    return x


def _seeded(name):
    """Another system's tables AS SEEDED (deterministic, independent of what has happened since) — so systems share
    one synthetic population: the SIS's students recur in Finance, the Library, …"""
    if name not in _SEEDED:
        _SEEDED[name] = _seed(DEFS[name])
    return _SEEDED[name]


def _seed(defn):
    """Build the initial tables from the definition's seed recipe (deterministic for a given seed)."""
    rng = random.Random(defn.get("seed", {}).get("random_seed", 42))
    db = {e: [] for e in defn["entities"]}
    names = defn.get("seed", {}).get("people") or \
        (DEFS.get(defn.get("seed", {}).get("people_from", ""), {}).get("seed", {}).get("people", {}))
    for step in defn.get("seed", {}).get("steps", []):
        if "aggregate" in step:                      # {"aggregate": {"entity","field","from","by","sum"}}: totals
            a = step["aggregate"]; tot = {}
            for r in db[a["from"]]:
                tot[r.get(a["by"])] = round(tot.get(r.get(a["by"]), 0) + (_num(r.get(a["sum"])) or 0), 2)
            for r in db[a["entity"]]:
                r[a["field"]] = tot.get(r.get(a.get("key", a["by"])), 0)
            continue
        ent = step["entity"]
        if "rows" in step:                           # static rows
            db[ent].extend(dict(r) for r in step["rows"]); continue
        src = step.get("for_each")
        if src and ":" in src:                       # "sis:student" — another system's seeded rows
            s, e = src.split(":", 1); parents = _seeded(s).get(e, [])
        else:
            parents = db[src] if src else [None]
        for col, allowed in (step.get("where") or {}).items():
            allowed = allowed if isinstance(allowed, list) else [allowed]
            parents = [p for p in parents if p and p.get(col) in allowed]
        for col, ref in (step.get("where_in") or {}).items():   # {"PONumber": "invoice.poNumber"}: only parents
            e, f = ref.split(".", 1); have = {r.get(f) for r in db.get(e, [])}   # that appear in a table so far
            parents = [p for p in parents if p and p.get(col) in have]
        if step.get("sample"):                       # a share of the parents, e.g. 0.4
            parents = [p for p in parents if rng.random() < step["sample"]]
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
                        sfx = spec["person"].get("suffixes", ["_en", "_ar"])
                        row[f + sfx[0]] = "%s %s" % (first[0], last[0]); row[f + sfx[1]] = "%s %s" % (first[1], last[1])
                    else:
                        row[f] = _gen_value(spec, rng, ctx)
                db[ent].append(row); n += 1
    return db


# ---- rules on writes (S5): checks, effects -------------------------------------------------------------------
def _operand(x, env):
    """A value in a check or effect: a literal, "$body.f", "$row.f" (the row being updated), "$<lookup>.f",
    "$params.f", or {"neg": x} / {"mul": [a, b]} / {"add": [a, b]}."""
    if isinstance(x, dict):
        k, v = next(iter(x.items()))
        if k == "neg":
            return -(_num(_operand(v, env)) or 0)
        if k == "mul":
            return round((_num(_operand(v[0], env)) or 0) * (_num(_operand(v[1], env)) or 0), 2)
        if k == "add":
            return round(sum((_num(_operand(a, env)) or 0) for a in v), 2)
        if k == "concat":                                  # {"concat": ["R-", "$row.demandId"]} — ids, receipt numbers
            return "".join("" if _operand(a, env) is None else str(_operand(a, env)) for a in v)
        if k == "choice":                                  # {"choice": ["online", "cash"]} — a simulated choice
            return random.choice(v)
        return x
    if isinstance(x, str) and x.startswith("$") and "." in x:
        src, f = x[1:].split(".", 1)
        row = env.get(src)
        return row.get(f) if isinstance(row, dict) else None
    return x


_CMP = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
        "==": lambda a, b: a == b, "!=": lambda a, b: a != b}


def _cond(c, env, sysm):
    """True when the condition holds. {"compare": [a, op, b]} · {"present": a} · {"in": [a, [..]]} ·
    {"exists": {"entity", "where"}} · {"none": {"entity", "where", "overlap": [lo_field, hi_field, lo, hi]}} ·
    {"if": c1, "then": c2} · {"all": [...]} · {"any": [...]} · {"not": c}"""
    k, v = next(iter(c.items()))
    if k == "compare":
        a, op, b = _operand(v[0], env), v[1], _operand(v[2], env)
        na, nb = _num(a), _num(b)
        if na is not None and nb is not None:
            a, b = na, nb
        try:
            return _CMP[op](a, b)
        except TypeError:
            return False
    if k == "present":
        return _operand(v, env) not in (None, "", [])
    if k == "in":
        return _operand(v[0], env) in v[1]
    if k in ("exists", "none"):
        rows = _match(sysm, v["entity"], v.get("where") or {}, env)
        if v.get("overlap"):
            lo_f, hi_f, lo, hi = v["overlap"]; lo, hi = _operand(lo, env), _operand(hi, env)
            rows = [r for r in rows if str(r.get(lo_f)) < str(hi) and str(lo) < str(r.get(hi_f))]
        return bool(rows) if k == "exists" else not rows
    if k == "if":
        return (not _cond(v, env, sysm)) or _cond(c["then"], env, sysm)
    if k == "all":
        return all(_cond(x, env, sysm) for x in v)
    if k == "any":
        return any(_cond(x, env, sysm) for x in v)
    if k == "not":
        return not _cond(v, env, sysm)
    raise ValueError("unknown condition %r" % k)


def _schedule_later(row, later):
    """A write that finishes later: pending now, done (or failed, at failure_rate) after a delay (scaled)."""
    row[later["field"]] = later["pending"]
    lo, hi = later.get("after_s", [30, 120])
    row["_due"] = time.time() + random.uniform(lo, hi) * LATER_SCALE
    row["_fail"] = random.random() < later.get("failure_rate", 0)


def _later_of(sysm, name):
    return next((op.get("completes_later") for op, _ in sysm.ops if op.get("name") == name and op.get("completes_later")), None)


def _apply_effects(sysm, effects, env):
    for e in effects or []:
        if e.get("create"):                                 # {"create": {"entity", "row": {f: operand}, "later": "<op name>"}}
            c = e["create"]; spec = sysm.defn["entities"][c["entity"]]; rows = sysm.db.setdefault(c["entity"], [])
            row = {f: _operand(v, env) for f, v in (c.get("row") or {}).items()}
            key = spec["key"]
            if not row.get(key):                            # the system assigns the key, as for a create
                taken, n = {str(r.get(key)) for r in rows}, len(rows) + 1
                while "%s-%06d" % (spec.get("prefix", c["entity"][:3].upper()), n) in taken:
                    n += 1
                row[key] = "%s-%06d" % (spec.get("prefix", c["entity"][:3].upper()), n)
            row[spec.get("created_field", "created_at")] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            later = _later_of(sysm, c["later"]) if c.get("later") else None
            if later:
                _schedule_later(row, later)
            rows.append(row)
            continue
        for r in _match(sysm, e["entity"], e.get("where") or {}, env):
            for f, v in (e.get("add") or {}).items():
                r[f] = round((_num(r.get(f)) or 0) + (_num(_operand(v, env)) or 0), 2)
            for f, v in (e.get("set") or {}).items():
                r[f] = _operand(v, env)


def _match(sysm, entity, where, env):
    want = {col: _operand(val, env) for col, val in where.items()}
    return [r for r in sysm.db.get(entity, []) if all(str(r.get(c)) == str(w) for c, w in want.items())]


# ---- systems --------------------------------------------------------------------------------------------------
class System:
    def __init__(self, defn, instance=None):
        self.defn = defn
        self.name = defn["system"]
        self.instance = instance
        self.fmt = defn.get("format") or {}
        self.lock = threading.Lock()
        self.dir = os.path.join(DATA_DIR, self.name) if not instance else os.path.join(DATA_DIR, "_instances", instance, self.name)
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
            self.db, self.idem = json.loads(json.dumps(_seeded(self.name))), {}
            self._save()

    def _save(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"db": self.db, "idem": self.idem}, f, ensure_ascii=False)
        os.replace(tmp, self.state_path)

    def reset(self):
        with self.lock:
            self.db, self.idem = json.loads(json.dumps(_seeded(self.name))), {}
            self._save()

    def key_of(self, entity):
        return self.defn["entities"][entity]["key"]

    def settle(self, force=False):
        """Finish writes that complete later and are due (or all of them, when forced). Returns how many."""
        n, now = 0, time.time()
        for op, _ in self.ops:
            later = op.get("completes_later")
            if not later:
                continue
            for r in self.db.get(op["entity"], []):
                if r.get(later["field"]) == later["pending"] and "_due" in r and (force or r["_due"] <= now):
                    r[later["field"]] = later["failed"] if r.pop("_fail", False) else later["done"]
                    r.pop("_due", None); r["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    if r[later["field"]] == later["failed"]:
                        if later.get("failure_reason"):
                            r[later.get("reason_field", "failure_reason")] = later["failure_reason"]
                        _apply_effects(self, later.get("on_fail"), {"row": r, "body": r})   # e.g. release the budget
                    else:
                        _apply_effects(self, later.get("on_done"), {"row": r, "body": r})   # e.g. the next step starts
                    n += 1
        if n:
            self._save()
        return n

    def contract(self):
        return {"system": self.name, "title": self.defn.get("title"), "simulated": True,
                "entities": {e: {"key": d["key"], "fields": d.get("fields", {}), "count": len(self.db.get(e, []))}
                             for e, d in self.defn["entities"].items()},
                "operations": [{k: op.get(k) for k in ("name", "method", "path", "kind", "entity", "filters",
                                                       "idempotent", "requires_idempotency_key", "side_effect")
                                if op.get(k) is not None} for op, _ in self.ops],
                "format": self.fmt or None, "faults": self.faults}


def load_systems():
    defs = {}
    for fn in sorted(os.listdir(SYSTEMS_DIR)):
        if fn.endswith(".json"):
            with open(os.path.join(SYSTEMS_DIR, fn), encoding="utf-8") as f:
                d = json.load(f)
            defs[d["system"]] = d
    DEFS.clear(); DEFS.update(defs); _SEEDED.clear()
    INSTANCES.clear()
    for inst in INSTANCE_NAMES:
        if inst in defs or inst in ("healthz", "_admin") or inst.startswith("_") or not inst.replace("-", "").isalnum():
            raise SystemExit("SIM_INSTANCES: %r is not a valid instance name (it must not be a system name)" % inst)
        INSTANCES[inst] = {name: System(d, inst) for name, d in defs.items()}
    return {name: System(d) for name, d in defs.items()}


SYSTEMS = {}
INSTANCES = {}          # instance → {system name → System}


def _cursor(n):
    return base64.urlsafe_b64encode(str(n).encode()).decode().rstrip("=")


def _uncursor(c):
    try:
        return int(base64.urlsafe_b64decode(c + "=" * (-len(c) % 4)).decode())
    except Exception:
        return 0


def _put(obj, path, value):
    """Set a dotted path ("meta.paging.next") in a dict, creating the nesting."""
    parts = path.split(".")
    for p in parts[:-1]:
        obj = obj.setdefault(p, {})
    obj[parts[-1]] = value


def _public(row):
    """A row as the system shows it — never the simulator's own bookkeeping (_due, _fail)."""
    return {k: v for k, v in row.items() if not k.startswith("_")} if isinstance(row, dict) else row


class H(BaseHTTPRequestHandler):
    server_version = "sim-systems/0.2"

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

    @staticmethod
    def _err_shape(sysm, status, code, message, extra=None):
        """(status, body) of an error in the system's OWN shape. Default {"error": message, …extra}; a definition's
        format.error = {"status": {"422": 400, …}, "body": {"fault.code": "$code", "fault.text": "$message"},
        "details": "fault.detail"} renumbers statuses and lays the body out the way that vendor does."""
        ef = (sysm.fmt.get("error") if sysm else None) or {}
        status = int((ef.get("status") or {}).get(str(status), status))
        if not ef.get("body"):
            return status, dict({"error": message}, **(extra or {}))
        body = {}
        for path, val in ef["body"].items():
            _put(body, path, {"$code": code, "$message": message, "$status": status}.get(val, val))
        if extra and ef.get("details"):
            _put(body, ef["details"], extra)
        return status, body

    def _err(self, sysm, status, code, message, extra=None, headers=None):
        st, body = self._err_shape(sysm, status, code, message, extra)
        return self._send(st, body, headers)

    def _ok(self, sysm, code, row, headers=None):
        """A single record in the system's envelope (format.item = "data" → {"data": row})."""
        item = sysm.fmt.get("item")
        out = _public(row)
        if item:
            wrapped = {}; _put(wrapped, item, out); out = wrapped
        return self._send(code, out, headers)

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
            return self._send(200, {"ok": True, "systems": sorted(SYSTEMS), "instances": sorted(INSTANCES)})
        if not parts:
            return self._send(200, {"simulated": True, "systems": {n: s.defn.get("title") for n, s in SYSTEMS.items()},
                                    "instances": sorted(INSTANCES)})
        if parts[0] == "_admin":
            return self._admin(method, parts[1:], (parse_qs(u.query).get("instance") or [None])[0])
        reg = SYSTEMS
        if parts[0] in INSTANCES:                                        # /<instance>/<system>/… — its own state
            reg, parts = INSTANCES[parts[0]], parts[1:]
            if not parts:
                return self._send(200, {"simulated": True, "systems": sorted(reg)})
        sysm = reg.get(parts[0])
        if not sysm:
            return self._send(404, {"error": "no such system"})
        env_name = "SIM_KEY_" + sysm.name.upper().replace("-", "_")
        want, ro = os.environ.get(env_name, ""), os.environ.get(env_name + "_READONLY", "")
        auth = self.headers.get("Authorization", "")
        eq = lambda a, b: hmac.compare_digest(a.encode(), b.encode())
        full = bool(want) and eq(auth, "Bearer " + want)
        read_only = bool(ro) and eq(auth, "Bearer " + ro)
        if (want or ro) and not (full or read_only):
            return self._err(sysm, 401, "UNAUTHENTICATED", "invalid or missing API key")
        sub = "/" + "/".join(parts[1:])
        if sub == "/" and method == "GET":
            return self._send(200, sysm.contract())
        for op, rx in sysm.ops:
            m = rx.match(sub)
            if m and op["method"] == method:
                forced = (self.headers.get("X-Sim-Fault") or "").lower()
                if method != "GET" and (read_only or forced == "forbidden"):
                    return self._err(sysm, 403, "FORBIDDEN", "this client may not perform %s" % op["name"])
                return self._fault_then(sysm, op, m.groupdict(), parse_qs(u.query), method)
        return self._err(sysm, 404, "NO_SUCH_OPERATION", "no such operation", {"path": sub})

    # -- faults -------------------------------------------------------------------------------------------------
    def _fault_then(self, sysm, op, params, q, method):
        f = sysm.faults; forced = (self.headers.get("X-Sim-Fault") or "").lower()
        lat = f.get("latency_ms") or [0, 0]
        if lat[1] > 0:
            time.sleep(random.uniform(lat[0], lat[1]) / 1000.0)
        if forced == "error" or (not forced and random.random() < f.get("error_rate", 0)):
            return self._err(sysm, 503, "UNAVAILABLE", "service unavailable (simulated)", None, {"Retry-After": "1"})
        if forced == "timeout" or (not forced and random.random() < f.get("timeout_rate", 0)):
            time.sleep(TIMEOUT_S)
            return self._err(sysm, 504, "TIMEOUT", "upstream timeout (simulated)")
        try:
            if op["kind"] in ("get", "list"):                   # read a consistent copy: writes and settle() hold the lock
                with sysm.lock:
                    sysm.settle()
                    return self._operate(sysm, op, params, q, method, forced)
            with sysm.lock:
                sysm.settle()
            return self._operate(sysm, op, params, q, method, forced)
        except ValueError as e:
            return self._err(sysm, 400, "BAD_REQUEST", str(e))

    # -- operations ---------------------------------------------------------------------------------------------
    def _operate(self, sysm, op, params, q, method, forced):
        ent, kind = op.get("entity"), op["kind"]
        rows = sysm.db.get(ent, [])
        if kind == "get":
            key = op.get("by") or sysm.key_of(ent)               # the path parameter is named after the lookup field
            hit = next((r for r in rows if str(r.get(key)) == params.get(key)), None)
            return self._ok(sysm, 200, hit) if hit else self._err(sysm, 404, "NOT_FOUND", "%s not found" % ent)
        if kind == "list":
            return self._list(sysm, op, rows, params, q, forced)
        if kind in ("create", "update"):
            return self._write(sysm, op, params, method, forced)
        return self._send(500, {"error": "unknown operation kind"})

    def _list(self, sysm, op, rows, params, q, forced):
        out = rows
        for col, pname in (op.get("match") or {}).items():                # path parameters → equality
            out = [r for r in out if str(r.get(col)) == params.get(pname)]
        for col in op.get("filters") or []:                              # query filters → equality / contains (names)
            vals = q.get(col)
            if vals:
                v = vals[0]
                if col in (op.get("text_filters") or []):
                    out = [r for r in out if v.lower() in str(r.get(col + "_en", r.get(col, ""))).lower()
                           or v in str(r.get(col + "_ar", ""))]
                else:
                    out = [r for r in out if str(r.get(col)) == v]
        for col, (lo_p, hi_p) in (op.get("range_filters") or {}).items():  # ?from=&to= on a field
            lo, hi = (q.get(lo_p) or [None])[0], (q.get(hi_p) or [None])[0]
            out = [r for r in out if (lo is None or str(r.get(col)) >= lo) and (hi is None or str(r.get(col)) <= hi)]
        pg = sysm.fmt.get("paging") or {}
        style = pg.get("style", "cursor")
        limit = max(1, min(int((q.get(pg.get("limit_param", "limit")) or [50])[0]), MAX_PAGE))
        if style == "page":                                              # ?page=1&per_page=… (1-based)
            start = (max(1, int((q.get(pg.get("page_param", "page")) or [1])[0])) - 1) * limit
        elif style == "offset":                                          # ?offset=0&limit=…
            start = max(0, int((q.get(pg.get("offset_param", "offset")) or [0])[0]))
        else:
            cur = (q.get(pg.get("cursor_param", "cursor")) or [""])[0]
            start = max(0, _uncursor(cur)) if cur else 0
        page = out[start:start + limit]
        if forced == "partial" or (not forced and page and random.random() < sysm.faults.get("partial_page_rate", 0)):
            page = page[: max(1, len(page) // 2)]                        # fewer items, the pointer still moves on
        if forced == "duplicate" or (not forced and page and random.random() < sysm.faults.get("duplicate_rate", 0)):
            page = page + page[:1]
        more = start + limit < len(out)
        env = op.get("envelope") or sysm.fmt.get("list") or {}             # an operation may use its own list key
        if not env:                                                      # the default envelope (the SIS's)
            return self._send(200, {"items": [_public(r) for r in page],
                                    "next_cursor": _cursor(start + limit) if more else None, "total": len(out)})
        body = {}
        _put(body, env.get("items", "items"), [_public(r) for r in page])
        if env.get("total"):
            _put(body, env["total"], len(out))
        if style == "page":
            if env.get("page"):
                _put(body, env["page"], start // limit + 1)
            if env.get("pages"):
                _put(body, env["pages"], max(1, -(-len(out) // limit)))
        elif style == "offset":
            if env.get("next"):
                _put(body, env["next"], start + limit if more else None)
        elif env.get("next"):
            _put(body, env["next"], _cursor(start + limit) if more else None)
        return self._send(200, body)

    def _write(self, sysm, op, params, method, forced):
        body = self._body()
        if not isinstance(body, dict):
            return self._err(sysm, 400, "BAD_REQUEST", "the request body must be a JSON object")
        ikey = self.headers.get("Idempotency-Key")
        if op.get("requires_idempotency_key") and not ikey:
            return self._err(sysm, 428, "IDEMPOTENCY_KEY_REQUIRED", "this operation requires an Idempotency-Key header")
        bhash = hashlib.sha256(json.dumps([op["name"], params, body], sort_keys=True).encode()).hexdigest()
        with sysm.lock:
            if ikey:
                prev = sysm.idem.get(op["name"] + ":" + ikey)
                if prev:
                    if prev["hash"] != bhash:
                        return self._err(sysm, 409, "IDEMPOTENCY_KEY_REUSED", "Idempotency-Key reused with a different request")
                    return self._send(prev["code"], prev["body"], {"Idempotent-Replayed": "true"})
            res = (self._create if op["kind"] == "create" else self._update)(sysm, op, params, body, forced)
            if res[0] == "error":                                        # ("error", status, code, message, extra)
                code, out = self._err_shape(sysm, *res[1:])              # a refusal is replayed like a success
            else:
                code, row = res
                out = _public(row)
                if sysm.fmt.get("item"):
                    w = {}; _put(w, sysm.fmt["item"], out); out = w
            if ikey and code < 500:
                sysm.idem[op["name"] + ":" + ikey] = {"hash": bhash, "code": code, "body": out}
            if code < 300 or (ikey and code < 500):              # a refusal kept for replay survives a restart too
                sysm._save()
        return self._send(code, out)

    def _checks(self, sysm, op, env):
        for lk, spec in (op.get("lookups") or {}).items():               # rows the rules refer to, e.g. the budget
            hit = _match(sysm, spec["entity"], spec.get("where") or {}, env)
            if not hit and spec.get("required", True):
                return ("error", spec.get("status", 404), spec.get("code", "NOT_FOUND"),
                        spec.get("message", "%s not found" % spec["entity"]), None)
            env[lk] = hit[0] if hit else None
        for c in op.get("checks") or []:
            if not _cond(c["rule"], env, sysm):
                return ("error", c.get("status", 422), c.get("code", "RULE_VIOLATED"), c.get("message", "not allowed"),
                        {k: _operand(v, env) for k, v in (c.get("details") or {}).items()} or None)
        return None

    def _effects(self, sysm, op, env):
        _apply_effects(sysm, op.get("effects"), env)

    def _create(self, sysm, op, params, body, forced):
        ent = op["entity"]; spec = sysm.defn["entities"][ent]; rows = sysm.db.setdefault(ent, [])
        row = {k: v for k, v in body.items() if k in spec.get("fields", {})}
        for f, pname in (op.get("from_path") or {}).items():             # e.g. POST /employees/{id}/leave
            row[f] = params.get(pname)
        missing = [f for f in spec.get("required", []) if row.get(f) in (None, "")]
        if missing:
            return ("error", 422, "MISSING_FIELDS", "missing fields", {"fields": missing})
        nk = op.get("natural_key")
        if nk:                                                           # an idempotent create dedupes on its natural key
            same = next((r for r in rows if all(str(r.get(f)) == str(row.get(f)) for f in nk)), None)
            if same:
                return 200, same
        env = {"body": row, "params": params}
        bad = self._checks(sysm, op, env)
        if bad:
            return bad
        key = spec["key"]
        if not op.get("client_key"):                         # the SYSTEM assigns keys — a client cannot pick (or clash with) one
            taken = {str(r.get(key)) for r in rows}
            n = len(rows) + 1
            while "%s-%06d" % (spec.get("prefix", ent[:3].upper()), n) in taken:
                n += 1
            row[key] = "%s-%06d" % (spec.get("prefix", ent[:3].upper()), n)
        elif not row.get(key) or any(str(r.get(key)) == str(row.get(key)) for r in rows):
            return ("error", 409, "DUPLICATE_KEY", "%s %s already exists" % (ent, row.get(key)), None)
        for f, v in (op.get("defaults") or {}).items():       # fixed by the system (a client cannot pre-approve itself)
            row[f] = v
        row[spec.get("created_field", "created_at")] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        code = 201
        later = op.get("completes_later")
        if later:                                                        # accepted now, finished (or failed) later
            _schedule_later(row, later)
            if forced == "later-fail":
                row["_fail"] = True
            code = 202
        rows.append(row)
        self._effects(sysm, op, dict(env, row=row))
        return code, row

    def _update(self, sysm, op, params, body, forced):
        ent = op["entity"]; key = op.get("by") or sysm.key_of(ent)
        row = next((r for r in sysm.db.get(ent, []) if str(r.get(key)) == params.get(key)), None)
        if not row:
            return ("error", 404, "NOT_FOUND", "%s not found" % ent, None)
        changes = {k: v for k, v in body.items() if k in (op.get("fields") or [])}
        if not changes:
            return ("error", 422, "NOTHING_TO_CHANGE", "nothing to change", {"allowed": op.get("fields") or []})
        for f, allowed in (op.get("transitions") or {}).items():
            if f in changes and changes[f] not in allowed.get(str(row.get(f)), []):
                return ("error", 409, "INVALID_TRANSITION", "%s cannot change from %s to %s" % (f, row.get(f), changes[f]),
                        {"allowed": allowed.get(str(row.get(f)), [])})
        env = {"body": changes, "row": row, "params": params}
        bad = self._checks(sysm, op, env)
        if bad:
            return bad
        row.update(changes); row[sysm.defn["entities"][ent].get("updated_field", "updated_at")] = \
            time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._effects(sysm, op, env)
        return 200, row

    # -- admin --------------------------------------------------------------------------------------------------
    def _admin(self, method, parts, instance=None):
        if not ADMIN_KEY or not hmac.compare_digest(self.headers.get("Authorization", "").encode(), ("Bearer " + ADMIN_KEY).encode()):
            return self._send(401, {"error": "admin key required"})
        if instance and instance not in INSTANCES:
            return self._send(404, {"error": "no such instance"})
        sysm = (INSTANCES[instance] if instance else SYSTEMS).get(parts[0]) if parts else None
        if not sysm or len(parts) < 2 or method != "POST":
            return self._send(404, {"error": "POST /_admin/<system>/faults|reset|settle"})
        if parts[1] == "faults":
            b = self._body()
            sysm.faults.update({k: v for k, v in b.items() if k in ("latency_ms", "error_rate", "timeout_rate",
                                                                    "partial_page_rate", "duplicate_rate")})
            return self._send(200, {"faults": sysm.faults})
        if parts[1] == "reset":
            sysm.reset(); return self._send(200, {"reset": True})
        if parts[1] == "settle":                                         # finish every pending late write now
            with sysm.lock:
                return self._send(200, {"settled": sysm.settle(force=True)})
        return self._send(404, {"error": "unknown admin action"})


def main():
    SYSTEMS.update(load_systems())
    print("[sim] simulated systems on :%d — %s; instances: %s (SYNTHETIC DATA ONLY)" % (
        PORT, ", ".join(sorted(SYSTEMS)), ", ".join(sorted(INSTANCES)) or "none"), flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
