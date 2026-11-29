"""Flask routes for 3-role Login (Student, Club President, Admin), Student-only Registration, Profile, and Admin Panel."""

import base64
from datetime import datetime, timedelta
import secrets

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from campushub.core.db import DBIntegrityError, get_db
from campushub.core.email_service import send_otp_email
from campushub.core.permissions import admin_required, login_required
from campushub.modules.clubs import service as clubs_service
from campushub.modules.events import service as events_service
from . import service

auth_bp = Blueprint(
    "auth",
    __name__,
    template_folder="templates",
)

VALID_ROLES = ("student", "president", "admin")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Student-only registration with @nitkkr.ac.in email OTP verification."""
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        student_id = request.form.get("student_id", "").strip().lower()
        roll_number = request.form.get("roll_number", "").strip()
        branch = request.form.get("branch", "").strip()
        year = request.form.get("year", "").strip()

        if not all([full_name, student_id, roll_number, branch, year]):
            flash("Please fill in all the fields.", "error")
            return redirect(url_for("auth.register"))

        if student_id.count("@") != 1 or not student_id.endswith("@nitkkr.ac.in"):
            flash("Please use your NIT Kurukshetra email address.", "error")
            return redirect(url_for("auth.register"))

        with get_db() as conn:
            existing = conn.execute(
                "SELECT student_id FROM students WHERE student_id = ? OR roll_number = ?",
                (student_id, roll_number),
            ).fetchone()

            if existing:
                flash("An account with this email or roll number already exists.", "error")
                return redirect(url_for("auth.register"))

            otp = f"{secrets.randbelow(1000000):06d}"
            expires_at = (datetime.now() + timedelta(minutes=10)).isoformat()

            conn.execute(
                """
                INSERT INTO pending_registrations
                (student_id, full_name, roll_number, branch, year, otp, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (student_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    roll_number = excluded.roll_number,
                    branch = excluded.branch,
                    year = excluded.year,
                    otp = excluded.otp,
                    expires_at = excluded.expires_at
                """,
                (student_id, full_name, roll_number, branch, year, otp, expires_at),
            )
            conn.commit()

        try:
            send_otp_email(student_id, otp)
        except Exception as err:
            current_app.logger.error("OTP EMAIL ERROR: %r", err)
            with get_db() as conn:
                conn.execute(
                    "DELETE FROM pending_registrations WHERE student_id = ?",
                    (student_id,),
                )
                conn.commit()
            flash("Could not send OTP. Please check the email configuration.", "error")
            return redirect(url_for("auth.register"))

        session["pending_student_id"] = student_id
        return redirect(url_for("auth.verify_otp"))

    return render_template("auth/register.html", branches=service.BRANCH_OPTIONS)


@auth_bp.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():
    student_id = session.get("pending_student_id")
    if not student_id:
        return redirect(url_for("auth.register"))

    if request.method == "POST":
        entered_otp = request.form.get("otp", "").strip()

        with get_db() as conn:
            pending = conn.execute(
                "SELECT otp, expires_at FROM pending_registrations WHERE student_id = ?",
                (student_id,),
            ).fetchone()

        if not pending:
            flash("Registration details not found. Please register again.", "error")
            return redirect(url_for("auth.register"))

        if datetime.now() > datetime.fromisoformat(pending["expires_at"]):
            flash("OTP has expired. Please register again.", "error")
            return redirect(url_for("auth.register"))

        if entered_otp != pending["otp"]:
            flash("Incorrect OTP. Please try again.", "error")
            return redirect(url_for("auth.verify_otp"))

        session["otp_verified"] = True
        return redirect(url_for("auth.set_password"))

    return render_template("auth/verify_otp.html")


@auth_bp.route("/set-password", methods=["GET", "POST"])
def set_password():
    student_id = session.get("pending_student_id")
    if not student_id or not session.get("otp_verified"):
        return redirect(url_for("auth.register"))

    if request.method == "POST":
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return redirect(url_for("auth.set_password"))

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("auth.set_password"))

        with get_db() as conn:
            pending = conn.execute(
                """
                SELECT full_name, roll_number, branch, year
                FROM pending_registrations
                WHERE student_id = ?
                """,
                (student_id,),
            ).fetchone()

            if not pending:
                flash("Registration details not found. Please register again.", "error")
                return redirect(url_for("auth.register"))

            password_hash = generate_password_hash(password)
            try:
                conn.execute(
                    """
                    INSERT INTO students
                    (student_id, full_name, roll_number, branch, year, password_hash)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        student_id,
                        pending["full_name"],
                        pending["roll_number"],
                        pending["branch"],
                        pending["year"],
                        password_hash,
                    ),
                )
                conn.execute(
                    "DELETE FROM pending_registrations WHERE student_id = ?",
                    (student_id,),
                )
                conn.commit()
            except DBIntegrityError:
                conn.rollback()
                flash("This email or roll number is already registered.", "error")
                return redirect(url_for("auth.register"))

        session.pop("otp_verified", None)
        session.pop("pending_student_id", None)
        session["student_id"] = student_id
        session["user_role"] = "student"

        flash("Account created successfully!", "success")
        return redirect(url_for("auth.profile"))

    return render_template("auth/set_password.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Unified portal login with Student, Club President, and Admin role selector."""
    preselected = request.args.get("role", "").strip().lower()
    if preselected not in VALID_ROLES:
        preselected = "student"

    if request.method == "POST":
        role = request.form.get("role", "").strip().lower()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if role not in VALID_ROLES:
            flash("Please choose your role before signing in.", "error")
            return redirect(url_for("auth.login"))

        if role == "admin":
            saved_email = current_app.config.get("ADMIN_USERNAME", "")
            saved_hash = current_app.config.get("ADMIN_PASSWORD_HASH", "")
            env_match = (
                saved_email
                and saved_hash
                and email == saved_email
                and check_password_hash(saved_hash, password)
            )
            db_admin = service.get_admin_by_email(email)
            db_match = db_admin and check_password_hash(db_admin["password_hash"], password)

            if env_match or db_match:
                session.clear()
                session["admin_logged_in"] = True
                session["admin_email"] = email
                session["user_role"] = "admin"
                session["admin_csrf_token"] = secrets.token_urlsafe(32)
                flash("Admin login successful!", "success")
                return redirect(url_for("auth.admin_users"))

            flash("Invalid admin email or password.", "error")
            return redirect(url_for("auth.login", role="admin"))

        # Student or Club President login
        with get_db() as conn:
            student = conn.execute(
                "SELECT password_hash FROM students WHERE student_id = ?",
                (email,),
            ).fetchone()

        if not student or not check_password_hash(student["password_hash"], password):
            flash("Invalid college email or password.", "error")
            return redirect(url_for("auth.login", role=role))

        if role == "president":
            membership = service.get_president_membership(email)
            if not membership or not membership["verified"]:
                flash(
                    "Club President access has not been assigned to this account. Please contact the CampusHub Admin.",
                    "error",
                )
                return redirect(url_for("auth.login", role="president"))

            session.clear()
            session["student_id"] = email
            session["user_role"] = "club_president"
            session["president_club_slug"] = membership["slug"]
            flash(f"Welcome back, President of {membership['name']}!", "success")
            return redirect(url_for("clubs.dashboard", slug=membership["slug"]))

        # Standard Student login — block Club Presidents from signing in as regular students
        president_membership = service.get_president_membership(email)
        if president_membership and president_membership["verified"]:
            flash(
                f"You are the Club President of {president_membership['name']}. Please sign in by selecting the 'Club President' role.",
                "error",
            )
            return redirect(url_for("auth.login", role="president"))

        session.clear()
        session["student_id"] = email
        session["user_role"] = "student"
        flash("Login successful!", "success")
        return redirect(url_for("dashboard.index"))

    return render_template("auth/login.html", selected_role=preselected)


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("dashboard.index"))


def _issue_password_reset_otp(student_id):
    """Generate and email a password-reset OTP with a strict 3-request / 10-minute cooldown.

    Returns (ok: bool, message: str).
    """
    now = datetime.now()
    with get_db() as conn:
        student = conn.execute(
            "SELECT student_id FROM students WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        if not student:
            return False, "No registered student account found for this college email."

        record = conn.execute(
            "SELECT request_count, locked_until FROM password_reset_otps WHERE student_id = ?",
            (student_id,),
        ).fetchone()

        request_count = 0
        if record:
            locked_str = (record["locked_until"] or "").strip()
            if locked_str:
                try:
                    locked_dt = datetime.fromisoformat(locked_str)
                    if now < locked_dt:
                        remaining_secs = int((locked_dt - now).total_seconds())
                        remaining_mins = max(1, (remaining_secs + 59) // 60)
                        return (
                            False,
                            f"Too many OTP requests. Please wait {remaining_mins} minute(s) before requesting another OTP.",
                        )
                    request_count = 0
                except ValueError:
                    request_count = int(record["request_count"] or 0)
            else:
                request_count = int(record["request_count"] or 0)

        if request_count >= 3:
            lock_until = (now + timedelta(minutes=10)).isoformat()
            conn.execute(
                "UPDATE password_reset_otps SET locked_until = ? WHERE student_id = ?",
                (lock_until, student_id),
            )
            conn.commit()
            return (
                False,
                "Maximum 3 OTP requests reached. Please wait 10 minutes before requesting another OTP.",
            )

        otp = f"{secrets.randbelow(1000000):06d}"
        expires_at = (now + timedelta(minutes=10)).isoformat()
        new_count = request_count + 1

        conn.execute(
            """
            INSERT INTO password_reset_otps (student_id, otp, expires_at, request_count, locked_until)
            VALUES (?, ?, ?, ?, '')
            ON CONFLICT (student_id) DO UPDATE SET
                otp = excluded.otp,
                expires_at = excluded.expires_at,
                request_count = excluded.request_count,
                locked_until = ''
            """,
            (student_id, otp, expires_at, new_count),
        )
        conn.commit()

    try:
        send_otp_email(student_id, otp, purpose="reset")
    except Exception as err:
        current_app.logger.error("RESET OTP EMAIL ERROR: %r", err)
        return False, "Could not send reset OTP right now. Please try again shortly."

    remaining_left = 3 - new_count
    if remaining_left > 0:
        return True, f"Password reset OTP sent to {student_id}. ({remaining_left} resend(s) remaining)"
    return True, f"Password reset OTP sent to {student_id}."


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    """Step 1 of Forgot Password: enter college email and request a 6-digit OTP."""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        if not email.endswith("@nitkkr.ac.in"):
            flash("Please enter your registered @nitkkr.ac.in college email.", "error")
            return redirect(url_for("auth.forgot_password"))

        ok, msg = _issue_password_reset_otp(email)
        flash(msg, "success" if ok else "error")
        if ok:
            session["reset_student_id"] = email
            session["reset_otp_verified"] = False
            return redirect(url_for("auth.forgot_password_verify"))
        return redirect(url_for("auth.forgot_password"))

    return render_template("auth/forgot_password.html")


@auth_bp.route("/forgot-password/resend", methods=["POST"])
def forgot_password_resend():
    """Resend password reset OTP (subject to the same 3-request / 10-minute cooldown)."""
    student_id = session.get("reset_student_id")
    if not student_id:
        flash("Please enter your college email first.", "error")
        return redirect(url_for("auth.forgot_password"))

    ok, msg = _issue_password_reset_otp(student_id)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("auth.forgot_password_verify"))


@auth_bp.route("/forgot-password/verify", methods=["GET", "POST"])
def forgot_password_verify():
    """Step 2 of Forgot Password: verify the 6-digit OTP."""
    student_id = session.get("reset_student_id")
    if not student_id:
        flash("Session expired. Please request a new password reset OTP.", "error")
        return redirect(url_for("auth.forgot_password"))

    if request.method == "POST":
        entered_otp = request.form.get("otp", "").strip()
        with get_db() as conn:
            record = conn.execute(
                "SELECT otp, expires_at FROM password_reset_otps WHERE student_id = ?",
                (student_id,),
            ).fetchone()

        if not record:
            flash("No active reset OTP found. Please request a new one.", "error")
            return redirect(url_for("auth.forgot_password"))

        if datetime.now() > datetime.fromisoformat(record["expires_at"]):
            flash("OTP has expired. Please request a new one.", "error")
            return redirect(url_for("auth.forgot_password_verify"))

        if entered_otp != record["otp"]:
            flash("Invalid OTP. Please check your email and try again.", "error")
            return redirect(url_for("auth.forgot_password_verify"))

        session["reset_otp_verified"] = True
        flash("OTP verified! You can now set your new password.", "success")
        return redirect(url_for("auth.forgot_password_reset"))

    return render_template("auth/forgot_password_verify.html", student_id=student_id)


@auth_bp.route("/forgot-password/reset", methods=["GET", "POST"])
def forgot_password_reset():
    """Step 3 of Forgot Password: set a new password after OTP verification."""
    student_id = session.get("reset_student_id")
    if not student_id or not session.get("reset_otp_verified"):
        flash("Please verify your OTP before resetting your password.", "error")
        return redirect(url_for("auth.forgot_password"))

    if request.method == "POST":
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(new_password) < 6:
            flash("Password must be at least 6 characters long.", "error")
            return redirect(url_for("auth.forgot_password_reset"))

        if new_password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("auth.forgot_password_reset"))

        with get_db() as conn:
            conn.execute(
                "UPDATE students SET password_hash = ? WHERE student_id = ?",
                (generate_password_hash(new_password), student_id),
            )
            conn.execute(
                "DELETE FROM password_reset_otps WHERE student_id = ?",
                (student_id,),
            )
            conn.commit()

        session.pop("reset_student_id", None)
        session.pop("reset_otp_verified", None)
        flash("Password reset successfully! Please sign in with your new password.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/forgot_password_reset.html", student_id=student_id)


@auth_bp.route("/profile")
@login_required
def profile():
    student = service.get_student_by_id(session.get("student_id"))
    if not student:
        session.clear()
        return redirect(url_for("auth.login"))
    return render_template("auth/profile.html", student=student)


@auth_bp.route("/edit-profile", methods=["GET", "POST"])
@login_required
def edit_profile():
    student_id = session.get("student_id")

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        roll_number = request.form.get("roll_number", "").strip()
        branch = request.form.get("branch", "").strip()
        year = request.form.get("year", "").strip()
        bio = request.form.get("bio", "").strip()
        interests = request.form.get("interests", "").strip()
        github_url = request.form.get("github_url", "").strip()
        linkedin_url = request.form.get("linkedin_url", "").strip()

        if not all([full_name, roll_number, branch, year]):
            flash("Please fill in all required fields.", "error")
            return redirect(url_for("auth.edit_profile"))

        with get_db() as conn:
            try:
                conn.execute(
                    """
                    UPDATE students
                    SET full_name = ?, roll_number = ?, branch = ?, year = ?,
                        bio = ?, interests = ?, github_url = ?, linkedin_url = ?
                    WHERE student_id = ?
                    """,
                    (
                        full_name,
                        roll_number,
                        branch,
                        year,
                        bio,
                        interests,
                        github_url,
                        linkedin_url,
                        student_id,
                    ),
                )
                conn.commit()
            except DBIntegrityError:
                flash("This roll number is already registered.", "error")
                return redirect(url_for("auth.edit_profile"))

        flash("Profile updated successfully!", "success")
        return redirect(url_for("auth.profile"))

    student = service.get_student_by_id(student_id)
    if not student:
        return redirect(url_for("auth.login"))

    return render_template(
        "auth/edit_profile.html",
        student=student,
        branches=service.BRANCH_OPTIONS,
    )


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    student_id = session.get("student_id")

    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        with get_db() as conn:
            student = conn.execute(
                "SELECT password_hash FROM students WHERE student_id = ?",
                (student_id,),
            ).fetchone()

            if not student or not check_password_hash(student["password_hash"], current_password):
                flash("Current password is incorrect.", "error")
                return redirect(url_for("auth.change_password"))

            if len(new_password) < 8:
                flash("New password must contain at least 8 characters.", "error")
                return redirect(url_for("auth.change_password"))

            if new_password != confirm_password:
                flash("New passwords do not match.", "error")
                return redirect(url_for("auth.change_password"))

            conn.execute(
                "UPDATE students SET password_hash = ? WHERE student_id = ?",
                (generate_password_hash(new_password), student_id),
            )
            conn.commit()

        flash("Password changed successfully!", "success")
        return redirect(url_for("auth.profile"))

    return render_template("auth/change_password.html")


@auth_bp.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    """Redirect legacy /admin-login to the unified login page with Admin selected."""
    return redirect(url_for("auth.login", role="admin"))


@auth_bp.route("/admin-users")
@admin_required
def admin_users():
    clubs_service.ensure_starter_clubs()
    students = service.get_all_students()
    clubs_list = service.get_clubs_with_presidents()
    all_events = events_service.get_all_db_events()

    editing_club = None
    edit_club_raw = request.args.get("edit_club", "").strip()
    if edit_club_raw.isdigit():
        editing_club = clubs_service.get_club_by_id(int(edit_club_raw))

    return render_template(
        "auth/admin_users.html",
        students=students,
        clubs_list=clubs_list,
        all_events=all_events,
        editing_club=editing_club,
        csrf_token=session.get("admin_csrf_token"),
    )


def _encode_club_logo_upload(logo_file):
    """Validate and base64-encode an uploaded club logo image. Returns (data_uri, error_msg)."""
    if not logo_file or not (logo_file.filename or "").strip():
        return None, "Club logo image is required."

    ext = logo_file.filename.rsplit(".", 1)[-1].lower() if "." in logo_file.filename else ""
    mime_map = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
        "gif": "image/gif",
    }
    if ext not in mime_map:
        return None, "Please upload a valid logo image (PNG, JPG, WebP, or GIF)."

    raw_bytes = logo_file.read()
    if not raw_bytes or len(raw_bytes) > 2 * 1024 * 1024:
        return None, "Logo image must be non-empty and under 2 MB."

    return f"data:{mime_map[ext]};base64,{base64.b64encode(raw_bytes).decode('ascii')}", None


@auth_bp.route("/admin-add-club", methods=["POST"])
@admin_required
def admin_add_club():
    """Allow Admin to add a new club or technical society with a required logo."""
    if request.form.get("csrf_token") != session.get("admin_csrf_token"):
        return "Invalid security token", 403

    encoded_logo, err = _encode_club_logo_upload(request.files.get("club_logo"))
    if err:
        flash(err, "error")
        return redirect(url_for("auth.admin_users"))

    ok, msg = clubs_service.create_club(
        name=request.form.get("name", ""),
        category=request.form.get("category", "Technical Society"),
        description=request.form.get("description", ""),
        president_name=request.form.get("president_name", "TBD"),
        contact_email=request.form.get("contact_email", ""),
        meeting_venue=request.form.get("meeting_venue", ""),
        logo_url=encoded_logo,
    )
    flash(msg, "success" if ok else "error")
    return redirect(url_for("auth.admin_users"))


@auth_bp.route("/admin-edit-club", methods=["POST"])
@admin_required
def admin_edit_club():
    """Allow Admin to edit an existing club's details and optionally replace its logo."""
    if request.form.get("csrf_token") != session.get("admin_csrf_token"):
        return "Invalid security token", 403

    try:
        club_id = int(request.form.get("club_id", ""))
    except ValueError:
        flash("Invalid club selected.", "error")
        return redirect(url_for("auth.admin_users"))

    logo_file = request.files.get("club_logo")
    encoded_logo = None
    if logo_file and (logo_file.filename or "").strip():
        encoded_logo, err = _encode_club_logo_upload(logo_file)
        if err:
            flash(err, "error")
            return redirect(url_for("auth.admin_users", edit_club=club_id))

    ok, msg = clubs_service.update_club(
        club_id=club_id,
        name=request.form.get("name", ""),
        category=request.form.get("category", "Technical Society"),
        description=request.form.get("description", ""),
        contact_email=request.form.get("contact_email", ""),
        meeting_venue=request.form.get("meeting_venue", ""),
        logo_url=encoded_logo,
    )
    flash(msg, "success" if ok else "error")
    return redirect(url_for("auth.admin_users"))


@auth_bp.route("/admin-delete-club", methods=["POST"])
@admin_required
def admin_delete_club():
    """Allow Admin to permanently remove any club."""
    if request.form.get("csrf_token") != session.get("admin_csrf_token"):
        return "Invalid security token", 403

    try:
        club_id = int(request.form.get("club_id", ""))
    except ValueError:
        flash("Invalid club selected.", "error")
        return redirect(url_for("auth.admin_users"))

    ok, msg = clubs_service.delete_club(club_id)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("auth.admin_users"))


@auth_bp.route("/admin-delete-event", methods=["POST"])
@admin_required
def admin_delete_event():
    """Allow Admin to permanently remove any uploaded event."""
    if request.form.get("csrf_token") != session.get("admin_csrf_token"):
        return "Invalid security token", 403

    try:
        event_id = int(request.form.get("event_id", ""))
    except ValueError:
        flash("Invalid event selected.", "error")
        return redirect(url_for("auth.admin_users"))

    events_service.delete_event(event_id)
    flash("Event removed successfully.", "success")
    return redirect(url_for("auth.admin_users"))


@auth_bp.route("/admin-assign-president", methods=["POST"])
@admin_required
def admin_assign_president():
    """Allow Admin to assign any registered student as President of a club."""
    if request.form.get("csrf_token") != session.get("admin_csrf_token"):
        return "Invalid security token", 403

    student_id = request.form.get("student_id", "").strip()
    try:
        club_id = int(request.form.get("club_id", ""))
    except ValueError:
        flash("Please select a valid club.", "error")
        return redirect(url_for("auth.admin_users"))

    ok, msg = service.assign_club_president(club_id, student_id)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("auth.admin_users"))


@auth_bp.route("/admin-revoke-president", methods=["POST"])
@admin_required
def admin_revoke_president():
    """Allow Admin to revoke Club President role from a student."""
    if request.form.get("csrf_token") != session.get("admin_csrf_token"):
        return "Invalid security token", 403

    student_id = request.form.get("student_id", "").strip()
    try:
        club_id = int(request.form.get("club_id", ""))
    except ValueError:
        return redirect(url_for("auth.admin_users"))

    service.revoke_club_president(club_id, student_id)
    flash("Club President role revoked.", "success")
    return redirect(url_for("auth.admin_users"))


@auth_bp.route("/admin-delete-user", methods=["POST"])
@admin_required
def admin_delete_user():
    if request.form.get("csrf_token") != session.get("admin_csrf_token"):
        return "Invalid security token", 403

    student_id = request.form.get("student_id", "").strip()
    if not student_id:
        flash("Invalid student selected.", "error")
        return redirect(url_for("auth.admin_users"))

    with get_db() as conn:
        conn.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
        conn.commit()

    flash("Student deleted successfully!", "success")
    return redirect(url_for("auth.admin_users"))


@auth_bp.route("/admin-logout")
def admin_logout():
    session.clear()
    flash("Admin logged out successfully.", "success")
    return redirect(url_for("auth.login", role="admin"))
