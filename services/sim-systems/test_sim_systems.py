#!/usr/bin/env python3
"""Tests for sim-systems (ADR-0161 S1): run with `python3 test_sim_systems.py`. Starts the service on a free port with
a temporary data folder and exercises the Student Information System definition."""
import json, os, socket, sys, tempfile, threading, time, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp()
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
os.environ.update({"DATA_DIR": TMP, "PORT": str(PORT), "SIM_ADMIN_KEY": "adm", "SIM_TIMEOUT_S": "0.2"})
sys.path.insert(0, HERE)
import app  # noqa: E402

app.SYSTEMS.update(app.load_systems())
app.SYSTEMS["sis"].faults["latency_ms"] = [0, 0]
srv = app.ThreadingHTTPServer(("127.0.0.1", PORT), app.H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % PORT


def call(method, path, body=None, headers=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers=dict({"Content-Type": "application/json"}, **(headers or {})))
    try:
        r = urllib.request.urlopen(req, timeout=5)
        return r.status, json.loads(r.read() or b"{}"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), dict(e.headers)


class SIS(unittest.TestCase):
    def test_01_contract_and_seed(self):
        c, b, h = call("GET", "/sis")
        self.assertEqual(c, 200); self.assertTrue(b["simulated"]); self.assertEqual(h.get("X-Simulated-System"), "true")
        self.assertEqual(b["entities"]["student"]["count"], 300)
        self.assertGreater(b["entities"]["enrolment"]["count"], 1000)
        self.assertEqual({o["name"] for o in b["operations"]} >= {"GetStudent", "SearchStudents", "RecordAttendance"}, True)

    def test_02_get_and_related(self):
        c, s, _ = call("GET", "/sis/students/DU260001")
        self.assertEqual(c, 200); self.assertTrue(s["name_en"] and s["name_ar"])
        c, e, _ = call("GET", "/sis/students/DU260001/enrolments")
        self.assertEqual(c, 200); self.assertGreaterEqual(e["total"], 4)
        sec = {x["section_id"] for x in e["items"]}
        c, secs, _ = call("GET", "/sis/sections?limit=200")
        prog = {x["programme_id"] for x in secs["items"] if x["section_id"] in sec}
        self.assertEqual(prog, {s["programme_id"]})            # enrolled only in their own programme's sections
        c, st, _ = call("GET", "/sis/students/DU260001/standing")
        want = "dean's list" if s["gpa"] >= 3.5 else ("good standing" if s["gpa"] >= 2.0 else "academic probation")
        self.assertEqual(st["standing"], want)
        c, a, _ = call("GET", "/sis/students/DU260001/attendance")
        for x in a["items"]:
            self.assertEqual(x["status"], "meets minimum" if x["attendance_pct"] >= 75 else "below 75%")
        self.assertEqual(call("GET", "/sis/students/NOPE")[0], 404)

    def test_03_search_and_paging(self):
        c, p1, _ = call("GET", "/sis/students?limit=50")
        self.assertEqual((c, len(p1["items"]), p1["total"]), (200, 50, 300))
        c, p2, _ = call("GET", "/sis/students?limit=50&cursor=" + p1["next_cursor"])
        self.assertEqual(p2["items"][0]["student_id"], "DU260051")
        c, f, _ = call("GET", "/sis/students?programme_id=BBA&limit=200")
        self.assertTrue(f["total"] > 0 and all(x["programme_id"] == "BBA" for x in f["items"]))
        name = p1["items"][0]["name_ar"].split()[0]
        c, n, _ = call("GET", "/sis/students?name=" + urllib.request.quote(name) + "&limit=200")
        self.assertTrue(n["total"] >= 1 and all(name in x["name_ar"] for x in n["items"]))

    def test_04_idempotent_create(self):
        body = {"section_id": "SEC-001", "session_date": "2026-12-01", "student_id": "DU260001", "present": True}
        c1, r1, _ = call("POST", "/sis/attendance-marks", body)
        c2, r2, _ = call("POST", "/sis/attendance-marks", body)        # natural key: no duplicate
        self.assertEqual((c1, c2, r1["mark_id"]), (201, 200, r2["mark_id"]))
        self.assertEqual(call("POST", "/sis/attendance-marks", {"section_id": "SEC-001"})[0], 422)

    def test_05_keyed_create(self):
        b = {"student_id": "DU260002", "section_id": "SEC-002", "requested_mark": 75, "reason": "re-marking"}
        self.assertEqual(call("POST", "/sis/grade-change-requests", b)[0], 428)   # key required
        c1, r1, _ = call("POST", "/sis/grade-change-requests", b, {"Idempotency-Key": "k1"})
        c2, r2, h2 = call("POST", "/sis/grade-change-requests", b, {"Idempotency-Key": "k1"})
        self.assertEqual((c1, c2, r1["request_id"], r2["request_id"], h2.get("Idempotent-Replayed")),
                         (201, 201, r1["request_id"], r1["request_id"], "true"))
        self.assertEqual(r1["status"], "submitted")
        self.assertEqual(call("POST", "/sis/grade-change-requests", dict(b, requested_mark=80), {"Idempotency-Key": "k1"})[0], 409)

    def test_06_transitions(self):
        c, s, _ = call("GET", "/sis/students?status=active&limit=1")
        sid = s["items"][0]["student_id"]
        c, r, _ = call("PATCH", "/sis/students/" + sid, {"status": "suspended"}, {"Idempotency-Key": "t1"})
        self.assertEqual((c, r["status"]), (200, "suspended"))
        c, r, _ = call("PATCH", "/sis/students/" + sid, {"status": "graduated"}, {"Idempotency-Key": "t2"})
        self.assertEqual(c, 409)                                       # suspended -> graduated is not allowed

    def test_07_faults(self):
        self.assertEqual(call("GET", "/sis/students/DU260001", headers={"X-Sim-Fault": "error"})[0], 503)
        self.assertEqual(call("GET", "/sis/students/DU260001", headers={"X-Sim-Fault": "timeout"})[0], 504)
        c, p, _ = call("GET", "/sis/students?limit=20", headers={"X-Sim-Fault": "partial"})
        self.assertEqual((len(p["items"]), p["next_cursor"] is not None), (10, True))
        c, d, _ = call("GET", "/sis/students?limit=5", headers={"X-Sim-Fault": "duplicate"})
        self.assertEqual(len(d["items"]), 6)
        self.assertEqual(call("POST", "/_admin/sis/faults", {"error_rate": 1.0})[0], 401)
        self.assertEqual(call("POST", "/_admin/sis/faults", {"error_rate": 1.0}, {"Authorization": "Bearer adm"})[0], 200)
        self.assertEqual(call("GET", "/sis/students/DU260001")[0], 503)
        call("POST", "/_admin/sis/faults", {"error_rate": 0}, {"Authorization": "Bearer adm"})

    def test_08_persistence_and_key(self):
        with open(os.path.join(TMP, "sis", "state.json")) as fh:
            st = json.load(fh)
        self.assertTrue(any(m["section_id"] == "SEC-001" for m in st["db"]["attendance_mark"]))
        os.environ["SIM_KEY_SIS"] = "secret"
        try:
            self.assertEqual(call("GET", "/sis/students/DU260001")[0], 401)
            self.assertEqual(call("GET", "/sis/students/DU260001", headers={"Authorization": "Bearer secret"})[0], 200)
        finally:
            del os.environ["SIM_KEY_SIS"]

    def test_10_flat_lists(self):                                      # for a sync: page through each table
        for path, ent in (("/sis/enrolments", "enrolment"), ("/sis/attendance", "attendance"), ("/sis/grades", "grade"), ("/sis/standings", "standing")):
            c, b, _ = call("GET", path + "?limit=200")
            self.assertEqual((c, len(b["items"]) > 0, b["total"]), (200, True, len(app.SYSTEMS["sis"].db[ent])))
        c, b, _ = call("GET", "/sis/grades?student_id=DU260001&limit=200")
        self.assertTrue(b["total"] >= 4 and all(x["student_id"] == "DU260001" for x in b["items"]))

    def test_09_deterministic_seed(self):
        a = app._seed(app.SYSTEMS["sis"].defn); b = app._seed(app.SYSTEMS["sis"].defn)
        self.assertEqual(a["student"][:5], b["student"][:5])


if __name__ == "__main__":
    unittest.main(verbosity=1)
