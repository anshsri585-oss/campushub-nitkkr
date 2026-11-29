"""Service layer for CampusHub Clubs module and RBAC membership management."""

from datetime import datetime, timedelta, timezone
import json
import re
from urllib.parse import urlencode

from campushub.core.db import get_db
from campushub.modules.events import service as events_service

IST_TZ = timezone(timedelta(hours=5, minutes=30))


def _sql_ts_to_ist_date(value):
    """Parse a SQL CURRENT_TIMESTAMP string (UTC) into an IST date, or None."""
    if not value:
        return None
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST_TZ).date()
    text = str(value).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(text[:26], fmt)
            if fmt == "%Y-%m-%d":
                return dt.date()
            return dt.replace(tzinfo=timezone.utc).astimezone(IST_TZ).date()
        except ValueError:
            continue
    return None


def build_google_calendar_url(club, meet):
    """Build a Google Calendar template URL pre-filled with the Club Meet details."""
    title = f"{club['name']} – {meet.get('title') or 'Club Meet'}"
    location = meet.get("venue") or club.get("meeting_venue") or "NIT Kurukshetra"
    details = (
        f"Club: {club['name']}\n"
        f"Date: {meet.get('meeting_date', '')}\n"
        f"Time: {meet.get('meeting_time', '')}\n"
        f"Agenda: {meet.get('agenda') or 'Club member meeting.'}"
    )

    params = {
        "action": "TEMPLATE",
        "text": title,
        "location": location,
        "details": details,
    }

    # Try to parse date + start time into Google Calendar YYYYMMDDTHHMMSS/YYYYMMDDTHHMMSS
    date_str = (meet.get("meeting_date") or "").strip()
    cleaned_date = re.sub(r"^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*,?\s*", "", date_str, flags=re.IGNORECASE)
    cleaned_date = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", cleaned_date, flags=re.IGNORECASE)
    cleaned_date = re.sub(r"\s+", " ", cleaned_date.replace(",", " ")).strip()

    parsed_date = None
    for fmt in ("%b %d %Y", "%B %d %Y", "%d %b %Y", "%d %B %Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            parsed_date = datetime.strptime(cleaned_date, fmt)
            break
        except ValueError:
            continue

    if parsed_date:
        time_str = (meet.get("meeting_time") or "").strip()
        time_match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?", time_str, flags=re.IGNORECASE)
        hour, minute = 17, 0
        if time_match:
            hour = int(time_match.group(1))
            minute = int(time_match.group(2) or 0)
            meridiem = (time_match.group(3) or "").upper()
            if meridiem == "PM" and hour < 12:
                hour += 12
            elif meridiem == "AM" and hour == 12:
                hour = 0
        start_dt = parsed_date.replace(hour=min(hour, 23), minute=min(minute, 59), second=0)
        end_dt = start_dt + timedelta(hours=1)
        params["dates"] = f"{start_dt.strftime('%Y%m%dT%H%M%S')}/{end_dt.strftime('%Y%m%dT%H%M%S')}"

    return "https://calendar.google.com/calendar/render?" + urlencode(params)


def _split_event_date(date_str):
    """Parse any common event date string into a clean (3-char Month, 1-2 char Day) tuple."""
    raw = (date_str or "").strip()
    if not raw:
        return "TBD", "—"

    cleaned = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", raw, flags=re.IGNORECASE)
    cleaned = cleaned.replace(",", " ").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)

    for fmt in (
        "%b %d %Y",
        "%B %d %Y",
        "%d %b %Y",
        "%d %B %Y",
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%d.%m.%Y",
        "%b %d",
        "%B %d",
        "%d %b",
        "%d %B",
    ):
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%b"), str(dt.day)
        except ValueError:
            continue

    # Fallback: extract first month-like word and first 1-2 digit day number
    month_match = re.search(r"[A-Za-z]{3,}", cleaned)
    day_match = re.search(r"\b(\d{1,2})\b", cleaned)
    month = month_match.group(0)[:3].title() if month_match else "DATE"
    day = day_match.group(1) if day_match else "—"
    return month, day

CLUB_TABS = {
    "my": {"label": "My Clubs"},
    "cultural": {"label": "Cultural Clubs"},
    "technical": {"label": "Technical Societies"},
}

STARTER_CLUBS = [
    {
        "slug": "coding-club",
        "name": "Coding Club",
        "category": "Technical Society",
        "description": "Competitive programming, software engineering, open-source sprints, and annual hackathons at NIT Kurukshetra.",
        "president_name": "Aarav Sharma",
        "president_email": "codingclub@nitkkr.ac.in",
        "contact_email": "codingclub@nitkkr.ac.in",
        "meeting_venue": "CCN Lab 2",
    },
    {
        "slug": "technobyte",
        "name": "Technobyte",
        "category": "Technical Society",
        "description": "Official computer science & IT technical society organizing workshops, Techspardha events, and project showcases.",
        "president_name": "Rohan Verma",
        "president_email": "technobyte@nitkkr.ac.in",
        "contact_email": "technobyte@nitkkr.ac.in",
        "meeting_venue": "L Block, LH-1",
    },
    {
        "slug": "robotics-club",
        "name": "Embedded Systems & Robotics Club",
        "category": "Technical Society",
        "description": "Hands-on robotics, autonomous vehicles, IoT hardware builds, and national robotics competitions.",
        "president_name": "Kabir Mehta",
        "president_email": "robotics@nitkkr.ac.in",
        "contact_email": "robotics@nitkkr.ac.in",
        "meeting_venue": "Robotics Lab",
    },
    {
        "slug": "photography-club",
        "name": "Photography Club",
        "category": "Cultural Club",
        "description": "Visual storytelling, campus photowalks, event coverage, cinematography, and darkroom/editing workshops.",
        "president_name": "Ananya Gupta",
        "president_email": "photography@nitkkr.ac.in",
        "contact_email": "photography@nitkkr.ac.in",
        "meeting_venue": "Student Activity Centre",
    },
    {
        "slug": "dramatics-club",
        "name": "Dramatics Club",
        "category": "Cultural Club",
        "description": "Stage plays, nukkad natak, scriptwriting, improv sessions, and Confluence theatre productions.",
        "president_name": "Vikram Nair",
        "president_email": "dramatics@nitkkr.ac.in",
        "contact_email": "dramatics@nitkkr.ac.in",
        "meeting_venue": "Open Air Theatre (OAT)",
    },
    {
        "slug": "music-club",
        "name": "Music Club",
        "category": "Cultural Club",
        "description": "Vocals, instrumental bands, acoustic jams, open mic nights, and live performances across campus.",
        "president_name": "Meera Joshi",
        "president_email": "musicclub@nitkkr.ac.in",
        "contact_email": "musicclub@nitkkr.ac.in",
        "meeting_venue": "Seminar Hall",
    },
]


def ensure_starter_clubs():
    """Populate starter NIT Kurukshetra clubs once if the clubs table is empty."""
    with get_db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM clubs").fetchone()[0]
        if count > 0:
            return

        for club in STARTER_CLUBS:
            cursor = conn.execute(
                """
                INSERT INTO clubs (slug, name, category, description, president_name,
                                   president_email, contact_email, meeting_venue)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    club["slug"],
                    club["name"],
                    club["category"],
                    club["description"],
                    club["president_name"],
                    club["president_email"],
                    club["contact_email"],
                    club["meeting_venue"],
                ),
            )
            club_id = cursor.lastrowid
            conn.execute(
                """
                INSERT INTO club_announcements (club_id, title, body, is_urgent, audience, created_by)
                VALUES (?, ?, ?, ?, 'members', ?)
                """,
                (
                    club_id,
                    f"Welcome to {club['name']} Member Portal",
                    "Internal schedules, meeting minutes, and member-only event updates are posted here.",
                    0,
                    club["president_name"],
                ),
            )
        conn.commit()


def get_all_clubs():
    """Return all clubs ordered alphabetically."""
    ensure_starter_clubs()
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, slug, name, category, description, president_name,
                   president_email, contact_email, meeting_venue, logo_url
            FROM clubs
            ORDER BY name ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_student_clubs(student_id):
    """Return clubs where the given student is a verified member."""
    ensure_starter_clubs()
    if not student_id:
        return []
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.slug, c.name, c.category, c.description,
                   c.president_name, c.meeting_venue, c.logo_url, m.role
            FROM clubs c
            JOIN club_memberships m ON m.club_id = c.id
            WHERE m.student_id = ? AND m.verified = 1
            ORDER BY c.name ASC
            """,
            (student_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_clubs_for_tab(tab="my", student_id=None, is_admin=False, query=""):
    """Return clubs filtered by tab ('my', 'cultural', 'technical') and search query."""
    ensure_starter_clubs()

    if tab == "my":
        if is_admin and not student_id:
            clubs = get_all_clubs()
        else:
            clubs = get_student_clubs(student_id)
    elif tab == "cultural":
        clubs = [c for c in get_all_clubs() if "cultural" in (c.get("category") or "").lower()]
    elif tab == "technical":
        clubs = [c for c in get_all_clubs() if "technical" in (c.get("category") or "").lower()]
    else:
        clubs = get_all_clubs()

    if query:
        q = query.strip().lower()
        clubs = [
            c for c in clubs
            if q in c["name"].lower()
            or q in c["description"].lower()
            or q in (c.get("category") or "").lower()
            or q in (c.get("president_name") or "").lower()
        ]
    return clubs


def get_club_by_slug(slug):
    """Fetch a single club by slug, or None."""
    ensure_starter_clubs()
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, slug, name, category, description, president_name,
                   president_email, contact_email, meeting_venue, logo_url,
                   about_text, focus_tags, key_activities,
                   office_bearers_json, joint_secretaries_json
            FROM clubs
            WHERE slug = ?
            """,
            (slug,),
        ).fetchone()
    return dict(row) if row else None


def get_membership(student_id, club_id):
    """Return the verified membership row (including Secretary permissions) for a student in a club."""
    if not student_id or not club_id:
        return None
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, club_id, student_id, role, verified,
                   can_schedule_meet, can_post_events, can_announce_members, joined_at
            FROM club_memberships
            WHERE student_id = ? AND club_id = ? AND verified = 1
            """,
            (student_id, club_id),
        ).fetchone()
    return dict(row) if row else None


def is_verified_member(student_id, club_id, is_admin=False):
    """Return True if user is a verified club member or portal admin."""
    if is_admin:
        return True
    return get_membership(student_id, club_id) is not None


def get_club_permissions(student_id, club_id, is_admin=False):
    """Return granular permission flags for President, Admin, Secretary, or Member."""
    if is_admin:
        return {
            "role": "admin",
            "is_president": True,
            "is_secretary": False,
            "can_manage_members": True,
            "can_schedule_meet": True,
            "can_post_events": True,
            "can_announce_members": True,
            "can_announce_public": True,
            "has_any_manage_access": True,
        }

    m = get_membership(student_id, club_id)
    if not m:
        return {
            "role": None,
            "is_president": False,
            "is_secretary": False,
            "can_manage_members": False,
            "can_schedule_meet": False,
            "can_post_events": False,
            "can_announce_members": False,
            "can_announce_public": False,
            "has_any_manage_access": False,
        }

    role = (m.get("role") or "member").lower()
    is_pres = role in ("president", "admin", "lead")
    is_sec = role == "secretary"

    can_meet = is_pres or (is_sec and bool(m.get("can_schedule_meet")))
    can_events = is_pres or (is_sec and bool(m.get("can_post_events")))
    can_ann_mem = is_pres or (is_sec and bool(m.get("can_announce_members")))

    return {
        "role": role,
        "is_president": is_pres,
        "is_secretary": is_sec,
        "can_manage_members": is_pres,
        "can_schedule_meet": can_meet,
        "can_post_events": can_events,
        "can_announce_members": can_ann_mem,
        "can_announce_public": is_pres,
        "has_any_manage_access": is_pres or can_meet or can_events or can_ann_mem,
    }


def is_club_manager(student_id, club_id, is_admin=False):
    """Return True if user is portal admin, president, or secretary with at least one granted permission."""
    return get_club_permissions(student_id, club_id, is_admin=is_admin)["has_any_manage_access"]


def get_managed_clubs_for_student(student_id):
    """Return all clubs where this student is a President, Lead, Admin, or permitted Secretary."""
    if not student_id:
        return []
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.slug, c.name, c.logo_url, m.role,
                   m.can_schedule_meet, m.can_post_events, m.can_announce_members
            FROM club_memberships m
            JOIN clubs c ON c.id = m.club_id
            WHERE m.student_id = ? AND m.verified = 1
              AND (
                    m.role IN ('president', 'admin', 'lead')
                    OR (
                        m.role = 'secretary'
                        AND (m.can_schedule_meet = 1 OR m.can_post_events = 1 OR m.can_announce_members = 1)
                    )
              )
            ORDER BY CASE m.role WHEN 'president' THEN 1 ELSE 2 END, c.name ASC
            """,
            (student_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_managed_club_for_student(student_id):
    """Return the primary club dict if this student has manage access to any club."""
    clubs = get_managed_clubs_for_student(student_id)
    return clubs[0] if clubs else None


def get_club_public_events(club_id, club_name):
    """Return public events associated with a club, sorted by event date."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, title, category, event_date, event_time, venue,
                   description, image_url, registration_url, organizer, club_id
            FROM events
            WHERE is_exclusive = 0 AND (club_id = ? OR LOWER(organizer) = LOWER(?))
            ORDER BY id DESC
            """,
            (club_id, club_name),
        ).fetchall()
    return events_service.sort_events_by_date([dict(row) for row in rows])


def get_club_about_profile(club):
    """Return structured About metadata (focus tags, key activities, office bearers)."""
    is_tech = "technical" in (club.get("category") or "").lower()
    slug = club.get("slug", "")

    if is_tech:
        focus_tags = [
            ("code", "Competitive Coding"),
            ("laptop", "Development"),
            ("layers", "Projects"),
            ("users", "Learn & Share"),
        ]
        activities = [
            "Coding contests and hackathons",
            "Workshops on modern technologies",
            "Project collaborations and mentorship",
            "Talks and sessions by industry experts",
        ]
    else:
        focus_tags = [
            ("spark", "Creative Expression"),
            ("stage", "Live Showcases"),
            ("layers", "Workshops"),
            ("users", "Community & Culture"),
        ]
        activities = [
            "Campus performances and cultural showcases",
            "Weekly skill-building practice sessions",
            "Confluence & inter-college fest participation",
            "Peer mentorship and collaborative productions",
        ]

    office_bearers = [
        {
            "role": "President",
            "name": club.get("president_name") or "Aarav Sharma",
            "phone": "+91 98765 43210",
            "email": club.get("president_email") or f"{slug}@nitkkr.ac.in",
        },
        {
            "role": "Secretary",
            "name": "Riya Kapoor",
            "phone": "+91 98765 12345",
            "email": "riya@nitkkr.ac.in",
        },
    ]

    joint_secretaries = [
        {
            "name": "Kunal Verma",
            "phone": "+91 98123 45678",
            "email": "kunal@nitkkr.ac.in",
        },
        {
            "name": "Megha Singh",
            "phone": "+91 98987 65432",
            "email": "megha@nitkkr.ac.in",
        },
    ]

    # Override defaults with President-edited custom text if saved in DB
    custom_about = (club.get("about_text") or "").strip()
    about_text = custom_about or (
        f"The {club.get('name', 'Club')} is a student-driven community at NIT Kurukshetra. "
        f"{club.get('description', '')}"
    )

    custom_tags = [
        t.strip() for t in (club.get("focus_tags") or "").split(",") if t.strip()
    ]
    if custom_tags:
        focus_tags = [("spark", t) for t in custom_tags]

    custom_activities = [
        line.strip() for line in (club.get("key_activities") or "").splitlines() if line.strip()
    ]
    if custom_activities:
        activities = custom_activities

    # Override Office Bearers & Joint Secretaries if edited by President
    raw_bearers = (club.get("office_bearers_json") or "").strip()
    if raw_bearers:
        try:
            parsed_bearers = json.loads(raw_bearers)
            if isinstance(parsed_bearers, list) and parsed_bearers:
                office_bearers = parsed_bearers
        except (ValueError, TypeError):
            pass

    raw_joints = (club.get("joint_secretaries_json") or "").strip()
    if raw_joints:
        try:
            parsed_joints = json.loads(raw_joints)
            if isinstance(parsed_joints, list):
                joint_secretaries = parsed_joints
        except (ValueError, TypeError):
            pass

    pres_bearer = next(
        (b for b in office_bearers if (b.get("role") or "").lower() == "president"),
        office_bearers[0] if office_bearers else {"role": "President", "name": "", "phone": "", "email": ""},
    )
    sec_bearer = next(
        (b for b in office_bearers if (b.get("role") or "").lower() == "secretary"),
        office_bearers[1] if len(office_bearers) > 1 else {"role": "Secretary", "name": "", "phone": "", "email": ""},
    )
    joint_lines = "\n".join(
        f"{j.get('name', '')} | {j.get('phone', '')} | {j.get('email', '')}".strip()
        for j in joint_secretaries
        if j.get("name")
    )

    return {
        "about_text": about_text,
        "focus_tags": focus_tags,
        "focus_tags_csv": ", ".join(label for _, label in focus_tags),
        "activities": activities,
        "activities_text": "\n".join(activities),
        "office_bearers": office_bearers,
        "joint_secretaries": joint_secretaries,
        "president_bearer": pres_bearer,
        "secretary_bearer": sec_bearer,
        "joint_secretaries_text": joint_lines,
    }


def _starter_club_events(club):
    """Fallback club events shown in Overview when no DB events exist for this club."""
    is_tech = "technical" in (club.get("category") or "").lower()
    name = club["name"]
    if is_tech:
        return [
            {
                "title": "TechFusion '26",
                "tag": "Hackathon",
                "month": "Dec",
                "day": "5",
                "event_time": "5:00 PM",
                "venue": "Open Air Theatre (OAT)",
                "organizer": name,
                "registration_url": "https://forms.google.com",
            },
            {
                "title": "DSA Bootcamp",
                "tag": "Workshop",
                "month": "Dec",
                "day": "12",
                "event_time": "4:00 PM",
                "venue": club.get("meeting_venue") or "CS-204",
                "organizer": name,
                "registration_url": "https://forms.google.com",
            },
        ]
    return [
        {
            "title": "Open Stage Showcase",
            "tag": "Performance",
            "month": "Dec",
            "day": "10",
            "event_time": "6:00 PM",
            "venue": club.get("meeting_venue") or "OAT",
            "organizer": name,
            "registration_url": "https://forms.google.com",
        },
        {
            "title": "Creative Workshop",
            "tag": "Workshop",
            "month": "Dec",
            "day": "15",
            "event_time": "4:30 PM",
            "venue": "Seminar Hall",
            "organizer": name,
            "registration_url": "https://forms.google.com",
        },
    ]


def _starter_club_resources(club):
    """Fallback resources shown in the Resources tab when none are uploaded yet."""
    is_tech = "technical" in (club.get("category") or "").lower()
    if is_tech:
        return [
            {
                "title": "DSA & Problem Solving Roadmap",
                "category": "Guide",
                "description": "Curated topic-wise sheet, practice problems, and contest editorials.",
                "resource_url": "https://github.com",
            },
            {
                "title": "Club GitHub Organization & Starter Kits",
                "category": "Repository",
                "description": "Boilerplate templates for web, ML, and hackathon projects.",
                "resource_url": "https://github.com",
            },
        ]
    return [
        {
            "title": "Club Handbook & Practice Schedule",
            "category": "Handbook",
            "description": "Member guidelines, equipment booking rules, and rehearsal calendar.",
            "resource_url": "https://drive.google.com",
        },
        {
            "title": "Event Archive & Media Drive",
            "category": "Media",
            "description": "Photos, scripts, and highlight reels from previous fests.",
            "resource_url": "https://drive.google.com",
        },
    ]


def get_club_dashboard_data(club):
    """Fetch internal announcements, meetings, events, resources, members, and about info."""
    club_id = club["id"]
    with get_db() as conn:
        announcements = conn.execute(
            """
            SELECT id, title, body, is_urgent, audience, created_by, created_at
            FROM club_announcements
            WHERE club_id = ?
            ORDER BY is_urgent DESC, id DESC
            """,
            (club_id,),
        ).fetchall()

        meetings = conn.execute(
            """
            SELECT id, title, meeting_date, meeting_time, venue, agenda
            FROM club_meetings
            WHERE club_id = ?
            ORDER BY id DESC
            """,
            (club_id,),
        ).fetchall()

        db_events = conn.execute(
            """
            SELECT id, title, category, event_date, event_time, venue, description, registration_url, organizer
            FROM events
            WHERE club_id = ? OR LOWER(organizer) = LOWER(?)
            ORDER BY id DESC
            """,
            (club_id, club["name"]),
        ).fetchall()

        resources = conn.execute(
            """
            SELECT id, title, category, description, resource_url, created_by
            FROM club_resources
            WHERE club_id = ?
            ORDER BY id DESC
            """,
            (club_id,),
        ).fetchall()

        members = conn.execute(
            """
            SELECT m.student_id, m.role, m.joined_at,
                   m.can_schedule_meet, m.can_post_events, m.can_announce_members,
                   s.full_name, s.roll_number, s.branch, s.year
            FROM club_memberships m
            JOIN students s ON s.student_id = m.student_id
            WHERE m.club_id = ? AND m.verified = 1
            ORDER BY
                CASE m.role
                    WHEN 'president' THEN 1
                    WHEN 'secretary' THEN 2
                    WHEN 'lead' THEN 3
                    ELSE 4
                END,
                s.full_name ASC
            """,
            (club_id,),
        ).fetchall()

    # Sort club events chronologically by event date and display top 4
    sorted_db_events = events_service.sort_events_by_date([dict(row) for row in db_events])[:4]
    upcoming_events = []
    for ev in sorted_db_events:
        month, day = _split_event_date(ev.get("event_date"))
        ev["month"] = month
        ev["day"] = day
        ev["tag"] = "Club Event"
        upcoming_events.append(ev)

    meeting_list = [dict(r) for r in meetings]
    next_meeting = None
    if meeting_list:
        next_meeting = dict(meeting_list[0])
        next_meeting["google_calendar_url"] = build_google_calendar_url(club, next_meeting)

    resource_list = [dict(r) for r in resources]

    all_announcements = [dict(r) for r in announcements]
    member_messages = [a for a in all_announcements if (a.get("audience") or "members") == "members"]
    public_announcements = [a for a in all_announcements if (a.get("audience") or "members") == "public"]

    return {
        "announcements": all_announcements,
        "member_messages": member_messages,
        "public_announcements": public_announcements,
        "meetings": meeting_list,
        "next_meeting": next_meeting,
        "upcoming_events": upcoming_events,
        "resources": resource_list,
        "members": [dict(r) for r in members],
        "about": get_club_about_profile(club),
    }


def add_resource(club_id, title, resource_url, category="Guide", description="", created_by=""):
    """Add a shared club resource link and notify verified club members."""
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO club_resources (club_id, title, category, description, resource_url, created_by)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (club_id, title, category, description, resource_url, created_by),
        )
        club_row = conn.execute("SELECT name FROM clubs WHERE id = ?", (club_id,)).fetchone()
        club_name = club_row["name"] if club_row else "the club"

        notif_title = f"New Resource: {title}"
        notif_body = f"A new {category} resource has been uploaded in {club_name}."
        if description:
            notif_body = f"{notif_body} {description}"

        conn.execute(
            """
            INSERT INTO club_announcements (club_id, title, body, is_urgent, audience, created_by)
            VALUES (?, ?, ?, 0, 'members', ?)
            """,
            (club_id, notif_title, notif_body, created_by or "Club President"),
        )
        conn.commit()


def add_announcement(club_id, title, body, is_urgent=False, audience="members", created_by=""):
    """Create a club announcement for either 'members' (club-only) or 'public' (whole audience)."""
    clean_audience = "public" if (audience or "").strip().lower() == "public" else "members"
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO club_announcements (club_id, title, body, is_urgent, audience, created_by)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (club_id, title, body, 1 if is_urgent else 0, clean_audience, created_by),
        )
        conn.commit()


def add_meeting(club_id, title, meeting_date, meeting_time, venue, agenda=""):
    """Schedule an internal club meeting."""
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO club_meetings (club_id, title, meeting_date, meeting_time, venue, agenda)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (club_id, title, meeting_date, meeting_time, venue, agenda),
        )
        conn.commit()


def add_verified_member(club_id, identifier, role="member"):
    """Verify and add a registered student to a club by roll number or college email."""
    value = (identifier or "").strip()
    if not value:
        return False, "Please enter a student roll number or college email."

    if role not in ("member", "secretary", "lead", "president"):
        role = "member"

    with get_db() as conn:
        student = conn.execute(
            """
            SELECT student_id, full_name, roll_number
            FROM students
            WHERE LOWER(student_id) = LOWER(?) OR LOWER(roll_number) = LOWER(?)
            """,
            (value, value),
        ).fetchone()
        if not student:
            return False, f"No registered student found for '{value}'."

        conn.execute(
            """
            INSERT INTO club_memberships (club_id, student_id, role, verified)
            VALUES (?, ?, ?, 1)
            ON CONFLICT (club_id, student_id)
            DO UPDATE SET role = excluded.role, verified = 1
            """,
            (club_id, student["student_id"], role),
        )
        conn.commit()
    return True, f"Added {student['full_name']} ({student['roll_number']}) as {role.title()}."


def update_member_role(club_id, student_id, new_role):
    """Update a club member's role; defaults Secretary permissions to enabled when promoted."""
    if new_role not in ("member", "secretary", "lead"):
        return False
    default_perm = 1 if new_role == "secretary" else 0
    with get_db() as conn:
        conn.execute(
            """
            UPDATE club_memberships
            SET role = ?, can_schedule_meet = ?, can_post_events = ?, can_announce_members = ?
            WHERE club_id = ? AND student_id = ? AND role != 'president'
            """,
            (new_role, default_perm, default_perm, default_perm, club_id, student_id),
        )
        conn.commit()
    return True


def update_secretary_permissions(
    club_id,
    student_id,
    *,
    can_schedule_meet=False,
    can_post_events=False,
    can_announce_members=False,
):
    """Update the 3 granular permissions granted by the President to a Secretary."""
    with get_db() as conn:
        conn.execute(
            """
            UPDATE club_memberships
            SET can_schedule_meet = ?, can_post_events = ?, can_announce_members = ?
            WHERE club_id = ? AND student_id = ? AND role = 'secretary'
            """,
            (
                1 if can_schedule_meet else 0,
                1 if can_post_events else 0,
                1 if can_announce_members else 0,
                club_id,
                student_id,
            ),
        )
        conn.commit()


def get_header_club_updates(student_id=None, limit=8, target_date=None):
    """Return today's club meets, announcements & resource alerts for header bell (resets daily)."""
    today_date = target_date or datetime.now(IST_TZ).date()
    updates = []
    with get_db() as conn:
        if student_id:
            meets = conn.execute(
                """
                SELECT m.id, m.title, m.meeting_date, m.meeting_time, m.venue, m.created_at,
                       c.name AS club_name, c.slug
                FROM club_meetings m
                JOIN club_memberships cm ON cm.club_id = m.club_id
                JOIN clubs c ON c.id = m.club_id
                WHERE cm.student_id = ? AND cm.verified = 1
                ORDER BY m.id DESC
                LIMIT 10
                """,
                (student_id,),
            ).fetchall()
            for row in meets:
                created_day = _sql_ts_to_ist_date(row["created_at"])
                meet_day = events_service.parse_event_date(row["meeting_date"], reference_date=today_date)
                if created_day != today_date and meet_day != today_date:
                    continue
                updates.append({
                    "uid": f"meet:{row['id']}",
                    "kind": "Club Meet",
                    "tone": "purple",
                    "title": f"{row['club_name']}: {row['title']}",
                    "subtitle": f"{row['meeting_date']} · {row['meeting_time']} · {row['venue']}",
                    "url_type": "club_dashboard",
                    "url_section": "overview",
                    "slug": row["slug"],
                    "is_urgent": False,
                    "created_at": str(row["created_at"] or ""),
                })

            member_anns = conn.execute(
                """
                SELECT a.id, a.title, a.is_urgent, a.audience, a.created_at,
                       c.name AS club_name, c.slug
                FROM club_announcements a
                JOIN club_memberships cm ON cm.club_id = a.club_id
                JOIN clubs c ON c.id = a.club_id
                WHERE cm.student_id = ? AND cm.verified = 1
                ORDER BY a.is_urgent DESC, a.id DESC
                LIMIT 15
                """,
                (student_id,),
            ).fetchall()
            for row in member_anns:
                if _sql_ts_to_ist_date(row["created_at"]) != today_date:
                    continue
                is_resource_alert = (row["title"] or "").startswith("New Resource:")
                if row["is_urgent"]:
                    kind, tone = "Urgent Club Update", "rose"
                elif is_resource_alert:
                    kind, tone = "New Resource", "purple"
                else:
                    kind, tone = "Club Update", "rose"

                updates.append({
                    "uid": f"ann:{row['id']}",
                    "kind": kind,
                    "tone": tone,
                    "title": row["title"],
                    "subtitle": row["club_name"],
                    "url_type": "club_dashboard",
                    "url_section": "resources" if is_resource_alert else "overview",
                    "slug": row["slug"],
                    "is_urgent": bool(row["is_urgent"]),
                    "created_at": str(row["created_at"] or ""),
                })

        public_anns = conn.execute(
            """
            SELECT a.id, a.title, a.is_urgent, a.created_at, c.name AS club_name, c.slug
            FROM club_announcements a
            JOIN clubs c ON c.id = a.club_id
            WHERE a.audience = 'public'
            ORDER BY a.is_urgent DESC, a.id DESC
            LIMIT 10
            """
        ).fetchall()
        seen_titles = {(u["subtitle"], u["title"]) for u in updates}
        for row in public_anns:
            if _sql_ts_to_ist_date(row["created_at"]) != today_date:
                continue
            if (row["club_name"], row["title"]) in seen_titles:
                continue
            updates.append({
                "uid": f"ann:{row['id']}",
                "kind": "Urgent Public Notice" if row["is_urgent"] else "Public Club Notice",
                "tone": "rose" if row["is_urgent"] else "green",
                "title": row["title"],
                "subtitle": row["club_name"],
                "url_type": "club_detail",
                "url_section": "overview",
                "slug": row["slug"],
                "is_urgent": bool(row["is_urgent"]),
                "created_at": str(row["created_at"] or ""),
            })

    return updates[:limit]


def remove_member(club_id, student_id):
    """Remove a non-president member from a club."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM club_memberships WHERE club_id = ? AND student_id = ? AND role != 'president'",
            (club_id, student_id),
        )
        conn.commit()


def delete_announcement(club_id, announcement_id):
    """Delete an internal announcement belonging to this club."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM club_announcements WHERE id = ? AND club_id = ?",
            (announcement_id, club_id),
        )
        conn.commit()


def delete_meeting(club_id, meeting_id):
    """Delete a scheduled meeting belonging to this club."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM club_meetings WHERE id = ? AND club_id = ?",
            (meeting_id, club_id),
        )
        conn.commit()


def delete_resource(club_id, resource_id):
    """Delete a club resource belonging to this club."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM club_resources WHERE id = ? AND club_id = ?",
            (resource_id, club_id),
        )
        conn.commit()


def update_club_info(
    club_id,
    description,
    about_text=None,
    focus_tags=None,
    key_activities=None,
    contact_email=None,
    meeting_venue=None,
    office_bearers_json=None,
    joint_secretaries_json=None,
):
    """Allow Club President or Admin to update all editable club page text (visible to everyone)."""
    clean_desc = (description or "").strip()
    if not clean_desc:
        return False, "Club tagline / description cannot be empty."

    with get_db() as conn:
        conn.execute(
            """
            UPDATE clubs
            SET description = ?,
                about_text = COALESCE(?, about_text),
                focus_tags = COALESCE(?, focus_tags),
                key_activities = COALESCE(?, key_activities),
                contact_email = COALESCE(?, contact_email),
                meeting_venue = COALESCE(?, meeting_venue),
                office_bearers_json = COALESCE(?, office_bearers_json),
                joint_secretaries_json = COALESCE(?, joint_secretaries_json)
            WHERE id = ?
            """,
            (
                clean_desc,
                about_text.strip() if about_text is not None else None,
                focus_tags.strip() if focus_tags is not None else None,
                key_activities.strip() if key_activities is not None else None,
                contact_email.strip() if contact_email is not None else None,
                meeting_venue.strip() if meeting_venue is not None else None,
                office_bearers_json if office_bearers_json is not None else None,
                joint_secretaries_json if joint_secretaries_json is not None else None,
                club_id,
            ),
        )
        conn.commit()
    return True, "Club page content updated for everyone!"


def create_club(
    name,
    category="Technical Society",
    description="",
    president_name="TBD",
    contact_email="",
    meeting_venue="",
    logo_url="",
):
    """Create a new club/society (Admin action) with a unique URL slug and required logo."""
    clean_name = (name or "").strip()
    if not clean_name:
        return False, "Club name is required."
    clean_logo = (logo_url or "").strip()
    if not clean_logo:
        return False, "Club logo image is required."

    base_slug = re.sub(r"[^a-z0-9]+", "-", clean_name.lower()).strip("-") or "club"
    clean_category = (category or "Technical Society").strip()
    if clean_category not in ("Cultural Club", "Technical Society"):
        clean_category = "Technical Society"

    with get_db() as conn:
        slug = base_slug
        suffix = 2
        while conn.execute("SELECT 1 FROM clubs WHERE slug = ?", (slug,)).fetchone():
            slug = f"{base_slug}-{suffix}"
            suffix += 1

        conn.execute(
            """
            INSERT INTO clubs
                (slug, name, category, description, president_name, president_email, contact_email, meeting_venue, logo_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                slug,
                clean_name,
                clean_category,
                (description or f"Official {clean_name} at NIT Kurukshetra.").strip(),
                (president_name or "TBD").strip(),
                (contact_email or "").strip(),
                (contact_email or "").strip(),
                (meeting_venue or "NIT Kurukshetra").strip(),
                clean_logo,
            ),
        )
        conn.commit()
    return True, f"Club '{clean_name}' added successfully!"


def delete_club(club_id):
    """Permanently remove a club and its memberships/announcements/meets (Admin action)."""
    with get_db() as conn:
        club = conn.execute("SELECT name FROM clubs WHERE id = ?", (club_id,)).fetchone()
        if not club:
            return False, "Club not found."
        conn.execute("DELETE FROM clubs WHERE id = ?", (club_id,))
        conn.commit()
    return True, f"Club '{club['name']}' removed successfully."


def get_club_by_id(club_id):
    """Fetch a single club by numeric ID, or None."""
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, slug, name, category, description, president_name,
                   president_email, contact_email, meeting_venue, logo_url
            FROM clubs
            WHERE id = ?
            """,
            (club_id,),
        ).fetchone()
    return dict(row) if row else None


def update_club(
    club_id,
    name,
    category="Technical Society",
    description="",
    contact_email="",
    meeting_venue="",
    logo_url=None,
):
    """Update an existing club's details (Admin action). Keeps existing logo if logo_url is None."""
    clean_name = (name or "").strip()
    if not clean_name:
        return False, "Club name is required."

    clean_category = (category or "Technical Society").strip()
    if clean_category not in ("Cultural Club", "Technical Society"):
        clean_category = "Technical Society"

    with get_db() as conn:
        existing = conn.execute("SELECT id FROM clubs WHERE id = ?", (club_id,)).fetchone()
        if not existing:
            return False, "Club not found."

        if logo_url is not None:
            conn.execute(
                """
                UPDATE clubs
                SET name = ?, category = ?, description = ?,
                    contact_email = ?, meeting_venue = ?, logo_url = ?
                WHERE id = ?
                """,
                (
                    clean_name,
                    clean_category,
                    (description or "").strip(),
                    (contact_email or "").strip(),
                    (meeting_venue or "").strip(),
                    logo_url,
                    club_id,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE clubs
                SET name = ?, category = ?, description = ?,
                    contact_email = ?, meeting_venue = ?
                WHERE id = ?
                """,
                (
                    clean_name,
                    clean_category,
                    (description or "").strip(),
                    (contact_email or "").strip(),
                    (meeting_venue or "").strip(),
                    club_id,
                ),
            )
        conn.commit()
    return True, f"Club '{clean_name}' updated successfully!"
