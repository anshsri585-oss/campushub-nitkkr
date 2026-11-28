"""Service layer for scraping, caching, and querying the 6 college notification categories."""

from datetime import datetime
import logging
import math
import re
import threading
import time

from .scraper import get_all_notices

logger = logging.getLogger(__name__)

CATEGORIES = {
    "academic": {
        "title": "Academic Notifications",
        "section": "Academic Notifications",
        "icon": "academic",
        "description": "General academic circulars, registrations, and official notices.",
    },
    "results": {
        "title": "Results",
        "section": "Results",
        "icon": "results",
        "description": "Semester examination results, merit lists, and grade updates.",
    },
    "exams": {
        "title": "Exam Notifications",
        "section": "Exam Notifications",
        "icon": "exams",
        "description": "Mid-semester, end-semester, and reappear exam announcements.",
    },
    "datesheets": {
        "title": "Exam Datesheets",
        "section": "Exam Datesheets",
        "icon": "datesheets",
        "description": "Official examination schedules for B.Tech, PG, and PhD courses.",
    },
    "timetable": {
        "title": "Academic Timetable",
        "section": "Academic Timetable",
        "icon": "timetable",
        "description": "Institute and department class schedules.",
    },
    "others": {
        "title": "Others",
        "section": "Others",
        "icon": "others",
        "description": "Attendance notices, academic calendar, scholarships, and other updates.",
    },
}

# Legacy category slugs mapped cleanly into the 6-category structure
LEGACY_CATEGORY_MAP = {
    "attendance": "others",
    "calendar": "others",
    "ordinances": "others",
}

CACHE_SECONDS = 300

_cached_notices = None
_cache_time = 0.0
_cache_lock = threading.Lock()
_preload_lock = threading.Lock()
_preload_done = threading.Event()
_preload_started = False


def get_categories():
    """Return the 6 supported notification categories."""
    return CATEGORIES


def parse_notice_date(notice):
    """Parse notice date strings (or WP upload URLs) into datetime for newest-first sorting."""
    date_text = str(notice.get("date", "")).strip()
    if date_text:
        for fmt in (
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%d.%m.%Y",
            "%d %B %Y",
            "%d %b %Y",
            "%Y-%m-%d",
        ):
            try:
                return datetime.strptime(date_text, fmt)
            except ValueError:
                continue

    pdf_url = str(notice.get("pdf", "") or "")
    wp_match = re.search(r"/wp-content/uploads/(20\d{2})/(0[1-9]|1[0-2])/", pdf_url)
    if wp_match:
        return datetime(int(wp_match.group(1)), int(wp_match.group(2)), 1)

    return datetime.min


def format_display_date(date_text):
    """Format genuine DD-MM-YYYY into friendly 'Nov 26, 2026' display text, or '' if absent."""
    raw = (date_text or "").strip()
    if not raw:
        return ""
    dt = parse_notice_date({"date": raw})
    if dt == datetime.min:
        return raw
    return dt.strftime("%b %d, %Y").replace(" 0", " ")


def _refresh_cache():
    """Refresh all six notification categories outside the request thread."""
    global _cached_notices, _cache_time
    try:
        previous = _cached_notices
        fresh_notices = get_all_notices(previous)
        with _cache_lock:
            if fresh_notices or previous is None:
                _cached_notices = fresh_notices
            _cache_time = time.monotonic()
        logger.info("All-section notice cache ready: %d notices", len(_cached_notices or []))
    except Exception:
        logger.exception("Background scraping failed; retaining cached notices")
        with _cache_lock:
            if _cached_notices is None:
                _cached_notices = []
            _cache_time = time.monotonic()
    finally:
        _preload_done.set()


def start_preload():
    """Start one background scrape of all categories on first visit."""
    global _preload_started
    with _preload_lock:
        if not _preload_started:
            _preload_started = True
            _preload_done.clear()
            threading.Thread(
                target=_refresh_cache,
                name="campus-hub-initial-scrape",
                daemon=True,
            ).start()


def get_cached_notices(wait_if_cold=True):
    """Serve warm notice data; trigger background refresh if stale."""
    start_preload()
    now = time.monotonic()

    with _cache_lock:
        cached = _cached_notices
        cache_is_fresh = cached is not None and (now - _cache_time < CACHE_SECONDS)

    if cache_is_fresh:
        return cached

    if cached is None:
        if not wait_if_cold:
            return []
        _preload_done.wait()
        with _cache_lock:
            return _cached_notices or []

    if _preload_done.is_set():
        with _preload_lock:
            if _preload_done.is_set():
                _preload_done.clear()
                threading.Thread(
                    target=_refresh_cache,
                    name="campus-hub-cache-refresh",
                    daemon=True,
                ).start()
    return cached


def _decorate_notice(notice):
    """Attach display-friendly date and icon tone metadata without mutating cache."""
    item = dict(notice)
    item["display_date"] = format_display_date(item.get("date", ""))
    cat = (item.get("category") or "").lower()
    if any(k in cat for k in ("calendar", "timetable", "time table", "other", "attendance", "ordinance")):
        item["icon_tone"] = "amber"
    else:
        item["icon_tone"] = "rose"
    return item


def get_notices_by_category(category_slug, query=""):
    """Return sorted notices for a specific category slug, optionally filtered by query."""
    selected = CATEGORIES.get(category_slug)
    if not selected:
        return None

    all_notices = get_cached_notices(wait_if_cold=True)
    notices = [
        notice
        for notice in all_notices
        if notice.get("section", "").strip() == selected["section"]
    ]
    notices.sort(key=parse_notice_date, reverse=True)

    if query:
        q = query.strip().lower()
        notices = [
            n for n in notices
            if q in (n.get("title") or "").lower()
            or q in (n.get("date") or "").lower()
            or q in (n.get("category") or "").lower()
        ]

    return [_decorate_notice(n) for n in notices]


def get_paginated_notices(category_slug, query="", page=1, per_page=6):
    """Return paginated notices and compact page-window numbers."""
    notices = get_notices_by_category(category_slug, query=query)
    if notices is None:
        return None

    total = len(notices)
    total_pages = max(1, math.ceil(total / per_page))
    current_page = max(1, min(page, total_pages))
    start = (current_page - 1) * per_page
    end = start + per_page
    page_items = notices[start:end]

    # Build a clean compact pagination window (e.g. [1, 2, 3])
    window_start = max(1, current_page - 1)
    window_end = min(total_pages, window_start + 2)
    window_start = max(1, window_end - 2)
    page_numbers = list(range(window_start, window_end + 1))

    return {
        "notices": page_items,
        "total": total,
        "page": current_page,
        "total_pages": total_pages,
        "page_numbers": page_numbers,
        "showing_start": start + 1 if total > 0 else 0,
        "showing_end": min(end, total),
    }


def get_latest_notices(limit=6, wait_if_cold=False):
    """Return the most recent notices across all categories for overview widgets."""
    all_notices = list(get_cached_notices(wait_if_cold=wait_if_cold))
    all_notices.sort(key=parse_notice_date, reverse=True)
    return [_decorate_notice(n) for n in all_notices[:limit]]
