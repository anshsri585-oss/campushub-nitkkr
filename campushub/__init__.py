"""CampusHub Flask Application Factory."""

from datetime import datetime, timedelta, timezone
import hashlib
import logging
from flask import Flask, redirect, session, url_for

from campushub.config import Config
from campushub.core.db import init_db
from campushub.modules.auth import auth_bp
from campushub.modules.auth import service as auth_service
from campushub.modules.campus_map import campus_map_bp
from campushub.modules.clubs import clubs_bp
from campushub.modules.clubs import service as clubs_service
from campushub.modules.dashboard import dashboard_bp
from campushub.modules.events import events_bp
from campushub.modules.events import service as events_service
from campushub.modules.notifications import notifications_bp
from campushub.modules.notifications import service as notifications_service


IST_TZ = timezone(timedelta(hours=5, minutes=30))


def _parse_sort_timestamp(value):
    """Convert a SQL/ISO timestamp string or datetime into a sortable float epoch."""
    if not value:
        return 0.0
    if isinstance(value, datetime):
        return value.timestamp()
    text = str(value).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
        "%d-%m-%Y",
    ):
        try:
            dt = datetime.strptime(text[:26], fmt)
            if fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
                return dt.replace(tzinfo=timezone.utc).astimezone(IST_TZ).timestamp()
            return dt.replace(tzinfo=IST_TZ).timestamp()
        except ValueError:
            continue
    return 0.0


def _build_header_notifications(student_id):
    """Build today's header notification dialog list (website notices today + club alerts today).

    Automatically resets daily at midnight IST, and hides alerts manually cleared by the user today.
    """
    now_ist = datetime.now(IST_TZ)
    today_date = now_ist.date()
    today_str = now_ist.strftime("%Y-%m-%d")

    cleared_state = session.get("cleared_header_notifs")
    if isinstance(cleared_state, dict) and cleared_state.get("date") == today_str:
        cleared_uids = set(cleared_state.get("uids") or [])
    else:
        cleared_uids = set()

    items = []

    # 1. Today's club notifications (announcements, new resources, and scheduled club meets)
    for upd in clubs_service.get_header_club_updates(student_id=student_id, limit=8, target_date=today_date):
        target_url = (
            url_for("clubs.dashboard", slug=upd["slug"], section=upd.get("url_section", "overview"))
            if upd["url_type"] == "club_dashboard"
            else url_for("clubs.detail", slug=upd["slug"])
        )
        items.append({
            "uid": upd["uid"],
            "kind": upd["kind"],
            "tone": upd["tone"],
            "title": upd["title"],
            "subtitle": upd["subtitle"],
            "href": target_url,
            "external": False,
            "is_urgent": bool(upd.get("is_urgent")),
            "_sort_ts": _parse_sort_timestamp(upd.get("created_at")),
        })

    # 2. Website notifications published/fetched today (genuine date == today IST)
    cached_notices = notifications_service.get_cached_notices(wait_if_cold=False)
    today_notices = []
    for raw_notice in cached_notices:
        raw_date = (raw_notice.get("date") or "").strip()
        if not raw_date:
            continue
        dt = notifications_service.parse_notice_date({"date": raw_date})
        if dt != datetime.min and dt.date() == today_date:
            today_notices.append(notifications_service._decorate_notice(raw_notice))

    for notice in today_notices[:6]:
        dest = notice.get("pdf") or notice.get("title") or ""
        digest = hashlib.md5(f"{today_str}:{dest}".encode("utf-8", errors="ignore")).hexdigest()[:12]
        items.append({
            "uid": f"notice:{digest}",
            "kind": "Official Notice",
            "tone": "amber",
            "title": notice.get("title", "Institute Notice"),
            "subtitle": f"{notice.get('category', 'Academic')} · {notice.get('display_date') or 'Today'}",
            "href": notice.get("pdf") or url_for("notifications.index"),
            "external": bool(notice.get("pdf")),
            "is_urgent": False,
            "_sort_ts": now_ist.timestamp(),
        })

    # Filter out alerts manually cleared by this user today
    if "__all_until_new__" not in cleared_uids:
        items = [it for it in items if it["uid"] not in cleared_uids]
    else:
        items = [it for it in items if it["uid"] not in cleared_uids]

    # Sort strictly: Urgent items first, then latest timestamp descending
    items.sort(key=lambda it: (0 if it["is_urgent"] else 1, -it["_sort_ts"]))
    return items[:8]


def create_app(config_class=Config):
    """Create and configure the modular CampusHub Flask application."""
    logging.basicConfig(level=logging.INFO)

    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config.from_object(config_class)

    # Ensure database schema exists regardless of how the app is launched
    init_db(app.config["DATABASE_PATH"], app.config.get("DATABASE_URL", ""))

    # Register all independent Blueprints
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(campus_map_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(clubs_bp)
    app.register_blueprint(auth_bp)

    # Backward-compatible redirects for legacy root category URLs (e.g. /academic -> /notifications/academic)
    for category_slug in notifications_service.get_categories():
        def _make_legacy_redirect(slug):
            def _legacy_view():
                return redirect(url_for("notifications.category", category=slug), code=301)
            return _legacy_view

        app.add_url_rule(
            f"/{category_slug}",
            endpoint=f"legacy_{category_slug}",
            view_func=_make_legacy_redirect(category_slug),
        )

    @app.context_processor
    def inject_portal_context():
        """Inject shared navigation, managed club, header alerts & auth state into templates."""
        student_id = session.get("student_id")
        student = auth_service.get_student_by_id(student_id)
        managed_clubs = clubs_service.get_managed_clubs_for_student(student_id) if student_id else []
        managed_club = managed_clubs[0] if managed_clubs else None
        return {
            "current_student": student,
            "is_admin": bool(session.get("admin_logged_in")),
            "president_club": managed_club,
            "managed_clubs": managed_clubs,
            "header_notifications": _build_header_notifications(student_id),
            "notice_categories": notifications_service.get_categories(),
            "active_module": None,
            "active_category": None,
        }

    return app
