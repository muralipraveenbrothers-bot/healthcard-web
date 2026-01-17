import os, sqlite3
import pandas as pd
from datetime import datetime, timedelta
from flask import (
    Flask, render_template, request,
    redirect, session, jsonify, send_file
)
from werkzeug.utils import secure_filename

# ================= APP CONFIG =================
app = Flask(__name__)
app.secret_key = "hospital_secret_key"

DB = "healthcard_web.db"
UPLOAD_PHOTO = "static/uploads/photos"
os.makedirs(UPLOAD_PHOTO, exist_ok=True)

# ================= DATABASE =================
def get_db():
    return sqlite3.connect(DB)

with get_db() as con:
    con.execute("""
    CREATE TABLE IF NOT EXISTS users (
        username TEXT PRIMARY KEY,
        password TEXT,
        role TEXT
    )
    """)
    con.execute("""
    CREATE TABLE IF NOT EXISTS cards (
        card_no TEXT PRIMARY KEY,
        name TEXT,
        age TEXT,
        sex TEXT,
        mobile TEXT,
        village TEXT,
        mandal TEXT,
        district TEXT,
        category TEXT,
        photo TEXT,
        reg_date TEXT,
        valid_till TEXT
    )
    """)
    con.execute(
        "INSERT OR IGNORE INTO users VALUES ('admin','admin123','ADMIN')"
    )
    con.commit()

# ================= LOGIN =================
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form["username"]
        p = request.form["password"]
        db = get_db()
        cur = db.execute(
            "SELECT role FROM users WHERE username=? AND password=?",
            (u, p)
        )
        r = cur.fetchone()
        if r:
            session["user"] = u
            session["role"] = r[0]
        if r[0] == "ADMIN":
            return redirect("/admin/dashboard")
        else:
            return redirect("/scan")
    return render_template("login.html")

# ================= LOGOUT =================
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ================= SCAN =================
@app.route("/scan")
def scan():
    if "user" not in session:
        return redirect("/")
    return render_template("scan.html")

# ================= OPEN BY QR =================
@app.route("/open/<card_no>")
def open_card(card_no):
    return redirect(f"/register?card={card_no}")

# ================= REGISTER =================
@app.route("/register", methods=["GET", "POST"])
def register():
    if "user" not in session:
        return redirect("/")

    if request.method == "POST":
        f = request.form
        card = f["card_no"]

        photo_file = request.files.get("photo")
        filename = None
        if photo_file and photo_file.filename:
            filename = secure_filename(card + ".jpg")
            photo_file.save(os.path.join(UPLOAD_PHOTO, filename))

        reg = datetime.now().strftime("%Y-%m-%d")
        valid = (datetime.now() + timedelta(days=365)).strftime("%Y-%m-%d")

        db = get_db()
        db.execute("""
            INSERT OR REPLACE INTO cards
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            card, f["name"], f["age"], f["sex"], f["mobile"],
            f["village"], f["mandal"], f["district"],
            f["category"], filename, reg, valid
        ))
        db.commit()
        return redirect("/scan")

    return render_template("register.html", card=request.args.get("card"))

# ================= API FOR QR =================
@app.route("/qr/<code>")
def qr(code):
    return jsonify({"card": code})

# ================= ADMIN DASHBOARD =================
@app.route("/admin/dashboard")
def admin_dashboard():
    if session.get("role") != "ADMIN":
        return redirect("/scan")

    db = get_db()

    total_cards = db.execute(
        "SELECT COUNT(*) FROM cards"
    ).fetchone()[0]

    today_cards = db.execute(
        "SELECT COUNT(*) FROM cards WHERE reg_date = DATE('now')"
    ).fetchone()[0]

    total_amount = total_cards * 360

    villages = db.execute(
        "SELECT COUNT(DISTINCT village) FROM cards"
    ).fetchone()[0]

    return render_template(
        "admin_dashboard.html",
        total_cards=total_cards,
        today_cards=today_cards,
        total_amount=total_amount,
        villages=villages
    )

# ================= ANALYTICS: VILLAGE =================
@app.route("/analytics/village")
def analytics_village():
    if session.get("role") != "ADMIN":
        return redirect("/scan")

    filter_type = request.args.get("filter", "all")
    db = get_db()

    if filter_type == "today":
        q = "SELECT village, COUNT(*) FROM cards WHERE reg_date=DATE('now') GROUP BY village"
    elif filter_type == "month":
        q = """SELECT village, COUNT(*) FROM cards
               WHERE strftime('%Y-%m', reg_date)=strftime('%Y-%m','now')
               GROUP BY village"""
    else:
        q = "SELECT village, COUNT(*) FROM cards GROUP BY village"

    data = db.execute(q).fetchall()
    return render_template("analytics_village.html", data=data, filter=filter_type)

# ================= ANALYTICS: MANDAL =================
@app.route("/analytics/mandal")
def analytics_mandal():
    if session.get("role") != "ADMIN":
        return redirect("/scan")

    data = get_db().execute(
        "SELECT mandal, COUNT(*) FROM cards GROUP BY mandal"
    ).fetchall()
    return render_template("analytics_mandal.html", data=data)

# ================= ANALYTICS: DISTRICT =================
@app.route("/analytics/district")
def analytics_district():
    if session.get("role") != "ADMIN":
        return redirect("/scan")

    data = get_db().execute(
        "SELECT district, COUNT(*) FROM cards GROUP BY district"
    ).fetchall()
    return render_template("analytics_district.html", data=data)

# ================= EXPORT TO EXCEL =================
@app.route("/analytics/export")
def export_excel():
    if session.get("role") != "ADMIN":
        return redirect("/scan")

    df = pd.read_sql_query("""
        SELECT village, mandal, district, COUNT(*) AS total
        FROM cards
        GROUP BY village, mandal, district
    """, get_db())

    path = "analytics_report.xlsx"
    df.to_excel(path, index=False)
    return send_file(path, as_attachment=True)

# ================= USER MANAGEMENT =================
@app.route("/admin/users", methods=["GET","POST"])
def manage_users():
    if session.get("role") != "ADMIN":
        return redirect("/scan")

    db = get_db()
    if request.method == "POST":
        db.execute(
            "INSERT INTO users VALUES (?,?,?)",
            (
                request.form["username"],
                request.form["password"],
                request.form["role"]
            )
        )
        db.commit()

    users = db.execute("SELECT username, role FROM users").fetchall()
    return render_template("users.html", users=users)

# ================= RUN =================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)

    