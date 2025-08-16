from flask import Flask, render_template, request, jsonify, g, session, redirect, url_for
import sqlite3
from datetime import datetime
import json, os, hashlib, secrets

DB = "attendance.db"
CONFIG_FILE = "config.json"

app = Flask(__name__)
# Use a random secret key if not present (for session). For production, set a fixed SECRET_KEY.
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(16)

def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    return {"admin_username":"admin","admin_password":"admin"}

def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DB, check_same_thread=False)
        db.row_factory = sqlite3.Row
    return db

def init_db():
    db = get_db()
    db.execute('''
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        staff_id TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        method TEXT,
        note TEXT
    )
    ''')
    db.commit()

@app.before_first_request
def setup():
    init_db()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

@app.route("/")
def index():
    return render_template("scan.html")

# Authentication routes
@app.route("/login", methods=["GET","POST"])
def login():
    cfg = load_config()
    if request.method == "POST":
        username = request.form.get("username","")
        password = request.form.get("password","")
        if username == cfg.get("admin_username") and password == cfg.get("admin_password"):
            session["admin_logged_in"] = True
            return redirect(url_for("admin"))
        else:
            return render_template("login.html", error="Invalid credentials")
    return render_template("login.html", error=None)

@app.route("/logout")
def logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("login"))

def auth_required(f):
    from functools import wraps
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapped

@app.route("/admin")
@auth_required
def admin():
    return render_template("admin.html")

@app.route("/log", methods=["POST"])
def log():
    data = request.get_json() or {}
    staff_id = data.get("staff_id")
    method = data.get("method", "qr")
    note = data.get("note", "")
    if not staff_id:
        return jsonify({"success": False, "error": "missing staff_id"}), 400
    ts = datetime.utcnow().isoformat()
    db = get_db()
    db.execute("INSERT INTO attendance (staff_id, timestamp, method, note) VALUES (?, ?, ?, ?)",
               (staff_id, ts, method, note))
    db.commit()
    return jsonify({"success": True, "staff_id": staff_id, "timestamp": ts})

@app.route("/entries")
@auth_required
def entries():
    db = get_db()
    cur = db.execute("SELECT * FROM attendance ORDER BY id DESC LIMIT 1000")
    rows = [dict(r) for r in cur.fetchall()]
    return jsonify(rows)

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0")