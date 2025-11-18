# app.py -------------------------------------------------------
"""
Requirements:
pip install flask pymysql werkzeug

Before running:
1) Start XAMPP (Apache + MySQL)
2) Create database in phpMyAdmin: myheadstyle
3) Run these SQL statements (SQL tab in phpMyAdmin):

CREATE DATABASE IF NOT EXISTS myheadstyle CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;

USE myheadstyle;

CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(100) UNIQUE NOT NULL,
  password VARCHAR(255) NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS edits (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT,
  image VARCHAR(255),
  feature VARCHAR(100),
  option_index INT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);
"""
# ---------------------------------------------------------------

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import pymysql
import os
import uuid
import base64

# ----------------- CONFIG -----------------
app = Flask(__name__)
app.secret_key = "replace_with_a_secure_random_secret"  # Ganti dengan secret aman

# Upload settings
BASE_DIR = os.path.dirname(__file__)
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16MB

ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".gif"}

# MySQL / XAMPP config
DB_CONFIG = {
    "host": "127.0.0.1",
    "user": "root",
    "password": "",         # default XAMPP biasanya kosong, ubah jika ada password
    "database": "myheadstyle",
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor
}

# ----------------- DB HELPERS -----------------
def get_db_conn():
    return pymysql.connect(**DB_CONFIG)

# ----------------- AUTH DECORATOR -----------------
def login_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Silakan login terlebih dahulu.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

# ----------------- ROUTES -----------------
@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("choose"))
    return redirect(url_for("login"))

# LOGIN (GET/POST)
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Masukkan username dan password.", "danger")
            return render_template("login.html")

        conn = get_db_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id, password FROM users WHERE username=%s", (username,))
                user = cur.fetchone()
                if user and check_password_hash(user["password"], password):
                    session["user_id"] = user["id"]
                    session["username"] = username
                    flash("Login berhasil.", "success")
                    return redirect(url_for("choose"))
                else:
                    flash("Username atau password salah.", "danger")
        finally:
            conn.close()

    return render_template("login.html")

# REGISTER
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        if not username or not password:
            flash("Username & password wajib diisi.", "danger")
            return render_template("register.html")

        if password != confirm:
            flash("Konfirmasi password tidak cocok.", "danger")
            return render_template("register.html")

        hashed = generate_password_hash(password)

        conn = get_db_conn()
        try:
            with conn.cursor() as cur:
                try:
                    cur.execute("INSERT INTO users (username, password) VALUES (%s, %s)",
                                (username, hashed))
                    conn.commit()
                    flash("Registrasi berhasil. Silakan login.", "success")
                    return redirect(url_for("login"))
                except pymysql.err.IntegrityError:
                    flash("Username sudah dipakai.", "danger")
        finally:
            conn.close()

    return render_template("register.html")

# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    flash("Anda telah logout.", "info")
    return redirect(url_for("login"))

# DASHBOARD (opsional)
@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", username=session.get("username"))

# CHOOSE (pilih camera/galeri)
@app.route("/choose", methods=["GET"])
@login_required
def choose():
    return render_template("choose.html")

# UPLOAD endpoint — handles both file upload and camera dataURL
@app.route("/upload", methods=["POST"])
@login_required
def upload():
    # 1) multipart form upload (file)
    if "file" in request.files:
        f = request.files["file"]
        if f.filename == "":
            return jsonify({"error": "empty filename"}), 400
        filename = secure_filename(f.filename)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in ALLOWED_EXT:
            return jsonify({"error": "invalid ext"}), 400
        outname = f"{uuid.uuid4().hex}{ext}"
        outpath = os.path.join(app.config["UPLOAD_FOLDER"], outname)
        f.save(outpath)
        session["uploaded_image"] = outname
        return jsonify({"status": "ok", "filename": outname})

    # 2) JSON with dataURL (camera)
    data = request.get_json(silent=True)
    if data and ("dataURL" in data or "dataUrl" in data):
        data_url = data.get("dataURL") or data.get("dataUrl")
        try:
            header, encoded = data_url.split(",", 1)
            binary = base64.b64decode(encoded)
            ext = ".png" if "png" in header else ".jpg"
            outname = f"{uuid.uuid4().hex}{ext}"
            outpath = os.path.join(app.config["UPLOAD_FOLDER"], outname)
            with open(outpath, "wb") as fh:
                fh.write(binary)
            session["uploaded_image"] = outname
            return jsonify({"status": "ok", "filename": outname})
        except Exception as e:
            return jsonify({"error": "invalid dataURL", "msg": str(e)}), 400

    return jsonify({"error": "no file or dataURL provided"}), 400

# GO TO PROCESS (redirect to process page)
@app.route("/go_process")
@login_required
def go_process():
    if "uploaded_image" not in session:
        flash("Belum ada gambar yang diunggah.", "warning")
        return redirect(url_for("choose"))
    return redirect(url_for("process"))

# PROCESS page (show processing UI)
@app.route("/process")
@login_required
def process():
    img = session.get("uploaded_image")
    if not img:
        return redirect(url_for("choose"))
    return render_template("process.html", image=img)

# EDIT page (main edit UI)
@app.route("/edit")
@login_required
def edit():
    img = session.get("uploaded_image")
    if not img:
        flash("Pilih gambar dulu.", "warning")
        return redirect(url_for("choose"))
    return render_template("edit.html", image=img)

# SAVE edited image (receive dataURL)
@app.route("/save", methods=["POST"])
@login_required
def save_edited_image():
    data = request.get_json(silent=True)
    if not data or "dataURL" not in data:
        return jsonify({"error": "no dataURL"}), 400
    data_url = data["dataURL"]
    try:
        header, encoded = data_url.split(",", 1)
        binary = base64.b64decode(encoded)
        ext = ".png" if "png" in header else ".jpg"
        outname = f"edited_{uuid.uuid4().hex}{ext}"
        outpath = os.path.join(app.config["UPLOAD_FOLDER"], outname)
        with open(outpath, "wb") as fh:
            fh.write(binary)
        # Optionally save info to DB or session
        return jsonify({"status": "ok", "file_url": url_for("static", filename=f"uploads/{outname}")})
    except Exception as e:
        return jsonify({"error": "invalid dataURL", "msg": str(e)}), 400

# SAVE_EDIT: save chosen feature into edits table (feature, option index)
@app.route("/save_edit", methods=["POST"])
@login_required
def save_edit():
    feature = request.form.get("feature")
    option_index = request.form.get("option_index")
    image = session.get("uploaded_image")
    if not image:
        return jsonify({"error": "no image"}), 400

    conn = get_db_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO edits (user_id, image, feature, option_index) VALUES (%s, %s, %s, %s)",
                (session["user_id"], image, feature, option_index)
            )
            conn.commit()
        return jsonify({"status": "ok"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

# CHATBOT dummy (returns simple replies)
@app.route("/chatbot", methods=["POST"])
@login_required
def chatbot_api():
    msg = request.form.get("message", "").lower()
    if "rambut" in msg:
        reply = "Menurutku model rambut pendek atau bob bakal cocok 😊"
    elif "kacamata" in msg:
        reply = "Kacamata bulat atau aviator bisa jadi pilihan bagus!"
    else:
        reply = "Menarik! Aku bantu pilih gaya yang cocok ya 💕"
    return jsonify({"reply": reply})

# GET user edits history (optional)
@app.route("/history")
@login_required
def history():
    conn = get_db_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM edits WHERE user_id=%s ORDER BY created_at DESC", (session["user_id"],))
            rows = cur.fetchall()
        return render_template("history.html", edits=rows)
    finally:
        conn.close()

# ----------------- UTILITY -----------------
def get_db_conn():
    # small helper to centralize DB config (uses DB_CONFIG above)
    return pymysql.connect(**DB_CONFIG)

# ----------------- RUN -----------------
if __name__ == "__main__":
    # ensure upload folder exists
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    app.run(debug=True, host="127.0.0.1", port=5000)
