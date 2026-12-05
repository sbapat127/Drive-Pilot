import string
from werkzeug.security import generate_password_hash, check_password_hash
from flask import Blueprint, render_template, request, session, redirect, url_for, jsonify
bp = Blueprint("auth", __name__)
from .db import get_db
from app.utils import code_generator, link_student_to_instructor
from datetime import date, timedelta
@bp.route("/register", methods=["GET", "POST"])
def register():
    #password validation (includes a number, lowercase and uppercase letter)
    if request.method == "POST":
        oneupper = False
        onelower = False
        onenumber = False
        username = request.form["username"]
        password = request.form["password"]
        first_name = request.form["first_name"]
        last_name = request.form["last_name"]
        account_type = request.form["account_type"]
        transmission_type = request.form.get("transmission_type")
        address = request.form.get("address")
        adi_number = request.form.get("adi_number")
        confirmed_password = request.form["confirm_password"]
        if password != confirmed_password:
            return render_template("register.html", error="Passwords do not match")
        lengthpass = len(password)
        if lengthpass < 8:
            return render_template("register.html", error="Password should be at least 8 characters")
        for i in range (lengthpass):
            if password[i] in string.ascii_uppercase:
                oneupper = True
            elif password[i] in string.ascii_lowercase:
                onelower = True
            elif password[i] in string.digits:
                onenumber = True
        if not (oneupper and onelower and onenumber):
            return render_template("register.html", error="Passwords should contain one lowercase, one uppercase and one number")
        hashedpassword = generate_password_hash(password)
        db = get_db()
        columns = db.execute("PRAGMA table_info(account)").fetchall()
        print("ACTUAL ACCOUNT COLUMNS:", [column["name"] for column in columns], flush=True)
        #check username is unique
        doesusernamealreadyexist = db.execute(
			'''SELECT account_id 
			FROM account
			WHERE username = ?''',
			(username,)
			).fetchone()
        print("DUPLICATE CHECK:", doesusernamealreadyexist, flush=True)
        if doesusernamealreadyexist is not None:
            return render_template("register.html", error="Username already exists")
        createaccount = db.execute(
        '''INSERT INTO account
        (first_name, last_name, account_type, username, password_hash)
        VALUES (?, ?, ?, ?, ?)''',
        (first_name, last_name, account_type, username, hashedpassword)
        )
        account_id = createaccount.lastrowid
        if account_type == "STUDENT":
            student_initialising = db.execute(
            '''INSERT INTO student
            (account_id, transmission_type, address, instructor_id)
            VALUES (?, ?, ?, ?)''',
            (account_id, transmission_type, address, None,)
            )
        elif account_type == "INSTRUCTOR":
            instructor_initialising = db.execute(
            '''INSERT INTO instructor
            (account_id, adi_number, linking_code)
            VALUES (?, ?, ?)''',
            (account_id, adi_number, None,)
            )
            instructor_id = instructor_initialising.lastrowid
            linking_code = code_generator(instructor_id)
            db.execute(
            '''UPDATE instructor
            SET linking_code = ?
            WHERE instructor_id = ?''',
            (linking_code, instructor_id)
            )
        db.commit()
        return render_template(
        "register.html",
        success="Registration successful!",
        linking_code=linking_code if account_type == "INSTRUCTOR" else None
        )
    return render_template("register.html")

@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        db = get_db()
        
        #find the account using the submitted username
        account = db.execute( 
        '''SELECT account_id, password_hash, account_type
        FROM account
        WHERE username = ?''', (username,)
        ).fetchone()

        #Check whether the account exists and the password is correct
        if account is not None and check_password_hash(account["password_hash"],password):
            session["account_id"] = account["account_id"]
            session["account_type"] = account["account_type"]
            if account["account_type"] == "STUDENT":
                return redirect(url_for("auth.student_dashboard"))
            elif account["account_type"] == "INSTRUCTOR":
                return redirect(url_for("auth.instructor_dashboard"))
            return render_template("login.html", success="Login successful!",)
        else:
            return render_template("login.html", error = "Invalid username or password")
    return render_template("login.html")

@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index", message="logged_out"))

@bp.route("/link_instructor", methods=["GET", "POST"])
def link_instructor():
    #making sure account trying to link is a student account
    if "account_id" not in session:
        return redirect(url_for("auth.login"))
    if session.get("account_type") != "STUDENT":
        return render_template("link_instructor.html", error="Only students can link to an instructor.")
    db = get_db()
    student = db.execute( 
    '''SELECT student_id, instructor_id
    FROM student
    WHERE account_id = ?''', (session["account_id"],)
    ).fetchone()

    if student is None:
        return render_template("link_instructor.html", error="Student account could not be found")
    if request.method == "POST":
        linking_code = request.form.get("linking_code","").strip()
        if not linking_code:
            return render_template("link_instructor.html", error="Please enter an instructor linking code.")
        try:
            result = link_student_to_instructor(student["student_id"], linking_code)
            if result:
                return render_template("link_instructor.html", success="You have successfully linked to your instructor!")
            else:
                return render_template("link_instructor.html", error="Student account could not be linked.")
        except ValueError:
            return render_template("link_instructor.html", error="Invalid instructor linking code.")
    return render_template("link_instructor.html")

@bp.route("/instructor_timetabling", methods=["GET", "POST"])
def instructor_timetabling():
    db = get_db()
    if "account_id" not in session:
        return redirect(url_for("auth.login"))
    if session.get("account_type") != "INSTRUCTOR":
        return redirect(url_for("auth.login"))
    #get isntructor id from login
    instructor  = db.execute(
    '''SELECT instructor_id
    FROM instructor
    WHERE account_id = ?''',
    (session["account_id"],)
    ).fetchone()
    #instructor validation
    if instructor is None:
        return render_template("instructor_timetable.html", error="Instructor account could not be found.")
    instructor_id = instructor["instructor_id"]
    # Check whether the instructor already has a draft timetable
    timetable = db.execute(
        '''SELECT timetable_id
        FROM timetable
        WHERE instructor_id = ?
        AND timetable_status = ?''',
        (instructor_id, "DRAFT")
    ).fetchone()
    # Create a draft only if one does not already exist
    if timetable is None:
        db.execute(
            '''INSERT INTO timetable
            (instructor_id, timetable_status)
            VALUES (?, ?)''',
            (instructor_id, "DRAFT")
        )
        db.commit()
        # Retrieve the newly created timetable
        timetable = db.execute(
            '''SELECT timetable_id
            FROM timetable
            WHERE instructor_id = ?
            AND timetable_status = ?''',
            (instructor_id, "DRAFT")
        ).fetchone()
    timetable_id = timetable["timetable_id"]
    # Retrieve instructor's saved availability slots
    availability_slots = db.execute(
        '''SELECT availability_slot.slot_id,
                availability_slot.slot_date,
                availability_slot.start_time,
                availability_slot.end_time,
                availability_slot.slot_status,
                timetable.timetable_status
        FROM availability_slot
        JOIN timetable
        ON availability_slot.timetable_id = timetable.timetable_id
        WHERE timetable.instructor_id = ?
        ORDER BY availability_slot.slot_date,
                    availability_slot.start_time''',
        (instructor["instructor_id"],)
    ).fetchall()
    # Convert database rows into dictionaries for the template
    availability_slots = [
        dict(slot) for slot in availability_slots
    ]
    # Get the Monday of the selected week
    selected_week = request.args.get("week")

    if selected_week:
        week_start = date.fromisoformat(selected_week)
    else:
        today = date.today()
        week_start = today - timedelta(days=today.weekday())

    # Create a list containing all seven dates
    week_dates = [
        week_start + timedelta(days=i)
        for i in range(7)
    ]
    return render_template(
            "instructor_timetable.html",
            timetable_id=timetable_id,
            week_dates=week_dates,
            availability_slots= availability_slots
        )


@bp.route("/instructor_dashboard")
def instructor_dashboard():
    if "account_id" not in session:
        return redirect(url_for("auth.login"))

    if session.get("account_type") != "INSTRUCTOR":
        return redirect(url_for("auth.login"))

    db = get_db()

    instructor = db.execute(
        '''SELECT instructor_id, linking_code
        FROM instructor
        WHERE account_id = ?''',
        (session["account_id"],)
    ).fetchone()

    if instructor is None:
        return redirect(url_for("auth.login"))

    linking_code = instructor["linking_code"]

    # Create a code if the instructor does not already have one
    if not linking_code:
        linking_code = code_generator(instructor["instructor_id"])

        db.execute(
            '''UPDATE instructor
            SET linking_code = ?
            WHERE instructor_id = ?''',
            (linking_code, instructor["instructor_id"])
        )
        db.commit()

    return render_template(
        "instructor_dashboard.html",
        linking_code=linking_code
    )



@bp.route("/student_dashboard")
def student_dashboard():
    if "account_id" not in session:
        return redirect(url_for("auth.login"))

    if session.get("account_type") != "STUDENT":
        return redirect(url_for("auth.login"))

    db = get_db()

    student = db.execute(
        '''SELECT account.first_name, account.last_name,
                  student.instructor_id
           FROM account
           JOIN student
           ON account.account_id = student.account_id
           WHERE account.account_id = ?''',
        (session["account_id"],)
    ).fetchone()

    if student is None:
        return redirect(url_for("auth.login"))

    return render_template(
        "student_dashboard.html",
        student=student
    )

@bp.route("/save_availability", methods=["POST"])
def save_availability():
    if "account_id" not in session:
        return {"error": "Please log in first"}, 401
    if session.get("account_type") != "INSTRUCTOR":
        return {"error": "Instructor access required"}, 403
    db = get_db()
    # Find the logged-in instructor
    instructor = db.execute(
        '''SELECT instructor_id
           FROM instructor
           WHERE account_id = ?''',
        (session["account_id"],)
    ).fetchone()
    if instructor is None:
        return {"error": "Instructor not found"}, 404
    # Find the instructor's draft timetable
    timetable = db.execute(
        '''SELECT timetable_id
           FROM timetable
           WHERE instructor_id = ?
           AND timetable_status = ?''',
        (instructor["instructor_id"], "DRAFT")
    ).fetchone()
    if timetable is None:
        return {"error": "Draft timetable not found"}, 404
    timetable_id = timetable["timetable_id"]
    # Receive the confirmed availability records
    data = request.get_json()
    print("RECEIVED DATA:", data)
    if not isinstance(data, dict) or not isinstance(data.get("slots"), list):
        return {"error": "Invalid availability data"}, 400
    slots = data["slots"]
    if not slots:
        return {"error": "No availability slots supplied"}, 400
    try:
        for slot in slots:
            slot_date = slot["date"]
            start_time = slot["startTime"]
            end_time = slot["endTime"]
            db.execute(
                '''INSERT INTO availability_slot
                   (timetable_id, slot_date, start_time, end_time)
                   VALUES (?, ?, ?, ?)''',
                (timetable_id, slot_date, start_time, end_time)
            )
        print("AVAILABILITY INSERTED")
        db.commit()
    except (KeyError, ValueError, TypeError):
        db.rollback()
        return {"error": "Invalid slot information"}, 400
    except Exception:
        db.rollback()
        raise
    return {"message": "Availability saved successfully"}, 200

@bp.route("/delete_availability", methods=["POST"])
def delete_availability():

    if "account_id" not in session:
        return {"error": "Please log in first"}, 401

    if session.get("account_type") != "INSTRUCTOR":
        return {"error": "Instructor access required"}, 403

    db = get_db()
    data = request.get_json()

    if not isinstance(data, dict):
        return {"error": "Invalid request"}, 400

    slot_id = data.get("slotId")

    if not isinstance(slot_id, int):
        return {"error": "Invalid slot ID"}, 400

    result = db.execute(
        '''DELETE FROM availability_slot
        WHERE slot_id = ?
        AND timetable_id IN (
            SELECT timetable_id
            FROM timetable
            WHERE instructor_id = (
                SELECT instructor_id
                FROM instructor
                WHERE account_id = ?
            )
            AND timetable_status IN ('DRAFT', 'PUBLISHED')
        )''',
        (slot_id, session["account_id"])
)

    db.commit()

    if result.rowcount == 0:
        return {"error": "Availability slot not found"}, 404

    return {"message": "Availability deleted successfully"}, 200

@bp.route("/publish_timetable", methods=["POST"])
def publish_timetable():
    if "account_id" not in session:
        return {"error": "Please log in first"}, 401
    if session.get("account_type") != "INSTRUCTOR":
        return {"error": "Instructor access required"}, 403
    db = get_db()
    # Find the logged-in instructor
    instructor = db.execute(
        '''SELECT instructor_id
        FROM instructor
        WHERE account_id = ?''',
        (session["account_id"],)
    ).fetchone()
    if instructor is None:
        return {"error": "Instructor not found"}, 404
    # Find the instructor's draft timetable
    timetable = db.execute(
        '''SELECT timetable_id
        FROM timetable
        WHERE instructor_id = ?
        AND timetable_status = ?''',
        (instructor["instructor_id"], "DRAFT")
    ).fetchone()
    if timetable is None:
        return {"error": "Draft timetable not found"}, 404
    timetable_id = timetable["timetable_id"]
    # Check that the timetable contains availability slots
    slots = db.execute(
        '''SELECT COUNT(*) AS slot_count
        FROM availability_slot
        WHERE timetable_id = ?''',
        (timetable_id,)
    ).fetchone()
    if slots["slot_count"] == 0:
        return {"error": "Add availability before publishing"}, 400
    # Publish the timetable
    db.execute(
        '''UPDATE timetable
        SET timetable_status = ?,
            published_at = CURRENT_TIMESTAMP
        WHERE timetable_id = ?''',
        ("PUBLISHED", timetable_id)
    )
    db.commit()
    return {"message": "Timetable published successfully"}, 200