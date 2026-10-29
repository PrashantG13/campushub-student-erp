import os
from functools import wraps
from datetime import date
from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from werkzeug.security import check_password_hash

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "replace-this-secret-key")
DB = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "campushub_erp"),
    "port": int(os.getenv("DB_PORT", "3306")),
}

def connect():
    return mysql.connector.connect(
        **DB,
        ssl_disabled=False
    )

def fetch(sql, params=(), one=False):
    con = connect()
    cur = con.cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        return cur.fetchone() if one else cur.fetchall()
    finally:
        cur.close()
        con.close()

def execute(sql, params=()):
    con = connect()
    cur = con.cursor()
    try:
        cur.execute(sql, params)
        con.commit()
        return cur.lastrowid
    finally:
        cur.close()
        con.close()

def require_login(role=None):
    def deco(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("dashboard"))
            return fn(*args, **kwargs)
        return wrapped
    return deco

@app.template_filter("datefmt")
def datefmt(value):
    return value.strftime("%d %b %Y") if hasattr(value, "strftime") else (value or "—")

@app.route("/")
def index():
    return redirect(url_for("dashboard") if session.get("user_id") else url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = fetch("SELECT * FROM users WHERE email=%s AND is_active=1", (email,), one=True)
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@require_login()
def dashboard():
    if session["role"] == "admin":
        stats = {
            "students": fetch("SELECT COUNT(*) n FROM students", one=True)["n"],
            "courses": fetch("SELECT COUNT(*) n FROM courses", one=True)["n"],
            "notices": fetch("SELECT COUNT(*) n FROM notices", one=True)["n"],
            "fees_due": fetch("SELECT COUNT(*) n FROM fee_records WHERE status!='Paid'", one=True)["n"],
        }
        notices = fetch("SELECT * FROM notices ORDER BY created_at DESC LIMIT 5")
        students = fetch("SELECT s.*,u.email FROM students s JOIN users u ON u.id=s.user_id ORDER BY s.full_name LIMIT 6")
        return render_template("admin_dashboard.html", stats=stats, notices=notices, students=students)
    student = fetch("""SELECT s.*,u.email FROM students s JOIN users u ON u.id=s.user_id
                       WHERE s.user_id=%s""", (session["user_id"],), one=True)
    if not student:
        return render_template("student_dashboard.html", student=None, attendance_pct=0, recent_attendance=[],
                               timetable=[], notices=[], result_count=0, fee=None)
    sid = student["id"]
    att = fetch("""SELECT COUNT(*) total, SUM(status='Present') present
                   FROM attendance WHERE student_id=%s""", (sid,), one=True)
    pct = round((att["present"] or 0) * 100 / att["total"]) if att["total"] else 0
    recent_attendance = fetch("SELECT * FROM attendance WHERE student_id=%s ORDER BY attendance_date DESC LIMIT 5", (sid,))
    timetable = fetch("""SELECT t.*,c.course_code,c.course_name FROM timetable t JOIN courses c ON c.id=t.course_id
                         WHERE t.class_name=%s ORDER BY FIELD(t.day_name,'Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'),t.start_time LIMIT 8""",
                      (student["class_name"],))
    notices = fetch("SELECT * FROM notices ORDER BY created_at DESC LIMIT 4")
    result_count = fetch("SELECT COUNT(*) n FROM results WHERE student_id=%s", (sid,), one=True)["n"]
    fee = fetch("SELECT * FROM fee_records WHERE student_id=%s ORDER BY due_date DESC LIMIT 1", (sid,), one=True)
    return render_template("student_dashboard.html", student=student, attendance_pct=pct,
                           recent_attendance=recent_attendance, timetable=timetable, notices=notices,
                           result_count=result_count, fee=fee)

@app.route("/profile")
@require_login("student")
def profile():
    student = fetch("""SELECT s.*,u.email FROM students s JOIN users u ON u.id=s.user_id
                       WHERE s.user_id=%s""", (session["user_id"],), one=True)
    return render_template("profile.html", student=student)

@app.route("/attendance")
@require_login()
def attendance():
    if session["role"] == "admin":
        records = fetch("""SELECT a.*,s.full_name,s.roll_no,s.class_name FROM attendance a
                           JOIN students s ON s.id=a.student_id
                           ORDER BY a.attendance_date DESC,s.class_name,s.roll_no LIMIT 250""")
        return render_template("attendance.html", records=records, admin=True)
    student = fetch("SELECT id FROM students WHERE user_id=%s", (session["user_id"],), one=True)
    records = fetch("SELECT * FROM attendance WHERE student_id=%s ORDER BY attendance_date DESC", (student["id"],)) if student else []
    return render_template("attendance.html", records=records, admin=False)

@app.route("/admin/attendance/mark", methods=["GET", "POST"])
@require_login("admin")
def mark_attendance():
    chosen_date = request.values.get("attendance_date", date.today().isoformat())
    try:
        date.fromisoformat(chosen_date)
    except ValueError:
        chosen_date = date.today().isoformat()
    students = fetch("SELECT * FROM students ORDER BY class_name,roll_no")
    if request.method == "POST":
        for student in students:
            status = request.form.get(f"status_{student['id']}", "Absent")
            if status not in ("Present", "Absent", "Late"):
                status = "Absent"
            execute("""INSERT INTO attendance(student_id,attendance_date,status,marked_by)
                       VALUES(%s,%s,%s,%s)
                       ON DUPLICATE KEY UPDATE status=VALUES(status),marked_by=VALUES(marked_by)""",
                    (student["id"], chosen_date, status, session["user_id"]))
        flash("Attendance saved.", "success")
        return redirect(url_for("mark_attendance", attendance_date=chosen_date))
    existing = fetch("SELECT student_id,status FROM attendance WHERE attendance_date=%s", (chosen_date,))
    statuses = {r["student_id"]: r["status"] for r in existing}
    return render_template("mark_attendance.html", students=students, chosen_date=chosen_date, statuses=statuses)

@app.route("/timetable")
@require_login()
def timetable():
    if session["role"] == "admin":
        entries = fetch("""SELECT t.*,c.course_code,c.course_name FROM timetable t JOIN courses c ON c.id=t.course_id
                           ORDER BY t.class_name,FIELD(t.day_name,'Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'),t.start_time""")
    else:
        s = fetch("SELECT class_name FROM students WHERE user_id=%s", (session["user_id"],), one=True)
        entries = fetch("""SELECT t.*,c.course_code,c.course_name FROM timetable t JOIN courses c ON c.id=t.course_id
                           WHERE t.class_name=%s ORDER BY FIELD(t.day_name,'Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'),t.start_time""",
                        (s["class_name"],)) if s else []
    return render_template("timetable.html", entries=entries)

@app.route("/results")
@require_login()
def results():
    if session["role"] == "admin":
        data = fetch("""SELECT r.*,s.full_name,s.roll_no,c.course_code,c.course_name FROM results r
                        JOIN students s ON s.id=r.student_id JOIN courses c ON c.id=r.course_id
                        ORDER BY r.semester DESC,s.roll_no""")
    else:
        s = fetch("SELECT id FROM students WHERE user_id=%s", (session["user_id"],), one=True)
        data = fetch("""SELECT r.*,c.course_code,c.course_name FROM results r JOIN courses c ON c.id=r.course_id
                        WHERE r.student_id=%s ORDER BY r.semester DESC""", (s["id"],)) if s else []
    return render_template("results.html", results=data, admin=session["role"]=="admin")

@app.route("/fees")
@require_login()
def fees():
    if session["role"] == "admin":
        records = fetch("""SELECT f.*,s.full_name,s.roll_no FROM fee_records f JOIN students s ON s.id=f.student_id
                           ORDER BY f.due_date DESC""")
    else:
        s = fetch("SELECT id FROM students WHERE user_id=%s", (session["user_id"],), one=True)
        records = fetch("SELECT * FROM fee_records WHERE student_id=%s ORDER BY due_date DESC", (s["id"],)) if s else []
    return render_template("fees.html", records=records, admin=session["role"]=="admin")

@app.route("/notices")
@require_login()
def notices():
    data = fetch("SELECT * FROM notices ORDER BY created_at DESC")
    return render_template("notices.html", notices=data)

@app.route("/admin/notices/new", methods=["GET", "POST"])
@require_login("admin")
def new_notice():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        body = request.form.get("body", "").strip()
        category = request.form.get("category", "General")
        if title and body:
            execute("INSERT INTO notices(title,body,category,created_by) VALUES(%s,%s,%s,%s)",
                    (title, body, category, session["user_id"]))
            flash("Notice published.", "success")
            return redirect(url_for("notices"))
        flash("Enter a title and notice details.", "error")
    return render_template("new_notice.html")

@app.route("/admin/students")
@require_login("admin")
def students():
    data = fetch("""SELECT s.*,u.email FROM students s JOIN users u ON u.id=s.user_id
                    ORDER BY s.class_name,s.roll_no""")
    return render_template("students.html", students=data)

@app.route("/admin/students/new", methods=["GET", "POST"])
@require_login("admin")
def new_student():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        roll = request.form.get("roll_no", "").strip()
        class_name = request.form.get("class_name", "").strip()
        department = request.form.get("department", "CSE").strip()
        password = request.form.get("password", "Student@123")
        if not all([name, email, roll, class_name, password]):
            flash("Complete all required fields.", "error")
        else:
            try:
                from werkzeug.security import generate_password_hash
                uid = execute("INSERT INTO users(name,email,password_hash,role) VALUES(%s,%s,%s,'student')",
                              (name, email, generate_password_hash(password)))
                execute("INSERT INTO students(user_id,full_name,roll_no,class_name,department) VALUES(%s,%s,%s,%s,%s)",
                        (uid, name, roll, class_name, department))
                flash("Student account created.", "success")
                return redirect(url_for("students"))
            except mysql.connector.IntegrityError:
                flash("Email or roll number already exists.", "error")
    return render_template("new_student.html")

@app.errorhandler(mysql.connector.Error)
def db_error(error):
    app.logger.exception("Database connection/query failed")
    return render_template("error.html"), 500

if __name__ == "__main__":
    app.run(debug=True)
