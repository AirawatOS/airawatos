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


if __name__ == "__main__":
    unittest.main(verbosity=1)
