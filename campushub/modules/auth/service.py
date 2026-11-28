"""Service layer for student, club president, and admin accounts."""

from campushub.core.db import get_db

BRANCH_OPTIONS = [
    ("ARCH", "Architecture and Planning"),
    ("AIDS", "Artificial Intelligence and Data Science"),
    ("AIML", "Artificial Intelligence and Machine Learning"),
    ("CE", "Civil Engineering"),
    ("CSE", "Computer Science and Engineering"),
    ("EE", "Electrical Engineering"),
    ("ECE", "Electronics and Communication Engineering"),
    ("IIOT", "Industrial Internet of Things"),
    ("IT", "Information Technology"),
    ("MNC", "Mathematics and Computing"),
    ("ME", "Mechanical Engineering"),
    ("VLSI", "Microelectronics and VLSI"),
    ("PIE", "Production and Industrial Engineering"),
    ("RA", "Robotics and Automation"),
    ("SET", "Sustainable Energy and Technology"),
    ("Other", "Other"),
]

BRANCH_MAP = dict(BRANCH_OPTIONS)


def _clean_social_display(url):
    """Strip scheme and trailing slash for clean social link display."""
    text = (url or "").strip()
    for prefix in ("https://www.", "http://www.", "https://", "http://"):
        if text.lower().startswith(prefix):
            text = text[len(prefix):]
            break
    return text.rstrip("/")


def _ensure_https(url):
    """Ensure external social links have an https:// prefix."""
    text = (url or "").strip()
    if not text:
        return ""
    if not text.lower().startswith(("http://", "https://")):
        return f"https://{text}"
    return text


def get_student_by_id(student_id):
    """Fetch a student record by college email, enriched with display helpers."""
    if not student_id:
        return None
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT full_name, student_id, roll_number, branch, year,
                   bio, interests, github_url, linkedin_url
            FROM students
            WHERE student_id = ?
            """,
            (student_id,),
        ).fetchone()
    if not row:
        return None

    student = dict(row)
    branch_code = student.get("branch", "")
    branch_label = BRANCH_MAP.get(branch_code, branch_code)
    degree_prefix = "B.Arch" if branch_code == "ARCH" else "B.Tech"
    student["branch_display"] = (
        f"{degree_prefix} – {branch_label}" if branch_label and branch_label != "Other" else branch_label
    )
    student["interest_list"] = [
        tag.strip() for tag in (student.get("interests") or "").split(",") if tag.strip()
    ]
    student["github_href"] = _ensure_https(student.get("github_url"))
    student["github_display"] = _clean_social_display(student.get("github_url"))
    student["linkedin_href"] = _ensure_https(student.get("linkedin_url"))
    student["linkedin_display"] = _clean_social_display(student.get("linkedin_url"))
    return student


def get_all_students():
    """Return all registered students ordered by newest first."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT student_id, full_name, roll_number, branch, year
            FROM students
            ORDER BY created_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_admin_by_email(email):
    """Fetch an admin record from SQLite by email."""
    if not email:
        return None
    with get_db() as conn:
        row = conn.execute(
            "SELECT email, full_name, password_hash FROM admins WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()
    return dict(row) if row else None


def count_admins():
    """Return total number of admins stored in SQLite."""
    with get_db() as conn:
        return conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0]


def create_admin(full_name, email, password_hash):
    """Insert a new admin account into SQLite."""
    with get_db() as conn:
        conn.execute(
            "INSERT INTO admins (email, full_name, password_hash) VALUES (?, ?, ?)",
            (email.strip().lower(), full_name.strip(), password_hash),
        )
        conn.commit()


def get_president_membership(student_id):
    """Return the club membership row where this student is a president (verified or pending)."""
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT m.id, m.club_id, m.role, m.verified, c.slug, c.name
            FROM club_memberships m
            JOIN clubs c ON c.id = m.club_id
            WHERE m.student_id = ? AND m.role = 'president'
            ORDER BY m.verified DESC, m.id DESC
            LIMIT 1
            """,
            (student_id,),
        ).fetchone()
    return dict(row) if row else None


def get_clubs_with_presidents():
    """Return all clubs with their currently assigned verified president (if any)."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.slug, c.name, c.category, c.president_name, c.president_email,
                   c.logo_url, m.student_id AS assigned_student_id
            FROM clubs c
            LEFT JOIN club_memberships m
                ON m.club_id = c.id AND m.role = 'president' AND m.verified = 1
            ORDER BY c.name ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def assign_club_president(club_id, student_id):
    """Assign a registered student as the verified President of a club (Admin action)."""
    email = student_id.strip().lower()
    with get_db() as conn:
        student = conn.execute(
            "SELECT student_id, full_name FROM students WHERE student_id = ?",
            (email,),
        ).fetchone()
        if not student:
            return False, "Selected student account was not found."

        club = conn.execute(
            "SELECT id, name FROM clubs WHERE id = ?",
            (club_id,),
        ).fetchone()
        if not club:
            return False, "Selected club was not found."

        # Demote any previous president of this club to regular verified member
        conn.execute(
            "UPDATE club_memberships SET role = 'member' WHERE club_id = ? AND role = 'president'",
            (club_id,),
        )
        # Grant verified president membership to the chosen student
        conn.execute(
            """
            INSERT INTO club_memberships (club_id, student_id, role, verified)
            VALUES (?, ?, 'president', 1)
            ON CONFLICT (club_id, student_id)
            DO UPDATE SET role = 'president', verified = 1
            """,
            (club_id, email),
        )
        conn.execute(
            "UPDATE clubs SET president_name = ?, president_email = ? WHERE id = ?",
            (student["full_name"], email, club_id),
        )
        conn.commit()
    return True, f"Assigned {student['full_name']} as President of {club['name']}."


def revoke_club_president(club_id, student_id):
    """Demote a club president back to regular member."""
    with get_db() as conn:
        conn.execute(
            "UPDATE club_memberships SET role = 'member' WHERE club_id = ? AND student_id = ? AND role = 'president'",
            (club_id, student_id),
        )
        conn.commit()
