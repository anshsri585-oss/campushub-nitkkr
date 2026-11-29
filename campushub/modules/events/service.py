"""Service layer for CampusHub Events module."""

import base64
from datetime import datetime
import math
from pathlib import Path
import re
import uuid

from flask import current_app
from werkzeug.utils import secure_filename

from campushub.core.db import get_db

EVENT_CATEGORIES = {
    "cultural": {
        "label": "Cultural Clubs",
        "icon": "cultural",
    },
    "technical": {
        "label": "Technical Societies",
        "icon": "technical",
    },
    "other": {
        "label": "Other Events",
        "icon": "other",
    },
}

# Starter placeholder events shown per category when no real events exist in SQLite yet
PLACEHOLDER_EVENTS = [
    {
        "id": 101,
        "title": "Open Mic Night",
        "category": "cultural",
        "event_date": "Dec 10, 2026",
        "event_time": "6:30 PM",
        "venue": "Seminar Hall",
        "description": "A stage for music, poetry and more.",
        "short_subtitle": "Music Club",
        "image_url": "",
        "thumb_theme": "culture",
        "registration_url": "https://forms.google.com",
        "organizer": "Music Club",
        "is_placeholder": True,
    },
    {
        "id": 102,
        "title": "Nritya – The Dance Showcase",
        "category": "cultural",
        "event_date": "Dec 14, 2026",
        "event_time": "5:30 PM",
        "venue": "OAT",
        "description": "An evening of dance, talent and culture.",
        "short_subtitle": "Dance Club",
        "image_url": "",
        "thumb_theme": "dance",
        "registration_url": "https://forms.google.com",
        "organizer": "Dance Club",
        "is_placeholder": True,
    },
    {
        "id": 103,
        "title": "Rangotsav '26",
        "category": "cultural",
        "event_date": "Dec 20, 2026",
        "event_time": "4:00 PM",
        "venue": "Main Ground",
        "description": "The annual cultural fest of NIT Kurukshetra.",
        "short_subtitle": "Cultural Committee",
        "image_url": "",
        "thumb_theme": "fest",
        "registration_url": "https://forms.google.com",
        "organizer": "Cultural Committee",
        "is_placeholder": True,
    },
    {
        "id": 201,
        "title": "TechFusion '26 Hackathon",
        "category": "technical",
        "event_date": "Dec 5, 2026",
        "event_time": "5:00 PM",
        "venue": "L Block, LH-1",
        "description": "24-hour coding sprint, product building, and live demo judging.",
        "short_subtitle": "Annual Tech Fest by Coding Club",
        "image_url": "",
        "thumb_theme": "tech",
        "registration_url": "https://forms.google.com",
        "organizer": "Technobyte",
        "is_placeholder": True,
    },
    {
        "id": 202,
        "title": "Autonomous Bot Workshop",
        "category": "technical",
        "event_date": "Dec 12, 2026",
        "event_time": "4:30 PM",
        "venue": "Robotics Lab",
        "description": "Hands-on microcontroller, sensors, and line-follower workshop.",
        "short_subtitle": "Embedded Systems & Robotics Club",
        "image_url": "",
        "thumb_theme": "tech",
        "registration_url": "https://forms.google.com",
        "organizer": "Robotics Club",
        "is_placeholder": True,
    },
    {
        "id": 203,
        "title": "Cloud & DevOps Bootcamp",
        "category": "technical",
        "event_date": "Dec 18, 2026",
        "event_time": "5:00 PM",
        "venue": "CCN Seminar Room",
        "description": "Deploy scalable full-stack apps with containers and CI/CD.",
        "short_subtitle": "Computer Engineering Society",
        "image_url": "",
        "thumb_theme": "tech",
        "registration_url": "https://forms.google.com",
        "organizer": "CES Society",
        "is_placeholder": True,
    },
    {
        "id": 301,
        "title": "Inter-Branch Cricket Tournament",
        "category": "other",
        "event_date": "Dec 8, 2026",
        "event_time": "3:30 PM",
        "venue": "NIT Sports Ground",
        "description": "League matches across all engineering branches at the main ground.",
        "short_subtitle": "Organized by Sports Club",
        "image_url": "",
        "thumb_theme": "sports",
        "registration_url": "https://forms.google.com",
        "organizer": "Sports Club",
        "is_placeholder": True,
    },
    {
        "id": 302,
        "title": "Alumni Career & Startup Fireside",
        "category": "other",
        "event_date": "Dec 16, 2026",
        "event_time": "5:00 PM",
        "venue": "Jubilee Hall",
        "description": "Interactive Q&A with NIT Kurukshetra alumni founders and engineers.",
        "short_subtitle": "Alumni Cell",
        "image_url": "",
        "thumb_theme": "other",
        "registration_url": "https://forms.google.com",
        "organizer": "Alumni Cell",
        "is_placeholder": True,
    },
]


def get_event_categories():
    """Return the supported event category tabs."""
    return EVENT_CATEGORIES


def _normalize_event_row(row):
    """Attach default display fields to a database event row."""
    item = dict(row)
    category = item.get("category") or "other"
    if category == "cultural":
        item["thumb_theme"] = "culture"
    elif category == "technical":
        item["thumb_theme"] = "tech"
    else:
        item["thumb_theme"] = "sports"
    item["short_subtitle"] = item.get("organizer") or "Campus Event"
    item["is_placeholder"] = False
    return item


def get_public_events(limit=None, category=None, query=""):
    """Return public campus events, optionally filtered by category and search query."""
    with get_db() as conn:
        if category and category in EVENT_CATEGORIES:
            rows = conn.execute(
                """
                SELECT id, title, category, event_date, event_time, venue,
                       description, image_url, registration_url, organizer, club_id, created_by
                FROM events
                WHERE is_exclusive = 0 AND category = ?
                ORDER BY id DESC
                """,
                (category,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, title, category, event_date, event_time, venue,
                       description, image_url, registration_url, organizer, club_id, created_by
                FROM events
                WHERE is_exclusive = 0
                ORDER BY id DESC
                """
            ).fetchall()

    events = sort_events_by_date([_normalize_event_row(row) for row in rows])

    if query:
        q = query.strip().lower()
        events = [
            ev for ev in events
            if q in ev["title"].lower()
            or q in ev["description"].lower()
            or q in ev["organizer"].lower()
            or q in (ev.get("venue") or "").lower()
        ]

    return events[:limit] if limit else events


def get_paginated_events(category="cultural", query="", page=1, per_page=6):
    """Return paginated events sorted by event date (soonest upcoming first) for the Events view."""
    all_events = sort_events_by_date(get_public_events(category=category, query=query))
    total = len(all_events)
    total_pages = max(1, math.ceil(total / per_page))
    current_page = max(1, min(page, total_pages))
    start = (current_page - 1) * per_page
    end = start + per_page

    return {
        "events": all_events[start:end],
        "total": total,
        "page": current_page,
        "total_pages": total_pages,
    }


def save_event_image(file_storage):
    """Validate and save an uploaded event image; return its static URL path or ''."""
    if not file_storage or not file_storage.filename:
        return ""

    filename = secure_filename(file_storage.filename)
    if "." not in filename:
        raise ValueError("Uploaded image must have a valid file extension.")

    ext = filename.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp", "gif"})
    if ext not in allowed:
        raise ValueError("Unsupported image format. Please upload PNG, JPG, WEBP, or GIF.")

    mime_map = {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
        "gif": "image/gif",
    }
    raw_bytes = file_storage.read()
    if not raw_bytes:
        raise ValueError("Uploaded image file is empty.")
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise ValueError("Image size must be 5 MB or less.")

    encoded = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:{mime_map.get(ext, 'image/jpeg')};base64,{encoded}"


def create_event(
    *,
    title,
    category,
    event_date,
    venue,
    description,
    organizer,
    registration_url="",
    event_time="",
    image_url="",
    club_id=None,
    is_exclusive=0,
    created_by="",
):
    """Insert a new event record into SQLite and return its ID."""
    if category not in EVENT_CATEGORIES:
        category = "other"
    event_date = format_event_date_for_storage(event_date)

    with get_db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO events (
                title, category, event_date, event_time, venue, description,
                image_url, registration_url, organizer, club_id, is_exclusive, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title,
                category,
                event_date,
                event_time,
                venue,
                description,
                image_url,
                registration_url,
                organizer,
                club_id,
                is_exclusive,
                created_by,
            ),
        )
        conn.commit()
        return cursor.lastrowid


def get_event_by_id(event_id):
    """Fetch a single event record by ID, or None."""
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, title, category, event_date, event_time, venue,
                   description, image_url, registration_url, organizer, club_id,
                   is_exclusive, created_by
            FROM events
            WHERE id = ?
            """,
            (event_id,),
        ).fetchone()
    return dict(row) if row else None


def update_event(
    event_id,
    *,
    title,
    category,
    event_date,
    event_time="",
    venue="",
    description="",
    registration_url="",
    image_url=None,
):
    """Update an existing event record. Keeps existing image_url when image_url is None."""
    if category not in EVENT_CATEGORIES:
        category = "other"
    event_date = format_event_date_for_storage(event_date)

    with get_db() as conn:
        if image_url is not None:
            conn.execute(
                """
                UPDATE events
                SET title = ?, category = ?, event_date = ?, event_time = ?,
                    venue = ?, description = ?, registration_url = ?, image_url = ?
                WHERE id = ?
                """,
                (title, category, event_date, event_time, venue, description, registration_url, image_url, event_id),
            )
        else:
            conn.execute(
                """
                UPDATE events
                SET title = ?, category = ?, event_date = ?, event_time = ?,
                    venue = ?, description = ?, registration_url = ?
                WHERE id = ?
                """,
                (title, category, event_date, event_time, venue, description, registration_url, event_id),
            )
        conn.commit()


def delete_event(event_id):
    """Delete a stored event by ID."""
    with get_db() as conn:
        conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
        conn.commit()


def get_all_db_events():
    """Return all uploaded events stored in the database (for Admin management)."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, title, category, event_date, event_time, venue,
                   organizer, is_exclusive, created_by
            FROM events
            ORDER BY id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def parse_event_date(event_date_str, reference_date=None):
    """Parse common event date strings (including DD/MM/YY and YYYY-MM-DD) into a date object."""
    raw = (event_date_str or "").strip()
    if not raw:
        return None

    today = reference_date or datetime.now().date()
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", raw, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned.replace(",", " ")).strip()

    for fmt in (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d.%m.%Y",
        "%d/%m/%y",
        "%d-%m-%y",
        "%d.%m.%y",
        "%b %d %Y",
        "%B %d %Y",
        "%d %b %Y",
        "%d %B %Y",
    ):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue

    for fmt in ("%b %d", "%B %d", "%d %b", "%d %B"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            return parsed.replace(year=today.year).date()
        except ValueError:
            continue

    return None


def format_event_date_for_storage(raw_date):
    """Format calendar picker YYYY-MM-DD cleanly as 'Nov 29, 2026', preserving custom strings."""
    text = (raw_date or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            dt = datetime.strptime(text, "%Y-%m-%d")
            return dt.strftime("%b %d, %Y").replace(" 0", " ")
        except ValueError:
            pass
    return text


def event_date_to_iso(raw_date):
    """Convert a stored event date string into YYYY-MM-DD for HTML <input type='date'>."""
    parsed = parse_event_date(raw_date)
    return parsed.strftime("%Y-%m-%d") if parsed else ""


def sort_events_by_date(events, reference_date=None):
    """Order upcoming events soonest-first by event_date, followed by past events newest-first."""
    today = reference_date or datetime.now().date()

    def _sort_key(ev):
        dt = parse_event_date(ev.get("event_date"), reference_date=today)
        if dt is None:
            return (2, 0, -(ev.get("id") or 0))
        if dt >= today:
            # Upcoming (including today): soonest date first
            return (0, (dt - today).days, -(ev.get("id") or 0))
        # Past events: most recent past date first
        return (1, (today - dt).days, -(ev.get("id") or 0))

    return sorted(events, key=_sort_key)


def _event_is_on_date(event_date_str, target_date):
    """Return True if an event_date string matches target_date."""
    parsed = parse_event_date(event_date_str, reference_date=target_date)
    return parsed == target_date if parsed is not None else False


def get_todays_events(reference_date=None):
    """Return all public events scheduled for today."""
    today = reference_date or datetime.now().date()
    return [
        ev for ev in get_public_events()
        if _event_is_on_date(ev.get("event_date"), today)
    ]


def get_eligible_clubs_for_posting(student_id, is_admin=False):
    """Return clubs the user is eligible to post events for (President, Lead, Admin, or permitted Secretary)."""
    with get_db() as conn:
        if is_admin:
            rows = conn.execute(
                "SELECT id, slug, name, category FROM clubs ORDER BY name ASC"
            ).fetchall()
            return [dict(r) for r in rows]

        if not student_id:
            return []

        rows = conn.execute(
            """
            SELECT c.id, c.slug, c.name, c.category, m.role
            FROM club_memberships m
            JOIN clubs c ON c.id = m.club_id
            WHERE m.student_id = ? AND m.verified = 1
              AND (
                    m.role IN ('president', 'admin', 'lead')
                    OR (m.role = 'secretary' AND m.can_post_events = 1)
              )
            ORDER BY CASE m.role WHEN 'president' THEN 1 ELSE 2 END, c.name ASC
            """,
            (student_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def can_post_events(student_id, is_admin):
    """Allow admins, club presidents, leads, or secretaries with can_post_events permission."""
    if is_admin:
        return True
    if not student_id:
        return False
    return bool(get_eligible_clubs_for_posting(student_id, is_admin=False))
