"""Shared database helper supporting both local SQLite and cloud PostgreSQL (Neon/Supabase).

- When DATABASE_URL is not set: uses local SQLite (`students.db`) for zero-setup development.
- When DATABASE_URL is set (e.g. on Render with Neon/Supabase): uses PostgreSQL via psycopg
  with a lightweight compatibility wrapper so all existing `?` queries, `row["col"]` / `row[0]`
  lookups, and `cursor.lastrowid` calls work transparently.
"""

from contextlib import contextmanager
import re
import sqlite3

from flask import current_app

try:
    import psycopg
    from psycopg.rows import dict_row

    DBIntegrityError = (sqlite3.IntegrityError, psycopg.IntegrityError)
except ImportError:  # pragma: no cover - local dev without psycopg installed
    psycopg = None
    dict_row = None
    DBIntegrityError = (sqlite3.IntegrityError,)

# Tables that have an auto-incrementing integer `id` primary key
_TABLES_WITH_SERIAL_ID = {
    "clubs",
    "club_memberships",
    "club_announcements",
    "club_meetings",
    "club_resources",
    "events",
}


class _PgRow(dict):
    """Row object compatible with both sqlite3.Row['col'], row[0], and dict(row)."""

    def __init__(self, data):
        super().__init__(data)
        self._values = list(data.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class _PgCursorWrapper:
    """Thin wrapper over psycopg cursor providing sqlite3-compatible fetch and lastrowid."""

    def __init__(self, cur, lastrowid=None):
        self._cur = cur
        self.lastrowid = lastrowid

    @property
    def rowcount(self):
        return self._cur.rowcount

    def fetchone(self):
        row = self._cur.fetchone()
        return _PgRow(row) if row is not None else None

    def fetchall(self):
        return [_PgRow(r) for r in self._cur.fetchall()]


def _translate_sql_to_pg(sql):
    """Convert SQLite `?` placeholders to PostgreSQL `%s` and add RETURNING id on inserts."""
    # Escape any literal % before replacing ? with %s
    pg_sql = sql.replace("%", "%%").replace("?", "%s")
    returns_id = False

    match = re.match(r"^\s*INSERT\s+INTO\s+([a-zA-Z_][a-zA-Z0-9_]*)", pg_sql, flags=re.IGNORECASE)
    if match and "RETURNING" not in pg_sql.upper():
        table_name = match.group(1).lower()
        if table_name in _TABLES_WITH_SERIAL_ID:
            pg_sql = pg_sql.rstrip().rstrip(";") + " RETURNING id"
            returns_id = True

    return pg_sql, returns_id


class _PgConnectionWrapper:
    """Thin wrapper over psycopg connection matching sqlite3.Connection usage in services."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=None):
        pg_sql, returns_id = _translate_sql_to_pg(sql)
        cur = self._conn.cursor(row_factory=dict_row)
        cur.execute(pg_sql, params or ())
        lastrowid = None
        if returns_id:
            row = cur.fetchone()
            if row and "id" in row:
                lastrowid = row["id"]
        return _PgCursorWrapper(cur, lastrowid=lastrowid)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def get_db_path():
    """Return the configured SQLite database file path."""
    return current_app.config["DATABASE_PATH"]


def get_database_url():
    """Return the configured PostgreSQL DATABASE_URL, or empty string for local SQLite."""
    return (current_app.config.get("DATABASE_URL") or "").strip()


@contextmanager
def get_db():
    """Yield a database connection (PostgreSQL if DATABASE_URL is set, else SQLite)."""
    db_url = get_database_url()
    if db_url:
        if psycopg is None:
            raise RuntimeError("psycopg is required when DATABASE_URL is set. Install psycopg[binary].")
        raw_conn = psycopg.connect(db_url)
        conn = _PgConnectionWrapper(raw_conn)
        try:
            yield conn
        finally:
            conn.close()
        return

    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def _init_postgres(database_url):
    """Initialize all CampusHub tables in PostgreSQL (Neon / Supabase / Render)."""
    if psycopg is None:
        raise RuntimeError("psycopg is required when DATABASE_URL is set. Install psycopg[binary].")

    conn = psycopg.connect(database_url)
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS students (
                    student_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    roll_number TEXT UNIQUE NOT NULL,
                    branch TEXT NOT NULL,
                    year TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    bio TEXT DEFAULT '',
                    interests TEXT DEFAULT '',
                    github_url TEXT DEFAULT '',
                    linkedin_url TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS pending_registrations (
                    student_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    roll_number TEXT NOT NULL,
                    branch TEXT NOT NULL,
                    year TEXT NOT NULL,
                    otp TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS password_reset_otps (
                    student_id TEXT PRIMARY KEY,
                    otp TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    request_count INTEGER NOT NULL DEFAULT 1,
                    locked_until TEXT DEFAULT ''
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS admins (
                    email TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS clubs (
                    id SERIAL PRIMARY KEY,
                    slug TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Technical',
                    description TEXT NOT NULL,
                    president_name TEXT NOT NULL,
                    president_email TEXT DEFAULT '',
                    contact_email TEXT DEFAULT '',
                    meeting_venue TEXT DEFAULT '',
                    logo_url TEXT DEFAULT '',
                    about_text TEXT DEFAULT '',
                    focus_tags TEXT DEFAULT '',
                    key_activities TEXT DEFAULT '',
                    office_bearers_json TEXT DEFAULT '',
                    joint_secretaries_json TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS club_memberships (
                    id SERIAL PRIMARY KEY,
                    club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
                    student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
                    role TEXT NOT NULL DEFAULT 'member',
                    verified INTEGER NOT NULL DEFAULT 1,
                    can_schedule_meet INTEGER NOT NULL DEFAULT 0,
                    can_post_events INTEGER NOT NULL DEFAULT 0,
                    can_announce_members INTEGER NOT NULL DEFAULT 0,
                    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(club_id, student_id)
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS club_announcements (
                    id SERIAL PRIMARY KEY,
                    club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    is_urgent INTEGER NOT NULL DEFAULT 0,
                    audience TEXT NOT NULL DEFAULT 'members',
                    created_by TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS club_meetings (
                    id SERIAL PRIMARY KEY,
                    club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    meeting_date TEXT NOT NULL,
                    meeting_time TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    agenda TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS club_resources (
                    id SERIAL PRIMARY KEY,
                    club_id INTEGER NOT NULL REFERENCES clubs(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Guide',
                    description TEXT DEFAULT '',
                    resource_url TEXT NOT NULL,
                    created_by TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cur.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id SERIAL PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'other',
                    event_date TEXT NOT NULL,
                    event_time TEXT DEFAULT '',
                    venue TEXT DEFAULT '',
                    description TEXT NOT NULL,
                    image_url TEXT DEFAULT '',
                    registration_url TEXT DEFAULT '',
                    organizer TEXT NOT NULL DEFAULT 'Campus Administration',
                    club_id INTEGER DEFAULT NULL REFERENCES clubs(id) ON DELETE SET NULL,
                    is_exclusive INTEGER NOT NULL DEFAULT 0,
                    created_by TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Idempotent column upgrades for existing PostgreSQL databases
            for stmt in (
                "ALTER TABLE students ADD COLUMN IF NOT EXISTS bio TEXT DEFAULT ''",
                "ALTER TABLE students ADD COLUMN IF NOT EXISTS interests TEXT DEFAULT ''",
                "ALTER TABLE students ADD COLUMN IF NOT EXISTS github_url TEXT DEFAULT ''",
                "ALTER TABLE students ADD COLUMN IF NOT EXISTS linkedin_url TEXT DEFAULT ''",
                "ALTER TABLE events ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'other'",
                "ALTER TABLE events ADD COLUMN IF NOT EXISTS created_by TEXT DEFAULT ''",
                "ALTER TABLE club_announcements ADD COLUMN IF NOT EXISTS audience TEXT NOT NULL DEFAULT 'members'",
                "ALTER TABLE club_memberships ADD COLUMN IF NOT EXISTS can_schedule_meet INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE club_memberships ADD COLUMN IF NOT EXISTS can_post_events INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE club_memberships ADD COLUMN IF NOT EXISTS can_announce_members INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE clubs ADD COLUMN IF NOT EXISTS logo_url TEXT DEFAULT ''",
                "ALTER TABLE clubs ADD COLUMN IF NOT EXISTS about_text TEXT DEFAULT ''",
                "ALTER TABLE clubs ADD COLUMN IF NOT EXISTS focus_tags TEXT DEFAULT ''",
                "ALTER TABLE clubs ADD COLUMN IF NOT EXISTS key_activities TEXT DEFAULT ''",
                "ALTER TABLE clubs ADD COLUMN IF NOT EXISTS office_bearers_json TEXT DEFAULT ''",
                "ALTER TABLE clubs ADD COLUMN IF NOT EXISTS joint_secretaries_json TEXT DEFAULT ''",
            ):
                cur.execute(stmt)
        conn.commit()
    finally:
        conn.close()


def init_db(db_path, database_url=""):
    """Initialize all core and module database tables if they do not exist."""
    if database_url:
        _init_postgres(database_url)
        return

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")

    # Core student authentication tables (preserved from original schema)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            student_id TEXT PRIMARY KEY,
            full_name TEXT NOT NULL,
            roll_number TEXT UNIQUE NOT NULL,
            branch TEXT NOT NULL,
            year TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS pending_registrations (
            student_id TEXT PRIMARY KEY,
            full_name TEXT NOT NULL,
            roll_number TEXT NOT NULL,
            branch TEXT NOT NULL,
            year TEXT NOT NULL,
            otp TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_otps (
            student_id TEXT PRIMARY KEY,
            otp TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            request_count INTEGER NOT NULL DEFAULT 1,
            locked_until TEXT DEFAULT ''
        )
    """)

    # Portal administrator accounts (supports both DB admins and .env admin)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            email TEXT PRIMARY KEY,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Clubs module tables
    conn.execute("""
        CREATE TABLE IF NOT EXISTS clubs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Technical',
            description TEXT NOT NULL,
            president_name TEXT NOT NULL,
            president_email TEXT DEFAULT '',
            contact_email TEXT DEFAULT '',
            meeting_venue TEXT DEFAULT '',
            logo_url TEXT DEFAULT '',
            about_text TEXT DEFAULT '',
            focus_tags TEXT DEFAULT '',
            key_activities TEXT DEFAULT '',
            office_bearers_json TEXT DEFAULT '',
            joint_secretaries_json TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS club_memberships (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            club_id INTEGER NOT NULL,
            student_id TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'member',
            verified INTEGER NOT NULL DEFAULT 1,
            can_schedule_meet INTEGER NOT NULL DEFAULT 0,
            can_post_events INTEGER NOT NULL DEFAULT 0,
            can_announce_members INTEGER NOT NULL DEFAULT 0,
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(club_id, student_id),
            FOREIGN KEY (club_id) REFERENCES clubs(id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS club_announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            club_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            is_urgent INTEGER NOT NULL DEFAULT 0,
            audience TEXT NOT NULL DEFAULT 'members',
            created_by TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (club_id) REFERENCES clubs(id) ON DELETE CASCADE
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS club_meetings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            club_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            meeting_date TEXT NOT NULL,
            meeting_time TEXT NOT NULL,
            venue TEXT NOT NULL,
            agenda TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (club_id) REFERENCES clubs(id) ON DELETE CASCADE
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS club_resources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            club_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Guide',
            description TEXT DEFAULT '',
            resource_url TEXT NOT NULL,
            created_by TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (club_id) REFERENCES clubs(id) ON DELETE CASCADE
        )
    """)

    # Events module table (supports both public and club-exclusive events)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'other',
            event_date TEXT NOT NULL,
            event_time TEXT DEFAULT '',
            venue TEXT DEFAULT '',
            description TEXT NOT NULL,
            image_url TEXT DEFAULT '',
            registration_url TEXT DEFAULT '',
            organizer TEXT NOT NULL DEFAULT 'Campus Administration',
            club_id INTEGER DEFAULT NULL,
            is_exclusive INTEGER NOT NULL DEFAULT 0,
            created_by TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (club_id) REFERENCES clubs(id) ON DELETE SET NULL
        )
    """)

    # Idempotent column migrations for pre-existing students.db files
    existing_student_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(students)").fetchall()
    }
    for col_name in ("bio", "interests", "github_url", "linkedin_url"):
        if col_name not in existing_student_cols:
            conn.execute(f"ALTER TABLE students ADD COLUMN {col_name} TEXT DEFAULT ''")

    existing_event_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(events)").fetchall()
    }
    if "category" not in existing_event_cols:
        conn.execute("ALTER TABLE events ADD COLUMN category TEXT NOT NULL DEFAULT 'other'")
    if "created_by" not in existing_event_cols:
        conn.execute("ALTER TABLE events ADD COLUMN created_by TEXT DEFAULT ''")

    existing_ann_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(club_announcements)").fetchall()
    }
    if "audience" not in existing_ann_cols:
        conn.execute("ALTER TABLE club_announcements ADD COLUMN audience TEXT NOT NULL DEFAULT 'members'")

    existing_mem_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(club_memberships)").fetchall()
    }
    for col_name in ("can_schedule_meet", "can_post_events", "can_announce_members"):
        if col_name not in existing_mem_cols:
            conn.execute(f"ALTER TABLE club_memberships ADD COLUMN {col_name} INTEGER NOT NULL DEFAULT 0")

    existing_club_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(clubs)").fetchall()
    }
    for col_name in ("logo_url", "about_text", "focus_tags", "key_activities", "office_bearers_json", "joint_secretaries_json"):
        if col_name not in existing_club_cols:
            conn.execute(f"ALTER TABLE clubs ADD COLUMN {col_name} TEXT DEFAULT ''")

    conn.commit()
    conn.close()
