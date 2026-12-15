#!/usr/bin/env python3
"""Simulated mSeva (Property Tax C3) and the engine additions it uses: on_done effects, the `create` effect (a
system-assigned key, optionally scheduled to finish later itself), and the `concat` / `choice` operands.
Run: python3 test_sim_mseva.py"""
import json, os, random, socket, sys, tempfile, threading, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
os.environ.update({"DATA_DIR": tempfile.mkdtemp(), "PORT": str(PORT), "SIM_ADMIN_KEY": "adm", "SIM_LATER_SCALE": "0"})
sys.path.insert(0, HERE)
import app  # noqa: E402

app.SYSTEMS.update(app.load_systems())
app.SYSTEMS["mseva"].faults["latency_ms"] = [0, 0]
threading.Thread(target=app.ThreadingHTTPServer(("127.0.0.1", PORT), app.H).serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % PORT


def call(method, path, body=None, headers=None):
    h = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None, headers=h)
    try:
        r = urllib.request.urlopen(req, timeout=5)
        return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def items(path):
    c, b = call("GET", path)
    return b.get("items", b)


def settle():
    return call("POST", "/_admin/mseva/settle", {}, {"Authorization": "Bearer adm"})


def app_body(i, tenant="jal"):
    return {"tenantCode": tenant, "surveyId": "JAL-W17-%05d" % i, "noticeNo": "JAL/PT/2026/%05d" % i, "ward": "17",
            "zone": "South", "locality": "Basant Nagar Block A", "usage": "Residential", "builtUpArea": 1200, "estimatedTax": 4200}


class Mseva(unittest.TestCase):
    def test_01_application_assessed_then_demand_paid(self):
        later = app.SYSTEMS["mseva"]
        for op, _ in later.ops:
            if op.get("completes_later"):
                op["completes_later"]["failure_rate"] = 0                 # everyone assesses and pays
        c, a = call("POST", "/mseva/pt/applications", app_body(1), {"Idempotency-Key": "n1"})
        self.assertEqual(c, 202); self.assertEqual(a["status"], "PENDING"); self.assertTrue(a["applicationNo"].startswith("PTAPP-"))
        c2, a2 = call("POST", "/mseva/pt/applications", app_body(1), {"Idempotency-Key": "n1-retry"})
        self.assertEqual(a2["applicationNo"], a["applicationNo"])              # natural key: same notice → same application
        settle()
        a = items("/mseva/pt/applications?noticeNo=JAL%2FPT%2F2026%2F00001")[0]
        self.assertEqual(a["status"], "ASSESSED"); self.assertEqual(a["propertyId"], "PT-" + a["applicationNo"])
        p = items("/mseva/pt/properties?surveyId=JAL-W17-00001")[0]
        self.assertEqual((p["propertyId"], p["annualTax"], p["ward"]), (a["propertyId"], 4200, "17"))
        d = items("/mseva/pt/demands?applicationNo=" + a["applicationNo"])[0]
        self.assertIn(d["status"], ("DUE", "PAID"))                            # forced settle may finish it in the same pass
        settle()
        d = items("/mseva/pt/demands?applicationNo=" + a["applicationNo"])[0]
        self.assertEqual(d["status"], "PAID"); self.assertEqual(d["receiptNo"], "RCPT-" + d["demandId"])
        self.assertIn(d["channel"], ("online", "upi", "cash", "cheque")); self.assertEqual(d["amount"], 4200)

    def test_02_rates_roughly_60_and_70(self):
        random.seed(7)
        later = app.SYSTEMS["mseva"]
        for op, _ in later.ops:
            if op.get("name") == "FileAssessmentApplication":
                op["completes_later"]["failure_rate"] = 0.4
            if op.get("name") == "RaiseDemand":
                op["completes_later"]["failure_rate"] = 0.3
        for i in range(100, 600):
            call("POST", "/mseva/pt/applications", app_body(i, "rates"), {"Idempotency-Key": "r%d" % i})
        settle(); settle()
        apps = items("/mseva/pt/applications?tenantCode=rates&limit=200")
        allapps = []
        cur = None
        while True:
            c, b = call("GET", "/mseva/pt/applications?tenantCode=rates&limit=200" + ("&cursor=" + cur if cur else ""))
            allapps += b["items"]; cur = b.get("next_cursor")
            if not cur:
                break
        assessed = sum(1 for a in allapps if a["status"] == "ASSESSED")
        self.assertEqual(len(allapps), 500); self.assertTrue(0.5 < assessed / 500 < 0.7, assessed)
        lapsed = [a for a in allapps if a["status"] == "LAPSED"]
        self.assertTrue(all(a.get("failure_reason") for a in lapsed)); self.assertTrue(all(not a.get("propertyId") for a in lapsed))
        dem = []
        cur = None
        while True:
            c, b = call("GET", "/mseva/pt/demands?tenantCode=rates&limit=200" + ("&cursor=" + cur if cur else ""))
            dem += b["items"]; cur = b.get("next_cursor")
            if not cur:
                break
        self.assertEqual(len(dem), assessed)                                   # one demand per assessed property
        paid = sum(1 for d in dem if d["status"] == "PAID")
        self.assertTrue(0.6 < paid / len(dem) < 0.8, paid)
        self.assertTrue(all(d["status"] in ("PAID", "OVERDUE") for d in dem))

    def test_03_required_fields_and_contract(self):
        c, b = call("POST", "/mseva/pt/applications", {"tenantCode": "jal"}, {"Idempotency-Key": "bad"})
        self.assertEqual(c, 422)
        c, b = call("GET", "/mseva")
        self.assertEqual(c, 200); self.assertEqual(set(b["entities"]), {"application", "property", "demand"})


class Cancel(unittest.TestCase):
    """2026-12-15: CancelApplication — a withdrawn notice's application is withdrawn in mSeva and its demand cancelled."""
    def setUp(self):
        self.sysm = app.SYSTEMS["mseva"]
        self.saved = {op["name"]: dict(op["completes_later"]) for op, _ in self.sysm.ops if op.get("completes_later")}

    def tearDown(self):
        for op, _ in self.sysm.ops:
            if op["name"] in self.saved:
                op["completes_later"] = dict(self.saved[op["name"]])

    def rates(self, assess_fail, pay_fail):
        for op, _ in self.sysm.ops:
            if op["name"] == "FileAssessmentApplication":
                op["completes_later"]["failure_rate"] = assess_fail
            if op["name"] == "RaiseDemand":
                op["completes_later"]["failure_rate"] = pay_fail

    def cancel(self, no, reason="survey error: plot area", key="c"):
        body = {"status": "WITHDRAWN", **({"cancelReason": reason} if reason else {})}
        return call("PATCH", "/mseva/pt/applications/" + no, body, {"Idempotency-Key": key + no})

    def test_assessed_overdue_is_withdrawn_and_demand_cancelled(self):
        self.rates(0, 1)                                                     # assessed, then the bill falls overdue
        c, a = call("POST", "/mseva/pt/applications", app_body(901), {"Idempotency-Key": "w901"}); self.assertEqual(c, 202)
        settle(); settle()
        d = items("/mseva/pt/demands?applicationNo=" + a["applicationNo"])[0]; self.assertEqual(d["status"], "OVERDUE")
        c, r = self.cancel(a["applicationNo"]); self.assertEqual(c, 200, r)
        self.assertEqual((r["status"], r["cancelReason"]), ("WITHDRAWN", "survey error: plot area"))
        self.assertEqual(items("/mseva/pt/demands?applicationNo=" + a["applicationNo"])[0]["status"], "CANCELLED")
        self.assertEqual(items("/mseva/pt/properties?surveyId=JAL-W17-00901")[0]["status"], "INACTIVE")
        c, r = self.cancel(a["applicationNo"], key="again"); self.assertEqual(c, 409)       # WITHDRAWN is final

    def test_withdrawn_stays_withdrawn(self):
        self.rates(0, 0)
        c, a = call("POST", "/mseva/pt/applications", app_body(902), {"Idempotency-Key": "w902"})
        c, r = self.cancel(a["applicationNo"]); self.assertEqual((c, r.get("status")), (200, "WITHDRAWN"))
        settle(); settle()                                                   # nothing scheduled may revive it
        self.assertEqual(items("/mseva/pt/applications?noticeNo=JAL%2FPT%2F2026%2F00902")[0]["status"], "WITHDRAWN")
        # (with SIM_LATER_SCALE=0 the assessment may already have landed before the cancel; any demand stays cancelled)
        self.assertTrue(all(d["status"] == "CANCELLED" for d in items("/mseva/pt/demands?applicationNo=" + a["applicationNo"])))

    def test_refused_without_reason_or_once_paid(self):
        self.rates(0, 0)
        c, a = call("POST", "/mseva/pt/applications", app_body(903), {"Idempotency-Key": "w903"})
        settle(); settle()
        self.assertEqual(items("/mseva/pt/demands?applicationNo=" + a["applicationNo"])[0]["status"], "PAID")
        c, r = self.cancel(a["applicationNo"], reason=None); self.assertEqual(c, 422, r)
        c, r = self.cancel(a["applicationNo"], key="paid"); self.assertEqual(c, 422, r); self.assertIn("paid", json.dumps(r))


if __name__ == "__main__":
    unittest.main(verbosity=1)
