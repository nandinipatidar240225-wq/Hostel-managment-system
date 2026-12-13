import certifi
import os, sys, secrets, getpass
from functools import wraps
import mysql.connector
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash

if os.environ.get("DB_HOST"):  
    DB = dict(host=os.environ["DB_HOST"], port=4000,
              user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
              ssl_ca=certifi.where(), ssl_verify_cert=True, ssl_verify_identity=True)
else:                          
    DB = dict(host="localhost", user="root", password=open("db_password.txt").read().strip())
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(16)

def query(sql, args=(), one=False):
    con = mysql.connector.connect(database="hostel_db", **DB)
    try:
        cur = con.cursor(dictionary=True)
        cur.execute(sql, args)
        if cur.with_rows:
            rows = cur.fetchall()
            return (rows[0] if rows else None) if one else rows
        con.commit()
        return cur.lastrowid
    finally:
        con.close()

def init():
    con = mysql.connector.connect(**DB)
    cur = con.cursor()
    cur.execute("CREATE DATABASE IF NOT EXISTS hostel_db")
    cur.execute("USE hostel_db")
    for stmt in open("schema.sql").read().split(";"):
        if stmt.strip():
            cur.execute(stmt)
    con.close()
    if not query("SELECT id FROM users WHERE role='admin'", one=True):
        pw = getpass.getpass("Choose admin password: ")
        query("INSERT INTO users(username,password,role) VALUES('admin',%s,'admin')", (generate_password_hash(pw),))
    print("Database ready.")

@app.before_request
def csrf():
    session.setdefault("token", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("token") != session["token"]:
        abort(400)

def login_required(role=None):
    def deco(f):
        @wraps(f)
        def wrap(*a, **k):
            if "uid" not in session:
                return redirect(url_for("login"))
            if role and session["role"] != role:
                abort(403)
            return f(*a, **k)
        return wrap
    return deco

def me():
    return query("SELECT id FROM students WHERE user_id=%s", (session["uid"],), one=True)

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = query("SELECT * FROM users WHERE username=%s", (request.form["username"],), one=True)
        if u and check_password_hash(u["password"], request.form["password"]):
            session.clear()
            session.update(uid=u["id"], role=u["role"])
            return redirect(url_for("dashboard"))
        flash("Wrong username or password.")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required()
def dashboard():
    if session["role"] == "admin":
        stats = query("""SELECT (SELECT COUNT(*) FROM students) Students,
          (SELECT COALESCE(SUM(capacity),0) FROM rooms)-(SELECT COUNT(room_id) FROM students) `Vacant beds`,
          (SELECT COUNT(*) FROM fees WHERE status='Pending') `Pending fees`,
          (SELECT COUNT(*) FROM complaints WHERE status='Open') `Open complaints`""", one=True)
    else:
        stats = query("""SELECT s.name Name, s.roll `Roll no`, COALESCE(r.number,'Not allotted') Room
          FROM students s LEFT JOIN rooms r ON r.id=s.room_id WHERE s.user_id=%s""", (session["uid"],), one=True)
    return render_template("dashboard.html", stats=stats)

@app.route("/students", methods=["GET", "POST"])
@login_required("admin")
def students():
    if request.method == "POST":
        f = request.form
        if query("SELECT id FROM users WHERE username=%s", (f["roll"],), one=True):
            flash("That roll number already exists.")
        else:
            uid = query("INSERT INTO users(username,password,role) VALUES(%s,%s,'student')",
                        (f["roll"], generate_password_hash(f["password"])))
            query("INSERT INTO students(user_id,name,roll,phone) VALUES(%s,%s,%s,%s)", (uid, f["name"], f["roll"], f["phone"]))
        return redirect(url_for("students"))
    rows = query("SELECT s.*, r.number room FROM students s LEFT JOIN rooms r ON r.id=s.room_id ORDER BY s.name")
    rooms = query("""SELECT r.* FROM rooms r WHERE r.capacity >
      (SELECT COUNT(*) FROM students WHERE room_id=r.id) ORDER BY r.number""")
    return render_template("students.html", rows=rows, rooms=rooms)

@app.post("/students/<int:sid>/edit")
@login_required("admin")
def edit_student(sid):
    f = request.form
    query("UPDATE students SET name=%s, phone=%s WHERE id=%s", (f["name"], f["phone"], sid))
    if f.get("room_id"):
        free = query("""SELECT id FROM rooms r WHERE id=%s AND capacity >
          (SELECT COUNT(*) FROM students WHERE room_id=r.id)""", (f["room_id"],), one=True)
        if free:
            query("UPDATE students SET room_id=%s WHERE id=%s", (free["id"], sid))
    return redirect(url_for("students"))

@app.post("/students/<int:sid>/delete")
@login_required("admin")
def delete_student(sid):
    query("DELETE FROM users WHERE id=(SELECT user_id FROM students WHERE id=%s)", (sid,))
    return redirect(url_for("students"))

@app.route("/rooms", methods=["GET", "POST"])
@login_required("admin")
def rooms():
    if request.method == "POST":
        try:
            query("INSERT INTO rooms(number,capacity) VALUES(%s,%s)", (request.form["number"], request.form["capacity"]))
        except mysql.connector.IntegrityError:
            flash("That room number already exists.")
        return redirect(url_for("rooms"))
    rows = query("""SELECT r.number, r.capacity, COUNT(s.id) used FROM rooms r
      LEFT JOIN students s ON s.room_id=r.id GROUP BY r.id ORDER BY r.number""")
    return render_template("rooms.html", rows=rows)

@app.route("/fees", methods=["GET", "POST"])
@login_required()
def fees():
    admin = session["role"] == "admin"
    if request.method == "POST":
        if not admin:
            abort(403)
        f = request.form
        if "paid" in f:
            query("UPDATE fees SET status='Paid' WHERE id=%s", (f["paid"],))
        else:
            query("INSERT INTO fees(student_id,month,amount) VALUES(%s,%s,%s)", (f["student_id"], f["month"], f["amount"]))
        return redirect(url_for("fees"))
    sql = "SELECT f.*, s.name FROM fees f JOIN students s ON s.id=f.student_id"
    rows = query(sql) if admin else query(sql + " WHERE s.user_id=%s", (session["uid"],))
    return render_template("fees.html", rows=rows, students=query("SELECT id,name FROM students") if admin else [])

@app.route("/complaints", methods=["GET", "POST"])
@login_required()
def complaints():
    admin = session["role"] == "admin"
    if request.method == "POST":
        if admin:
            query("UPDATE complaints SET status='Resolved' WHERE id=%s", (request.form["resolve"],))
        else:
            query("INSERT INTO complaints(student_id,message) VALUES(%s,%s)", (me()["id"], request.form["message"]))
        return redirect(url_for("complaints"))
    sql = "SELECT c.*, s.name FROM complaints c JOIN students s ON s.id=c.student_id"
    rows = query(sql) if admin else query(sql + " WHERE s.user_id=%s", (session["uid"],))
    return render_template("complaints.html", rows=rows)

if __name__ == "__main__":
    if "init" in sys.argv:
        init()
    else:
        app.run(debug=True)
