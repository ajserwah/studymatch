
import sqlite3
import json
import os
import psycopg2
from psycopg2.extras import RealDictCursor

from datetime import date

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from recommendation import calculate_match


app = Flask(__name__)

app.secret_key = "change-this-to-a-random-secret-before-deployment"

DATABASE = "studymatch.db"
DATABASE_URL = os.environ.get("DATABASE_URL")


class PostgresConnection:
    """Small compatibility wrapper so the existing routes can keep using execute()."""

    def __init__(self, database_url):
        self.connection = psycopg2.connect(
            database_url,
            sslmode="require",
            cursor_factory=RealDictCursor
        )

    def execute(self, sql, parameters=()):
        sql = sql.replace("?", "%s")
        sql = sql.replace(
            "INTEGER PRIMARY KEY AUTOINCREMENT",
            "SERIAL PRIMARY KEY"
        )
        cursor = self.connection.cursor()
        cursor.execute(sql, parameters)
        return cursor

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_db():
    if DATABASE_URL:
        return PostgresConnection(DATABASE_URL)

    # Keep SQLite available for local development.
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# ==========================================
# CREATE DATABASE TABLES
# ==========================================

def init_db():

    connection = get_db()

    # Students table
    connection.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            courses TEXT DEFAULT '[]',
            strengths TEXT DEFAULT '[]',
            needs_help TEXT DEFAULT '[]',
            availability TEXT DEFAULT '[]',
            study_preference TEXT DEFAULT ''
        )
    """)

    # Connections table
    connection.execute("""
        CREATE TABLE IF NOT EXISTS connections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(sender_id, receiver_id),
            FOREIGN KEY(sender_id) REFERENCES students(id),
            FOREIGN KEY(receiver_id) REFERENCES students(id)
        )
    """)

    # Study sessions table
    connection.execute("""
        CREATE TABLE IF NOT EXISTS study_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            organizer_id INTEGER NOT NULL,
            partner_id INTEGER NOT NULL,
            course TEXT NOT NULL,
            session_date TEXT NOT NULL,
            session_time TEXT NOT NULL,
            location TEXT,
            meeting_link TEXT,
            notes TEXT,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(organizer_id) REFERENCES students(id),
            FOREIGN KEY(partner_id) REFERENCES students(id)
        )
    """)

    connection.commit()
    connection.close()


# ==========================================
# GET ALL STUDENTS
# ==========================================

def get_database_students():

    connection = get_db()

    rows = connection.execute("""
        SELECT * FROM students
    """).fetchall()

    connection.close()

    students = []

    for row in rows:

        student = dict(row)

        student["courses"] = json.loads(
            student["courses"] or "[]"
        )

        student["strengths"] = json.loads(
            student["strengths"] or "[]"
        )

        student["needs_help"] = json.loads(
            student["needs_help"] or "[]"
        )

        student["availability"] = json.loads(
            student["availability"] or "[]"
        )

        students.append(student)

    return students


# ==========================================
# GET ONE STUDENT
# ==========================================

def get_student(student_id):

    students = get_database_students()

    return next(
        (
            student for student in students
            if student["id"] == student_id
        ),
        None
    )


# ==========================================
# HOMEPAGE
# ==========================================

@app.route("/")
def home():

    return render_template("index.html")


# ==========================================
# REGISTRATION
# ==========================================

@app.route("/register", methods=["GET", "POST"])
def register():

    error = None

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password or not confirm_password:

            error = "Please complete all the fields."

        elif not email.endswith("@ashesi.edu.gh"):

            error = "Please use your Ashesi University email."

        elif len(password) < 8:

            error = "Your password must be at least 8 characters long."

        elif password != confirm_password:

            error = "Your passwords do not match."

        else:

            connection = get_db()

            try:

                password_hash = generate_password_hash(password)

                connection.execute("""
                    INSERT INTO students (
                        name,
                        email,
                        password_hash
                    )
                    VALUES (?, ?, ?)
                """, (
                    name,
                    email,
                    password_hash
                ))

                connection.commit()

                return redirect(url_for("login"))

            except (sqlite3.IntegrityError, psycopg2.IntegrityError):

                error = "An account with this email already exists."

            finally:

                connection.close()

    return render_template(
        "register.html",
        error=error
    )


# ==========================================
# LOGIN
# ==========================================

@app.route("/login", methods=["GET", "POST"])
def login():

    error = None

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db()

        student = connection.execute("""
            SELECT * FROM students
            WHERE email = ?
        """, (email,)).fetchone()

        connection.close()

        if student and check_password_hash(
            student["password_hash"],
            password
        ):

            session.clear()

            session["student_id"] = student["id"]
            session["student_name"] = student["name"]

            if not student["courses"] or student["courses"] == "[]":

                return redirect(url_for("complete_profile"))

            return redirect(url_for("dashboard"))

        else:

            error = "Incorrect email or password. Please try again."

    return render_template(
        "login.html",
        error=error
    )


# ==========================================
# LOGOUT
# ==========================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# ==========================================
# COMPLETE ACADEMIC PROFILE
# ==========================================

@app.route("/complete-profile", methods=["GET", "POST"])
def complete_profile():

    if "student_id" not in session:

        return redirect(url_for("login"))

    error = None

    if request.method == "POST":

        courses = request.form.getlist("courses")
        strengths = request.form.getlist("strengths")
        needs_help = request.form.getlist("needs_help")
        availability = request.form.getlist("availability")

        study_preference = request.form.get(
            "study_preference", ""
        )

        if not courses:

            error = "Please select at least one course."

        elif not strengths:

            error = "Please select at least one strength."

        elif not needs_help:

            error = "Please select at least one learning need."

        elif not availability:

            error = "Please select at least one available study time."

        elif not study_preference:

            error = "Please select your study preference."

        else:

            connection = get_db()

            connection.execute("""
                UPDATE students
                SET courses = ?,
                    strengths = ?,
                    needs_help = ?,
                    availability = ?,
                    study_preference = ?
                WHERE id = ?
            """, (
                json.dumps(courses),
                json.dumps(strengths),
                json.dumps(needs_help),
                json.dumps(availability),
                study_preference,
                session["student_id"]
            ))

            connection.commit()
            connection.close()

            return redirect(url_for("dashboard"))

    return render_template(
        "complete_profile.html",
        error=error
    )


# ==========================================
# EDIT ACADEMIC PROFILE
# ==========================================

@app.route("/edit-profile", methods=["GET", "POST"])
def edit_profile():

    if "student_id" not in session:

        return redirect(url_for("login"))

    student_id = session["student_id"]

    student = get_student(student_id)

    if student is None:

        return redirect(url_for("login"))

    error = None

    if request.method == "POST":

        courses = request.form.getlist("courses")
        strengths = request.form.getlist("strengths")
        needs_help = request.form.getlist("needs_help")
        availability = request.form.getlist("availability")

        study_preference = request.form.get(
            "study_preference", ""
        )

        if not courses:

            error = "Please select at least one course."

        elif not strengths:

            error = "Please select at least one strength."

        elif not needs_help:

            error = "Please select at least one learning need."

        elif not availability:

            error = "Please select at least one available study time."

        elif not study_preference:

            error = "Please select your study preference."

        else:

            connection = get_db()

            connection.execute("""
                UPDATE students
                SET courses = ?,
                    strengths = ?,
                    needs_help = ?,
                    availability = ?,
                    study_preference = ?
                WHERE id = ?
            """, (
                json.dumps(courses),
                json.dumps(strengths),
                json.dumps(needs_help),
                json.dumps(availability),
                study_preference,
                student_id
            ))

            connection.commit()
            connection.close()

            return redirect(
                url_for("edit_profile", updated="yes")
            )

    student = get_student(student_id)

    success = request.args.get("updated") == "yes"

    return render_template(
        "edit_profile.html",
        student=student,
        error=error,
        success=(
            "Your academic profile has been updated!"
            if success else None
        )
    )


# ==========================================
# STUDENT DASHBOARD
# ==========================================

@app.route("/dashboard")
def dashboard():

    if "student_id" not in session:

        return redirect(url_for("login"))

    student_id = session["student_id"]

    student = get_student(student_id)

    if student is None:

        session.clear()
        return redirect(url_for("login"))

    if not student["courses"]:

        return redirect(url_for("complete_profile"))

    students = get_database_students()

    recommendations = []

    for candidate in students:

        if candidate["id"] == student_id:
            continue

        if not candidate["courses"]:
            continue

        score = calculate_match(student, candidate)

        recommendations.append({
            "id": candidate["id"],
            "name": candidate["name"],
            "courses": candidate["courses"],
            "strengths": candidate["strengths"],
            "needs_help": candidate["needs_help"],
            "availability": candidate["availability"],
            "study_preference": candidate["study_preference"],
            "score": score
        })

    recommendations.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    recommendations = recommendations[:5]

    return render_template(
        "dashboard.html",
        student=student,
        recommendations=recommendations
    )


# ==========================================
# FIND A MATCH
# ==========================================

@app.route("/find-match")
def find_match():

    if "student_id" not in session:

        return redirect(url_for("login"))

    student_id = session["student_id"]

    student = get_student(student_id)

    if student is None:

        return redirect(url_for("login"))

    if not student["courses"]:

        return redirect(url_for("complete_profile"))

    students = get_database_students()

    connection = get_db()

    connection_records = connection.execute("""
        SELECT * FROM connections
        WHERE sender_id = ? OR receiver_id = ?
    """, (
        student_id,
        student_id
    )).fetchall()

    connection.close()

    connection_status = {}

    for record in connection_records:

        other_id = (
            record["receiver_id"]
            if record["sender_id"] == student_id
            else record["sender_id"]
        )

        if record["status"] == "accepted":

            connection_status[other_id] = "connected"

        elif record["status"] == "pending":

            if record["sender_id"] == student_id:

                connection_status[other_id] = "pending_sent"

            else:

                connection_status[other_id] = "pending_received"

        elif record["status"] == "declined":

            connection_status[other_id] = "declined"

    matches = []

    for candidate in students:

        if candidate["id"] == student_id:
            continue

        if not candidate["courses"]:
            continue

        score = calculate_match(student, candidate)

        matches.append({
            "id": candidate["id"],
            "name": candidate["name"],
            "courses": candidate["courses"],
            "strengths": candidate["strengths"],
            "needs_help": candidate["needs_help"],
            "availability": candidate["availability"],
            "study_preference": candidate["study_preference"],
            "score": score,
            "connection_status": connection_status.get(
                candidate["id"],
                "none"
            )
        })

    matches.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return render_template(
        "find_match.html",
        student=student,
        matches=matches
    )


# ==========================================
# SEND CONNECTION REQUEST
# ==========================================

@app.route("/send-request/<int:receiver_id>", methods=["POST"])
def send_request(receiver_id):

    if "student_id" not in session:

        return redirect(url_for("login"))

    sender_id = session["student_id"]

    if sender_id == receiver_id:

        return "You cannot send a request to yourself.", 400

    receiver = get_student(receiver_id)

    if receiver is None:

        return "Student not found.", 404

    if not receiver["courses"]:

        return "This student has not completed their profile.", 400

    connection = get_db()

    existing_request = connection.execute("""
        SELECT * FROM connections
        WHERE (sender_id = ? AND receiver_id = ?)
        OR (sender_id = ? AND receiver_id = ?)
    """, (
        sender_id,
        receiver_id,
        receiver_id,
        sender_id
    )).fetchone()

    if existing_request:

        connection.close()

        return redirect(url_for("find_match"))

    connection.execute("""
        INSERT INTO connections (
            sender_id,
            receiver_id,
            status
        )
        VALUES (?, ?, 'pending')
    """, (
        sender_id,
        receiver_id
    ))

    connection.commit()
    connection.close()

    return redirect(url_for("find_match"))


# ==========================================
# VIEW CONNECTION REQUESTS
# ==========================================

@app.route("/connection-requests")
def connection_requests():

    if "student_id" not in session:

        return redirect(url_for("login"))

    student_id = session["student_id"]

    connection = get_db()

    incoming = connection.execute("""
        SELECT connections.id,
               students.name,
               students.id AS student_id
        FROM connections
        JOIN students
        ON connections.sender_id = students.id
        WHERE connections.receiver_id = ?
        AND connections.status = 'pending'
    """, (student_id,)).fetchall()

    outgoing = connection.execute("""
        SELECT connections.id,
               students.name,
               students.id AS student_id
        FROM connections
        JOIN students
        ON connections.receiver_id = students.id
        WHERE connections.sender_id = ?
        AND connections.status = 'pending'
    """, (student_id,)).fetchall()

    connection.close()

    return render_template(
        "connection_requests.html",
        incoming=incoming,
        outgoing=outgoing
    )


# ==========================================
# ACCEPT OR DECLINE CONNECTION REQUEST
# ==========================================

@app.route(
    "/connection-request/<int:request_id>/<action>",
    methods=["POST"]
)
def manage_request(request_id, action):

    if "student_id" not in session:

        return redirect(url_for("login"))

    if action not in ["accept", "decline"]:

        return "Invalid action.", 400

    student_id = session["student_id"]

    connection = get_db()

    request_record = connection.execute("""
        SELECT * FROM connections
        WHERE id = ?
        AND receiver_id = ?
        AND status = 'pending'
    """, (
        request_id,
        student_id
    )).fetchone()

    if request_record is None:

        connection.close()

        return "Connection request not found.", 404

    new_status = (
        "accepted" if action == "accept" else "declined"
    )

    connection.execute("""
        UPDATE connections
        SET status = ?
        WHERE id = ?
    """, (
        new_status,
        request_id
    ))

    connection.commit()
    connection.close()

    return redirect(url_for("connection_requests"))


# ==========================================
# VIEW ACCEPTED CONNECTIONS
# ==========================================

@app.route("/connections")
def connections():

    if "student_id" not in session:

        return redirect(url_for("login"))

    student_id = session["student_id"]

    connection = get_db()

    accepted = connection.execute("""
        SELECT DISTINCT students.id, students.name
        FROM connections
        JOIN students
        ON (
            connections.sender_id = students.id
            OR connections.receiver_id = students.id
        )
        WHERE (
            connections.sender_id = ?
            OR connections.receiver_id = ?
        )
        AND connections.status = 'accepted'
        AND students.id != ?
    """, (
        student_id,
        student_id,
        student_id
    )).fetchall()

    connection.close()

    return render_template(
        "connections.html",
        connections=accepted
    )


# ==========================================
# CREATE A STUDY SESSION
# ==========================================

@app.route("/study-sessions", methods=["GET", "POST"])
def create_session():

    if "student_id" not in session:

        return redirect(url_for("login"))

    student_id = session["student_id"]

    student = get_student(student_id)

    if student is None:

        return redirect(url_for("login"))

    connection = get_db()

    # Get accepted study partners
    partners = connection.execute("""
        SELECT DISTINCT students.id, students.name
        FROM connections
        JOIN students
        ON (
            connections.sender_id = students.id
            OR connections.receiver_id = students.id
        )
        WHERE (
            connections.sender_id = ?
            OR connections.receiver_id = ?
        )
        AND connections.status = 'accepted'
        AND students.id != ?
    """, (
        student_id,
        student_id,
        student_id
    )).fetchall()

    error = None
    success = None

    if request.method == "POST":

        partner_id = request.form.get("partner_id", "")
        course = request.form.get("course", "").strip()
        session_date = request.form.get("session_date", "")
        session_time = request.form.get("session_time", "")
        location = request.form.get("location", "").strip()
        meeting_link = request.form.get("meeting_link", "").strip()
        notes = request.form.get("notes", "").strip()

        if not all([
            partner_id,
            course,
            session_date,
            session_time
        ]):

            error = "Please complete all required fields."

        else:

            try:

                partner_id = int(partner_id)

            except ValueError:

                partner_id = None

            if partner_id is None:

                error = "Please select a valid study partner."

            elif partner_id not in [
                partner["id"] for partner in partners
            ]:

                error = "You can only invite an accepted study partner."

            elif course not in student["courses"]:

                error = "Please select one of your registered courses."

            elif not location and not meeting_link:

                error = "Please provide a meeting location or online link."

            else:

                try:

                    selected_date = date.fromisoformat(session_date)

                    if selected_date < date.today():

                        error = "Please choose today or a future date."

                except ValueError:

                    error = "Please enter a valid session date."

            if error is None:

                # Prevent an identical pending invitation from being sent twice.
                existing_session = connection.execute("""
                    SELECT id
                    FROM study_sessions
                    WHERE organizer_id = ?
                    AND partner_id = ?
                    AND course = ?
                    AND session_date = ?
                    AND session_time = ?
                    AND status = 'pending'
                """, (
                    student_id,
                    partner_id,
                    course,
                    session_date,
                    session_time
                )).fetchone()

                if existing_session:
                    error = "You have already sent this study session invitation."

                else:
                    connection.execute("""
                        INSERT INTO study_sessions (
                            organizer_id,
                            partner_id,
                            course,
                            session_date,
                            session_time,
                            location,
                            meeting_link,
                            notes,
                            status
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')
                    """, (
                        student_id,
                        partner_id,
                        course,
                        session_date,
                        session_time,
                        location,
                        meeting_link,
                        notes
                    ))

                    connection.commit()

                    success = "Your study session invitation has been sent!"

    connection.close()

    return render_template(
        "study_sessions.html",
        student=student,
        partners=partners,
        today=date.today().isoformat(),
        error=error,
        success=success
    )

# ==========================================
# MY STUDY SESSIONS
# ==========================================

@app.route("/my-sessions")
def my_sessions():

    if "student_id" not in session:
        return redirect(url_for("login"))

    student_id = session["student_id"]

    connection = get_db()

    # Incoming invitations
    incoming = connection.execute("""
        SELECT
            study_sessions.*,
            students.name AS organizer_name
        FROM study_sessions
        JOIN students
        ON study_sessions.organizer_id = students.id
        WHERE study_sessions.partner_id = ?
        ORDER BY study_sessions.session_date,
                 study_sessions.session_time
    """, (student_id,)).fetchall()

    # Sessions organised by the logged-in student
    outgoing = connection.execute("""
        SELECT
            study_sessions.*,
            students.name AS partner_name
        FROM study_sessions
        JOIN students
        ON study_sessions.partner_id = students.id
        WHERE study_sessions.organizer_id = ?
        ORDER BY study_sessions.session_date,
                 study_sessions.session_time
    """, (student_id,)).fetchall()

    connection.close()

    return render_template(
        "my_sessions.html",
        incoming=incoming,
        outgoing=outgoing
    )


# ==========================================
# ACCEPT OR DECLINE STUDY SESSION
# ==========================================

@app.route(
    "/manage-session/<int:session_id>/<action>",
    methods=["POST"]
)
def manage_session(session_id, action):

    if "student_id" not in session:
        return redirect(url_for("login"))

    if action not in ["accept", "decline"]:
        return "Invalid action.", 400

    student_id = session["student_id"]

    connection = get_db()

    invitation = connection.execute("""
        SELECT *
        FROM study_sessions
        WHERE id = ?
        AND partner_id = ?
        AND status = 'pending'
    """, (
        session_id,
        student_id
    )).fetchone()

    if invitation is None:
        connection.close()
        return "Study session invitation not found.", 404

    new_status = (
        "accepted" if action == "accept"
        else "declined"
    )

    connection.execute("""
        UPDATE study_sessions
        SET status = ?
        WHERE id = ?
    """, (
        new_status,
        session_id
    ))

    connection.commit()
    connection.close()

    return redirect(url_for("my_sessions"))


# ==========================================
# INDIVIDUAL STUDENT PROFILE
# ==========================================

@app.route("/profile/<int:student_id>")
def student_profile(student_id):

    if "student_id" not in session:

        return redirect(url_for("login"))

    current_student_id = session["student_id"]

    current_student = get_student(current_student_id)

    candidate = get_student(student_id)

    if current_student is None or candidate is None:

        return "Student profile not found.", 404

    if student_id == current_student_id:

        return "This is your own profile.", 400

    score = calculate_match(
        current_student,
        candidate
    )

    return render_template(
        "profile.html",
        student=current_student,
        candidate=candidate,
        score=score
    )


# ==========================================
# RUN APPLICATION
# ==========================================

_database_initialized = False


@app.before_request
def ensure_database_initialized():
    global _database_initialized

    if not _database_initialized:
        init_db()
        _database_initialized = True


if __name__ == "__main__":

    init_db()

    app.run(debug=True)

