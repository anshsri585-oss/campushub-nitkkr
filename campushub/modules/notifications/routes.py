"""Flask routes for the 6-category Notifications module."""

from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, jsonify, redirect, render_template, request, session, url_for

from . import service

IST_TZ = timezone(timedelta(hours=5, minutes=30))

notifications_bp = Blueprint(
    "notifications",
    __name__,
    url_prefix="/notifications",
    template_folder="templates",
)


def _render_category_page(category_slug):
    """Shared renderer for both /notifications/ and /notifications/<category>."""
    categories = service.get_categories()
    if category_slug in service.LEGACY_CATEGORY_MAP:
        mapped = service.LEGACY_CATEGORY_MAP[category_slug]
        return redirect(url_for("notifications.category", category=mapped, q=request.args.get("q") or None), code=301)

    if category_slug not in categories:
        abort(404)

    query = request.args.get("q", "").strip()
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1

    paged = service.get_paginated_notices(
        category_slug,
        query=query,
        page=page,
        per_page=6,
    )
    selected = categories[category_slug]

    return render_template(
        "notifications/category.html",
        notices=paged["notices"],
        total_notices=paged["total"],
        page=paged["page"],
        total_pages=paged["total_pages"],
        page_numbers=paged["page_numbers"],
        showing_start=paged["showing_start"],
        showing_end=paged["showing_end"],
        categories=categories,
        category_slug=category_slug,
        section_name=selected["title"],
        section_description=selected["description"],
        search_query=query,
        active_module="notifications",
        active_category=category_slug,
    )


@notifications_bp.route("/")
def index():
    """Default to Academic Notifications with all 6 category tabs visible."""
    return _render_category_page("academic")


@notifications_bp.route("/header/clear", methods=["POST"])
def clear_header_notifications():
    """Manually clear today's header notification bell alerts for the current user session."""
    today_str = datetime.now(IST_TZ).strftime("%Y-%m-%d")
    payload = request.get_json(silent=True) or {}
    incoming_uids = payload.get("uids") or []
    if not isinstance(incoming_uids, list):
        incoming_uids = []

    existing = session.get("cleared_header_notifs")
    if isinstance(existing, dict) and existing.get("date") == today_str:
        cleared_set = set(existing.get("uids") or [])
    else:
        cleared_set = set()

    for uid in incoming_uids:
        if isinstance(uid, str) and uid.strip():
            cleared_set.add(uid.strip())

    # Also support clearing all current items if no specific UIDs were provided
    if not incoming_uids:
        cleared_set.add("__all_until_new__")

    session["cleared_header_notifs"] = {
        "date": today_str,
        "uids": list(cleared_set),
    }
    session.modified = True
    return jsonify({"ok": True, "cleared": len(cleared_set)})


@notifications_bp.route("/<category>")
def category(category):
    """Display notices for one of the 6 categories."""
    return _render_category_page(category.strip().lower())
