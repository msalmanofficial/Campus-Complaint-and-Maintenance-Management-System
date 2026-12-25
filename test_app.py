"""Automated test cases. Run:  python tests/test_app.py"""
import http.cookiejar, json, os, sys, tempfile, threading, unittest, urllib.request, urllib.error

os.environ["CCMS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import server  # noqa: E402


class Client:
    def __init__(self, base):
        self.base = base
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())


class ComplaintSystemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.make_server(0)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def student(self, username="ali"):
        c = Client(self.base)
        c.call("POST", "/api/register", {"full_name": "Ali Khan", "username": username, "password": "secret1"})
        c.call("POST", "/api/login", {"username": username, "password": "secret1"})
        return c

    def admin(self):
        c = Client(self.base)
        c.call("POST", "/api/login", {"username": "admin", "password": "admin123"})
        return c

    def test_01_submit_complaint(self):          # TC-01 positive
        s = self.student()
        code, data = s.call("POST", "/api/complaints", {"category_id": 5, "title": "Wi-Fi down",
                            "description": "No internet in Lab 3 since morning.", "location": "Lab 3"})
        self.assertEqual(code, 201)
        code, rows = s.call("GET", "/api/complaints")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "Pending")

    def test_02_admin_updates_status(self):      # TC-02 positive
        a = self.admin()
        code, rows = a.call("GET", "/api/complaints")
        cid = rows[0]["id"]
        code, _ = a.call("PUT", f"/api/complaints/{cid}", {"status": "Resolved", "remarks": "Router replaced"})
        self.assertEqual(code, 200)
        code, rows = a.call("GET", "/api/complaints?status=Resolved")
        self.assertEqual(rows[0]["remarks"], "Router replaced")

    def test_03_summary(self):                   # TC-03 positive
        code, s = self.admin().call("GET", "/api/summary")
        self.assertEqual(code, 200)
        self.assertEqual(s["total"], sum(s["by_status"].values()))

    def test_04_empty_title_rejected(self):      # TC-04 NEGATIVE
        s = self.student("sara")
        code, data = s.call("POST", "/api/complaints", {"category_id": 1, "title": "",
                            "description": "Projector is broken in room 5."})
        self.assertEqual(code, 400)

    def test_05_student_cannot_view_summary(self):   # TC-05 NEGATIVE
        code, _ = self.student("bilal").call("GET", "/api/summary")
        self.assertEqual(code, 403)

    def test_06_wrong_password(self):            # TC-06 NEGATIVE
        code, _ = Client(self.base).call("POST", "/api/login", {"username": "admin", "password": "wrong"})
        self.assertEqual(code, 401)

    def test_07_logged_out_blocked(self):        # TC-07 NEGATIVE
        code, _ = Client(self.base).call("GET", "/api/complaints")
        self.assertEqual(code, 401)


if __name__ == "__main__":
    unittest.main(verbosity=2)
