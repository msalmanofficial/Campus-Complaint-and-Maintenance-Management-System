"""
Campus Complaint & Maintenance Management System
Backend: Python standard library only (http.server + sqlite3). No installs needed.
Run:  python server.py     then open  http://localhost:8000
"""
import hashlib
import json
import mimetypes
import os
import secrets
import sqlite3
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("CCMS_DB", os.path.join(BASE, "database", "complaints.db"))
STATIC = os.path.join(BASE, "static")
STATUSES = ["Pending", "In Progress", "Resolved"]
CATEGORIES = ["Classroom", "Laboratory", "Furniture", "Electricity", "Internet", "Other"]
SESSIONS = {}  # session id -> user id (kept in memory)


# ---------- Database helpers ----------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 100_000).hex()


def create_user(conn, full_name, username, password, role):
    salt = secrets.token_hex(16)
    conn.execute(
        "INSERT INTO users (full_name, username, password_hash, salt, role) VALUES (?,?,?,?,?)",
        (full_name, username, hash_password(password, salt), salt, role),
    )


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = db()
    with open(os.path.join(BASE, "database", "schema.sql"), encoding="utf-8") as f:
        conn.executescript(f.read())
    if conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
        conn.executemany("INSERT INTO categories (name) VALUES (?)", [(c,) for c in CATEGORIES])
    if conn.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0] == 0:
        create_user(conn, "System Administrator", "admin", "admin123", "admin")
    conn.commit()
    conn.close()


# ---------- HTTP handler ----------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # keep console quiet

    # --- utilities ---
    def send_json(self, code, data, extra_headers=None):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return None

    def current_user(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        sid = cookie["sid"].value if "sid" in cookie else None
        uid = SESSIONS.get(sid)
        if not uid:
            return None
        conn = db()
        row = conn.execute("SELECT id, full_name, username, role FROM users WHERE id=?", (uid,)).fetchone()
        conn.close()
        return dict(row) if row else None

    def require(self, role=None):
        user = self.current_user()
        if not user:
            self.send_json(401, {"error": "Please log in first."})
            return None
        if role and user["role"] != role:
            self.send_json(403, {"error": "You do not have permission for this action."})
            return None
        return user

    # --- routing ---
    def do_GET(self):
        url = urlparse(self.path)
        if url.path.startswith("/api/"):
            return self.api_get(url)
        return self.serve_static(url.path)

    def do_POST(self):
        self.api_write("POST")

    def do_PUT(self):
        self.api_write("PUT")

    # --- static files ---
    def serve_static(self, path):
        if path == "/":
            path = "/index.html"
        full = os.path.normpath(os.path.join(STATIC, path.lstrip("/")))
        if not full.startswith(STATIC) or not os.path.isfile(full):
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not found")
            return
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # --- GET APIs ---
    def api_get(self, url):
        if url.path == "/api/me":
            user = self.require()
            if user:
                self.send_json(200, user)
        elif url.path == "/api/categories":
            conn = db()
            rows = [dict(r) for r in conn.execute("SELECT id, name FROM categories ORDER BY id")]
            conn.close()
            self.send_json(200, rows)
        elif url.path == "/api/complaints":
            self.list_complaints(parse_qs(url.query))
        elif url.path == "/api/summary":
            self.summary()
        else:
            self.send_json(404, {"error": "Unknown endpoint."})

    def list_complaints(self, q):
        user = self.require()
        if not user:
            return
        sql = ("SELECT c.id, c.title, c.description, c.location, c.status, c.remarks, c.created_at, "
               "c.updated_at, cat.name AS category, u.full_name AS student "
               "FROM complaints c JOIN categories cat ON cat.id=c.category_id "
               "JOIN users u ON u.id=c.user_id WHERE 1=1")
        args = []
        if user["role"] == "student":
            sql += " AND c.user_id=?"
            args.append(user["id"])
        status = q.get("status", [""])[0]
        category = q.get("category", [""])[0]
        search = q.get("q", [""])[0].strip()
        if status in STATUSES:
            sql += " AND c.status=?"
            args.append(status)
        if category.isdigit():
            sql += " AND c.category_id=?"
            args.append(int(category))
        if search:
            sql += " AND (c.title LIKE ? OR c.description LIKE ? OR c.location LIKE ?)"
            args += [f"%{search}%"] * 3
        sql += " ORDER BY c.id DESC"
        conn = db()
        rows = [dict(r) for r in conn.execute(sql, args)]
        conn.close()
        self.send_json(200, rows)

    def summary(self):
        if not self.require("admin"):
            return
        conn = db()
        total = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
        by_status = {s: 0 for s in STATUSES}
        for r in conn.execute("SELECT status, COUNT(*) n FROM complaints GROUP BY status"):
            by_status[r["status"]] = r["n"]
        by_category = [dict(r) for r in conn.execute(
            "SELECT cat.name AS category, COUNT(c.id) AS count FROM categories cat "
            "LEFT JOIN complaints c ON c.category_id=cat.id GROUP BY cat.id ORDER BY cat.id")]
        conn.close()
        self.send_json(200, {"total": total, "by_status": by_status, "by_category": by_category})

    # --- POST / PUT APIs ---
    def api_write(self, method):
        path = urlparse(self.path).path
        data = self.read_json()
        if data is None:
            return self.send_json(400, {"error": "Invalid request data."})
        if method == "POST" and path == "/api/register":
            return self.register(data)
        if method == "POST" and path == "/api/login":
            return self.login(data)
        if method == "POST" and path == "/api/logout":
            return self.logout()
        if method == "POST" and path == "/api/complaints":
            return self.add_complaint(data)
        if method == "PUT" and path.startswith("/api/complaints/"):
            return self.update_complaint(path.rsplit("/", 1)[1], data)
        self.send_json(404, {"error": "Unknown endpoint."})

    def register(self, d):
        name = str(d.get("full_name", "")).strip()
        username = str(d.get("username", "")).strip().lower()
        password = str(d.get("password", ""))
        if len(name) < 3 or len(username) < 3 or len(password) < 6:
            return self.send_json(400, {"error": "Name and username need 3+ characters; password needs 6+."})
        conn = db()
        try:
            create_user(conn, name, username, password, "student")
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            return self.send_json(409, {"error": "That username is already taken."})
        conn.close()
        self.send_json(201, {"message": "Account created. You can log in now."})

    def login(self, d):
        username = str(d.get("username", "")).strip().lower()
        password = str(d.get("password", ""))
        conn = db()
        row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()
        if not row or not secrets.compare_digest(hash_password(password, row["salt"]), row["password_hash"]):
            return self.send_json(401, {"error": "Wrong username or password."})
        sid = secrets.token_hex(24)
        SESSIONS[sid] = row["id"]
        self.send_json(200, {"role": row["role"], "full_name": row["full_name"]},
                       {"Set-Cookie": f"sid={sid}; Path=/; HttpOnly; SameSite=Strict"})

    def logout(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        if "sid" in cookie:
            SESSIONS.pop(cookie["sid"].value, None)
        self.send_json(200, {"message": "Logged out."}, {"Set-Cookie": "sid=; Path=/; Max-Age=0"})

    def add_complaint(self, d):
        user = self.require("student")
        if not user:
            return
        title = str(d.get("title", "")).strip()
        desc = str(d.get("description", "")).strip()
        location = str(d.get("location", "")).strip()
        cat = d.get("category_id")
        if not (3 <= len(title) <= 100):
            return self.send_json(400, {"error": "Title must be 3 to 100 characters."})
        if not (10 <= len(desc) <= 1000):
            return self.send_json(400, {"error": "Description must be 10 to 1000 characters."})
        if len(location) > 100:
            return self.send_json(400, {"error": "Location must be under 100 characters."})
        conn = db()
        if not conn.execute("SELECT 1 FROM categories WHERE id=?", (cat,)).fetchone():
            conn.close()
            return self.send_json(400, {"error": "Please choose a valid category."})
        cur = conn.execute(
            "INSERT INTO complaints (user_id, category_id, title, description, location) VALUES (?,?,?,?,?)",
            (user["id"], cat, title, desc, location))
        conn.commit()
        new_id = cur.lastrowid
        conn.close()
        self.send_json(201, {"id": new_id, "message": "Complaint submitted."})

    def update_complaint(self, cid, d):
        if not self.require("admin"):
            return
        status = d.get("status")
        remarks = str(d.get("remarks", "")).strip()
        if status not in STATUSES:
            return self.send_json(400, {"error": "Status must be Pending, In Progress or Resolved."})
        if len(remarks) > 500:
            return self.send_json(400, {"error": "Remarks must be under 500 characters."})
        conn = db()
        cur = conn.execute(
            "UPDATE complaints SET status=?, remarks=?, updated_at=datetime('now','localtime') WHERE id=?",
            (status, remarks, cid))
        conn.commit()
        conn.close()
        if cur.rowcount == 0:
            return self.send_json(404, {"error": "Complaint not found."})
        self.send_json(200, {"message": "Complaint updated."})


def make_server(port=8000):
    init_db()
    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    server = make_server(port)
    print(f"Campus Complaint System running at http://localhost:{port}  (Ctrl+C to stop)")
    print("Admin login: admin / admin123")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
