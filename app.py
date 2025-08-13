# app.py
from flask import Flask, request, jsonify, g, render_template
from flask_cors import CORS
import sqlite3
import os
from datetime import datetime

DB = os.environ.get("LEADERBOARD_DB", "leaderboard.db")
app = Flask(
    __name__,
    template_folder="templates",  # where index.html goes
    static_folder="static"        # where javascript/, images/ etc go
)

# allow both /api/leaderboard and /api/leaderboard/
app.url_map.strict_slashes = False

# Em produção restrinja o CORS ao domínio do seu frontend
CORS(app)

def get_db():
    db = getattr(g, "_db", None)
    if db is None:
        db = g._db = sqlite3.connect(DB, detect_types=sqlite3.PARSE_DECLTYPES)
        db.row_factory = sqlite3.Row
    return db

def init_db():
    need_init = not os.path.exists(DB)
    db = sqlite3.connect(DB)
    db.execute("PRAGMA journal_mode=WAL;")
    if need_init:
        cursor = db.cursor()
        cursor.execute("""
        CREATE TABLE leaderboard (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL,
          time_ms INTEGER NOT NULL,
          time_str TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        """)
        cursor.execute("CREATE INDEX idx_time_ms ON leaderboard(time_ms);")
        db.commit()
    db.close()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, "_db", None)
    if db is not None:
        db.close()

# serve a página principal
@app.route("/")
def index():
    return render_template("index.html")

# leaderboard endpoints (GET + POST)
@app.route("/api/leaderboard", methods=["POST"])
def post_score():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "anon").strip()[:30]
    try:
        time_ms = int(data.get("time_ms", 0))
    except (ValueError, TypeError):
        return jsonify({"error": "time_ms must be integer"}), 400

    if time_ms < 0:
        return jsonify({"error": "time_ms must be >= 0"}), 400

    time_str = (data.get("time_str") or "")[:50]
    created_at = datetime.utcnow().isoformat()

    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO leaderboard (name, time_ms, time_str, created_at) VALUES (?,?,?,?)",
            (name, time_ms, time_str, created_at),
        )
        db.commit()
        inserted_id = cur.lastrowid
    except Exception as e:
        app.logger.exception("DB insert failed")
        return jsonify({"error": "database error"}), 500

    return jsonify({"ok": True, "id": inserted_id}), 201

@app.route("/api/leaderboard", methods=["GET"])
def get_scores():
    try:
        limit = int(request.args.get("limit", 12))
    except (ValueError, TypeError):
        limit = 12
    limit = max(1, min(limit, 100))

    try:
        offset = int(request.args.get("offset", 0))
    except (ValueError, TypeError):
        offset = 0
    offset = max(0, offset)

    db = get_db()
    cursor = db.execute(
        "SELECT id, name, time_ms, time_str, created_at FROM leaderboard ORDER BY time_ms ASC LIMIT ? OFFSET ?",
        (limit, offset),
    )
    rows = [dict(r) for r in cursor.fetchall()]
    return jsonify(rows)

if __name__ == "__main__":
    init_db()
    print(app.url_map)
    app.run(host="0.0.0.0", port=5000, debug=True)