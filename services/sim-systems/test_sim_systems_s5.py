#!/usr/bin/env python3
"""ADR-0161 S5 — the nine further systems and the engine additions, per system: contract, every fault mode,
authorisation, vendor formats, rules, effects, late completion, reset determinism, one shared population.
Run: python3 test_sim_systems_s5.py   (the operation-runner's test_conformance_s5.py covers every operation end to end)"""
import json, os, socket, sys, tempfile, threading, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
NINE = ["admissions", "lms", "finance", "hrms", "procurement", "research", "dms", "facilities", "library"]
env = {"DATA_DIR": tempfile.mkdtemp(), "PORT": str(PORT), "SIM_ADMIN_KEY": "adm", "SIM_TIMEOUT_S": "0.1", "SIM_LATER_SCALE": "0",
       "SIM_INSTANCES": "dev,staging"}
for n in NINE:
    env["SIM_KEY_" + n.upper()] = "k-" + n; env["SIM_KEY_%s_READONLY" % n.upper()] = "ro-" + n
os.environ.update(env)
sys.path.insert(0, HERE)
import app  # noqa: E402

app.SYSTEMS.update(app.load_systems())
for s in list(app.SYSTEMS.values()) + [x for reg in app.INSTANCES.values() for x in reg.values()]:
    s.faults["latency_ms"] = [0, 0]
threading.Thread(target=app.ThreadingHTTPServer(("127.0.0.1", PORT), app.H).serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % PORT


def call(method, path, body=None, key=None, headers=None, system=None):
    h = {"Content-Type": "application/json", **(headers or {})}
    sysname = system or path.split("/")[1]
    if key is not False and sysname in NINE:
        h["Authorization"] = "Bearer " + (key or "k-" + sysname)
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None, headers=h)
    try:
        r = urllib.request.urlopen(req, timeout=5)
        return r.status, json.loads(r.read() or b"{}"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), dict(e.headers)


def a_list_path(name):
    """A list operation of the system and a path for it — path parameters filled from seeded rows, choosing the
    value with the most rows so a partial page is visibly shorter."""
    sysm = app.SYSTEMS[name]
    for op, _ in sysm.ops:
        if op["kind"] != "list":
            continue
        if "{" not in op["path"]:
            return op, "/%s%s" % (name, op["path"])
        counts = {}
        for r in sysm.db.get(op["entity"], []):
            k = tuple((p, r.get(col)) for col, p in (op.get("match") or {}).items())
            counts[k] = counts.get(k, 0) + 1
        if counts:
            best = max(counts, key=counts.get)
            return op, "/%s%s" % (name, op["path"].format(**dict(best)))
    raise AssertionError("no list operation in " + name)


class PerSystem(unittest.TestCase):
    def test_01_contract_and_population(self):
        for n in NINE:
            with self.subTest(system=n):
                c, b, h = call("GET", "/" + n)
                self.assertEqual((c, b["simulated"], h.get("X-Simulated-System")), (200, True, "true"))
                self.assertTrue(any(e["count"] > 0 for e in b["entities"].values()), n)
                self.assertTrue(b["format"], n)                                  # each speaks its own vendor format

    def test_02_every_fault_mode_on_every_system(self):
        for n in NINE:
            op, path = a_list_path(n)
            with self.subTest(system=n, path=path):
                c, ok, _ = call("GET", path)
                self.assertEqual(c, 200)
                c, b, h = call("GET", path, headers={"X-Sim-Fault": "error"})
                self.assertEqual((c, h.get("Retry-After")), (503, "1"))
                self.assertEqual(call("GET", path, headers={"X-Sim-Fault": "timeout"})[0], 504)
                lk = (op.get("envelope") or app.SYSTEMS[n].fmt.get("list") or {}).get("items", "items")
                def items(body):
                    for p_ in lk.split("."):
                        body = body.get(p_)
                    return body
                self.assertGreater(len(items(ok)), 1, path)
                c, part, _ = call("GET", path, headers={"X-Sim-Fault": "partial"})
                self.assertLess(len(items(part)), len(items(ok)))
                c, dup, _ = call("GET", path, headers={"X-Sim-Fault": "duplicate"})
                self.assertEqual(len(items(dup)), len(items(ok)) + 1)
                self.assertEqual(call("GET", path, key=False)[0], 401)               # no key
                self.assertEqual(call("GET", path, key="ro-" + n)[0], 200)           # read-only key may read

    def test_03_writes_need_permission_and_a_key_and_replay(self):
        for n in NINE:
            wop = next((o for o, _ in app.SYSTEMS[n].ops if o["kind"] == "create"), None)
            if not wop:
                continue
            path = "/%s%s" % (n, wop["path"].replace("{", "").replace("}", ""))
            with self.subTest(system=n, op=wop["name"]):
                c, b, _ = call("POST", path, {}, key="ro-" + n, headers={"Idempotency-Key": "ro"})
                self.assertEqual(c, 403)                                           # authorisation failure
                c, b, _ = call("POST", path, {}, headers={"X-Sim-Fault": "forbidden", "Idempotency-Key": "fb"})
                self.assertEqual(c, 403)
                if wop.get("requires_idempotency_key"):
                    self.assertEqual(call("POST", path, {})[0], 428)

    def test_04_vendor_error_bodies(self):
        c, b, _ = call("GET", "/finance/invoices/NOPE")
        self.assertEqual((c, b["error"]["code"]), (404, "NOT_FOUND"))
        c, b, _ = call("GET", "/procurement/purchase-orders/NOPE")
        self.assertEqual((c, b["ErrorType"]), (404, "NOT_FOUND"))
        c, b, _ = call("GET", "/research/grants/NOPE")
        self.assertEqual((c, b["status"], b["title"]), (404, 404, "NOT_FOUND"))           # problem+json
        c, b, _ = call("GET", "/library/bibs/NOPE")
        self.assertEqual((c, b["errorsExist"]), (404, True))
        c, b, _ = call("GET", "/facilities/tickets/NOPE")
        self.assertEqual((c, b["status"]), (404, "failure"))

    def test_05_rules_effects_and_replay(self):
        b = call("GET", "/finance/cost-centres/CC-6200/budget")[1]["data"]
        c, r, _ = call("POST", "/finance/commitments", {"costCentreCode": "CC-6200", "amount": b["availableAmount"] + 1, "reference": "R"},
                       headers={"Idempotency-Key": "c1"})
        self.assertEqual((c, r["error"]["code"]), (400, "INSUFFICIENT_BUDGET"))
        c2, r2, h2 = call("POST", "/finance/commitments", {"costCentreCode": "CC-6200", "amount": b["availableAmount"] + 1, "reference": "R"},
                          headers={"Idempotency-Key": "c1"})
        self.assertEqual((c2, r2, h2.get("Idempotent-Replayed")), (c, r, "true"))           # a refusal replays too
        c, _, _ = call("POST", "/finance/commitments", {"costCentreCode": "CC-6200", "amount": 250, "reference": "R"}, headers={"Idempotency-Key": "c2"})
        self.assertEqual(c, 201)
        self.assertEqual(call("GET", "/finance/cost-centres/CC-6200/budget")[1]["data"]["availableAmount"], b["availableAmount"] - 250)
        w = app.SYSTEMS["hrms"].db["worker"][0]["workerId"]
        c, r, _ = call("POST", "/hrms/workers/%s/leave-requests" % w, {"leaveType": "ANNUAL", "startDate": "2027-01-01", "endDate": "2027-01-01", "hours": 9999},
                       headers={"Idempotency-Key": "l1"})
        self.assertEqual((c, r["error"]), (400, "INSUFFICIENT_BALANCE"))
        room = next(x for x in app.SYSTEMS["facilities"].db["room"] if x["bookable"])["room_id"]
        ok = {"start": "2027-02-01T09:00", "end": "2027-02-01T10:00", "booked_for": "t"}
        self.assertEqual(call("POST", "/facilities/rooms/%s/bookings" % room, ok, headers={"Idempotency-Key": "b1"})[0], 201)
        c, r, _ = call("POST", "/facilities/rooms/%s/bookings" % room, dict(ok, start="2027-02-01T09:30", end="2027-02-01T11:00"),
                       headers={"Idempotency-Key": "b2"})
        self.assertEqual((c, r["error"]["detail"]), (409, "booking_conflict"))
        self.assertEqual(call("POST", "/facilities/rooms/%s/bookings" % room, dict(ok, start="2027-02-01T10:00", end="2027-02-01T11:00"),
                              headers={"Idempotency-Key": "b3"})[0], 201)                      # back-to-back is fine

    def test_06_late_completion(self):
        c, r, _ = call("POST", "/facilities/it-accounts", {"person_ref": "P1", "first_name": "A", "last_name": "B", "account_type": "staff"},
                       headers={"Idempotency-Key": "it1"})
        self.assertEqual((c, r["result"]["stage"]), (202, "requested"))
        self.assertNotIn("_due", r["result"])                                                   # bookkeeping never shown
        g = call("GET", "/facilities/it-accounts/" + r["result"]["request_number"])[1]["result"]
        self.assertEqual(g["stage"], "active")                                                  # SIM_LATER_SCALE=0: due at once
        c, r, _ = call("POST", "/facilities/it-accounts", {"person_ref": "P2", "first_name": "C", "last_name": "D", "account_type": "staff"},
                       headers={"Idempotency-Key": "it2", "X-Sim-Fault": "later-fail"})
        g = call("GET", "/facilities/it-accounts/" + r["result"]["request_number"])[1]["result"]
        self.assertEqual((g["stage"], bool(g.get("failure_reason"))), ("failed", True))

    def test_07_reset_reproduces_the_same_population(self):
        before = json.dumps(app._seed(app.DEFS["finance"]), sort_keys=True)
        call("POST", "/finance/commitments", {"costCentreCode": "CC-1100", "amount": 1, "reference": "Z"}, headers={"Idempotency-Key": "z"})
        self.assertEqual(call("POST", "/_admin/finance/reset", {}, key=False, headers={"Authorization": "Bearer adm"})[0], 200)
        self.assertEqual(json.dumps(app.SYSTEMS["finance"].db, sort_keys=True), before)

    def test_08_one_population_across_systems(self):
        db = {n: s.db for n, s in app.SYSTEMS.items()}
        sis = {x["student_id"] for x in db["sis"]["student"]}; staff = {x["workerId"] for x in db["hrms"]["worker"]}
        self.assertTrue(all(x["studentNo"] in sis for x in db["finance"]["feeAccount"]))
        self.assertTrue(all(x["userid"] in sis for x in db["lms"]["submission"]))
        self.assertTrue(all(x["user_primary_id"] in sis for x in db["library"]["loan"]))
        self.assertTrue(all(x["pi_worker_ref"] in staff for x in db["research"]["grant"]))
        pos = {x["PONumber"] for x in db["procurement"]["purchaseOrder"]}
        self.assertTrue(all(x["poNumber"] in pos for x in db["finance"]["supplierInvoice"]))
        lines = {x["LineId"]: x for x in db["procurement"]["poLine"]}
        diff = [x for x in db["finance"]["invoiceLine"] if (lines[x["poLineId"]]["Qty"], lines[x["poLineId"]]["UnitPrice"]) != (x["quantity"], x["unitPrice"])]
        self.assertTrue(0 < len(diff) < len(db["finance"]["invoiceLine"]) / 3)                  # some mismatches, not most


    def test_09_each_environment_has_its_own_instance(self):
        self.assertEqual(sorted(app.INSTANCES), ["dev", "staging"])
        c, h, _ = call("GET", "/healthz", key=False)
        self.assertEqual(h["instances"], ["dev", "staging"])
        a = call("GET", "/dev/finance/cost-centres/CC-1200/budget", system="finance")[1]["data"]
        b = call("GET", "/staging/finance/cost-centres/CC-1200/budget", system="finance")[1]["data"]
        self.assertEqual(a, b)                                             # the same population in every instance
        room = next(x for x in app.INSTANCES["dev"]["facilities"].db["room"] if x["bookable"])["room_id"]
        slot = {"start": "2027-03-01T09:00", "end": "2027-03-01T10:00", "booked_for": "t"}
        self.assertEqual(call("POST", "/dev/facilities/rooms/%s/bookings" % room, slot, system="facilities",
                              headers={"Idempotency-Key": "i1"})[0], 201)
        # the same booking in STAGING is free: dev's write is not visible there (nor in the shared default)
        self.assertEqual(call("POST", "/staging/facilities/rooms/%s/bookings" % room, slot, system="facilities",
                              headers={"Idempotency-Key": "i1"})[0], 201)
        self.assertEqual(call("POST", "/facilities/rooms/%s/bookings" % room, slot, headers={"Idempotency-Key": "i1"})[0], 201)
        self.assertEqual(call("POST", "/dev/facilities/rooms/%s/bookings" % room, slot, system="facilities",
                              headers={"Idempotency-Key": "i2"})[0], 409)       # dev still remembers its own
        call("POST", "/dev/finance/commitments", {"costCentreCode": "CC-1200", "amount": 500, "reference": "I"}, system="finance",
             headers={"Idempotency-Key": "i3"})
        self.assertEqual(call("GET", "/dev/finance/cost-centres/CC-1200/budget", system="finance")[1]["data"]["availableAmount"], a["availableAmount"] - 500)
        self.assertEqual(call("GET", "/staging/finance/cost-centres/CC-1200/budget", system="finance")[1]["data"]["availableAmount"], a["availableAmount"])
        # state on disk per instance; reset one instance only
        self.assertTrue(os.path.isfile(os.path.join(os.environ["DATA_DIR"], "_instances", "dev", "finance", "state.json")))
        self.assertEqual(call("POST", "/_admin/finance/reset?instance=dev", {}, key=False, headers={"Authorization": "Bearer adm"})[0], 200)
        self.assertEqual(call("GET", "/dev/finance/cost-centres/CC-1200/budget", system="finance")[1]["data"]["availableAmount"], a["availableAmount"])
        self.assertEqual(call("POST", "/_admin/finance/reset?instance=nope", {}, key=False, headers={"Authorization": "Bearer adm"})[0], 404)
        self.assertEqual(call("GET", "/dev/finance/budgets", key=False, system="finance")[0], 401)   # same keys per instance


if __name__ == "__main__":
    unittest.main(verbosity=1)
