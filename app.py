from flask import Flask, render_template, request, redirect, url_for, session, send_file, flash
import sqlite3, os, io
from werkzeug.security import generate_password_hash, check_password_hash
from flask import g
from flask import make_response
from datetime import timedelta

APP_DIR = os.path.dirname(__file__)
DB_PATH = os.path.join(APP_DIR, "database.db")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY","dev-secret-key-change")
app.permanent_session_lifetime = timedelta(hours=8)

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def query_db(query, args=(), one=False):
    cur = get_db().execute(query, args)
    rv = cur.fetchall()
    cur.close()
    return (rv[0] if rv else None) if one else rv

def execute_db(query, args=()):
    con = get_db()
    cur = con.cursor()
    cur.execute(query, args)
    con.commit()
    return cur.lastrowid

@app.route("/")
def index():
    if "user_id" in session:
        role = session.get("role")
        if role == "admin":
            return redirect(url_for("dashboard_admin"))
        else:
            return redirect(url_for("dashboard_tutor"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        username = request.form["username"]
        password = request.form["password"]
        user = query_db("SELECT * FROM users WHERE username=?",(username,), one=True)
        if user and check_password_hash(user["password"], password):
            session.permanent = True
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            flash("Login berhasil", "success")
            return redirect(url_for("index"))
        flash("Login gagal. Cek username/password.", "danger")
    return render_template("login.html", title="Login")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/admin")
def dashboard_admin():
    if session.get("role")!="admin":
        return redirect(url_for("login"))
    students = query_db("SELECT * FROM students ORDER BY id")
    tutors = query_db("SELECT id, username, role FROM users WHERE role='tutor'")
    return render_template("dashboard_admin.html", students=students, tutors=tutors, title="Dashboard Admin")

@app.route("/tutor")
def dashboard_tutor():
    if session.get("role")!="tutor":
        return redirect(url_for("login"))
    students = query_db("SELECT * FROM students ORDER BY id")
    return render_template("dashboard_tutor.html", students=students, title="Dashboard Tutor")

@app.route("/admin/students/add", methods=["GET","POST"])
def add_student():
    if session.get("role")!="admin":
        return redirect(url_for("login"))
    if request.method=="POST":
        name = request.form["name"]
        nisn = request.form.get("nisn","")
        program = request.form.get("program","Paket B")
        execute_db("INSERT INTO students (name, nisn, program) VALUES (?,?,?)",(name, nisn, program))
        return redirect(url_for("dashboard_admin"))
    return render_template("add_student.html")

@app.route("/nilai/<int:student_id>", methods=["GET","POST"])
def nilai(student_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    student = query_db("SELECT * FROM students WHERE id=?",(student_id,), one=True)
    if not student:
        return "Siswa tidak ditemukan", 404
    if student["program"]=="Paket B":
        subjects = get_subjects_b()
    else:
        subjects = get_subjects_c()
    scores = query_db("SELECT * FROM scores WHERE student_id=? ORDER BY semester, subject_id",(student_id,))
    if request.method=="POST":
        semester = int(request.form.get("semester",1))
        for idx, subj in enumerate(subjects, start=1):
            key_n = f"n_{idx}"
            key_c = f"c_{idx}"
            val = request.form.get(key_n,"").strip()
            note = request.form.get(key_c,"").strip()
            execute_db("DELETE FROM scores WHERE student_id=? AND semester=? AND subject_id=?",(student_id, semester, idx))
            if val != "":
                execute_db("INSERT INTO scores (student_id, semester, subject_id, score, note) VALUES (?,?,?,?,?)",(student_id, semester, idx, val, note))
        return redirect(url_for("nilai", student_id=student_id))
    by_sem = {}
    for row in scores:
        by_sem.setdefault(row["semester"], {})[row["subject_id"]] = row
    return render_template("nilai.html", student=student, subjects=subjects, by_sem=by_sem)

@app.route("/rapor/<int:student_id>")
def rapor(student_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    student = query_db("SELECT * FROM students WHERE id=?",(student_id,), one=True)
    if not student:
        return "Siswa tidak ditemukan", 404
    subjects = get_subjects_b() if student["program"]=="Paket B" else get_subjects_c()
    scores = query_db("SELECT * FROM scores WHERE student_id=? ORDER BY semester, subject_id",(student_id,))
    by_sem = {}
    for row in scores:
        by_sem.setdefault(row["semester"], {})[row["subject_id"]] = row
    return render_template("rapor.html", student=student, subjects=subjects, by_sem=by_sem, kepala="Mustaqim, S.Pd")

@app.route("/admin/settings", methods=["GET","POST"])
def settings():
    if session.get("role")!="admin":
        return redirect(url_for("login"))
    if request.method=="POST":
        flash("Pengaturan disimpan (sementara belum persist).", "success")
        return redirect(url_for("dashboard_admin"))
    return render_template("pengaturan.html")

def get_subjects_b():
    return [
        "Pendidikan Agama dan Budi Pekerti",
        "Pendidikan Pancasila dan Kewarganegaraan",
        "Bahasa Indonesia",
        "Bahasa Inggris",
        "Matematika",
        "Ilmu Pengetahuan Alam",
        "Ilmu Pengetahuan Sosial",
        "Seni Budaya",
        "Pendidikan Jasmani, Olahraga, dan Kesehatan",
        "Prakarya / Keterampilan",
        "Informatika"
    ]

def get_subjects_c():
    return [
        "Pendidikan Agama dan Budi Pekerti",
        "Pendidikan Pancasila dan Kewarganegaraan",
        "Bahasa Indonesia",
        "Bahasa Inggris",
        "Matematika",
        "Fisika",
        "Kimia",
        "Biologi",
        "Ekonomi",
        "Sosiologi",
        "Geografi",
        "Sejarah Indonesia",
        "Antropologi",
        "Seni Budaya",
        "Informatika",
        "Pendidikan Jasmani, Olahraga, dan Kesehatan"
    ]

if __name__=="__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
