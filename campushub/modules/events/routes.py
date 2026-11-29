"""Flask routes for the Events module."""

from datetime import datetime

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from campushub.modules.campus_map import service as campus_map_service

from . import service

events_bp = Blueprint(
    "events",
    __name__,
    url_prefix="/events",
    template_folder="templates",
)


@events_bp.route("/")
def index():
    """Render the categorized, searchable, paginated Events directory."""
    categories = service.get_event_categories()
    selected_category = request.args.get("category", "cultural").strip().lower()
    if selected_category not in categories:
        selected_category = "cultural"

    query = request.args.get("q", "").strip()
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1

    paged = service.get_paginated_events(
        category=selected_category,
        query=query,
        page=page,
        per_page=6,
    )

    can_post = service.can_post_events(
        session.get("student_id"),
        bool(session.get("admin_logged_in")),
    )
    todays_events = service.get_todays_events()
    today_label = datetime.now().strftime("%b %d, %Y").replace(" 0", " ")

    return render_template(
        "events/index.html",
        events=paged["events"],
        todays_events=todays_events,
        today_label=today_label,
        page=paged["page"],
        total_pages=paged["total_pages"],
        total_events=paged["total"],
        categories=categories,
        selected_category=selected_category,
        search_query=query,
        can_post=can_post,
        active_module="events",
    )


@events_bp.route("/create", methods=["GET", "POST"])
def create():
    """Allow eligible club officers (President / permitted Secretary) and admins to post an event."""
    student_id = session.get("student_id")
    is_admin = bool(session.get("admin_logged_in"))

    eligible_clubs = service.get_eligible_clubs_for_posting(student_id, is_admin=is_admin)
    if not is_admin and not eligible_clubs:
        flash("Only Club Presidents, permitted Secretaries, or Admins can post an event.", "error")
        return redirect(url_for("events.index"))

    categories = service.get_event_categories()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "cultural").strip().lower()
        club_id_raw = request.form.get("club_id", "").strip()
        event_date = request.form.get("event_date", "").strip()
        event_time = request.form.get("event_time", "").strip()
        venue = campus_map_service.resolve_venue_from_form(
            request.form.get("venue_location"),
            request.form.get("venue_details"),
            request.form.get("custom_venue"),
        ) or request.form.get("venue", "").strip()
        description = request.form.get("description", "").strip()
        reg_mode = request.form.get("registration_mode", "link").strip().lower()
        registration_url = (
            "" if reg_mode == "none" else request.form.get("registration_url", "").strip()
        )

        # Resolve eligible club
        selected_club = None
        if club_id_raw.isdigit():
            cid = int(club_id_raw)
            selected_club = next((c for c in eligible_clubs if c["id"] == cid), None)

        if selected_club:
            club_id = selected_club["id"]
            organizer = selected_club["name"]
        elif is_admin and club_id_raw == "general":
            club_id = None
            organizer = request.form.get("custom_organizer", "").strip() or "Campus Administration"
        else:
            flash("Please select a valid club you are eligible to post for.", "error")
            return redirect(url_for("events.create"))

        if reg_mode == "link" and not registration_url:
            flash("Please enter a Google Form registration link or choose 'No Registration Link'.", "error")
            return redirect(url_for("events.create"))

        if not all([title, organizer, event_date, venue, description]):
            flash("Please fill in all required event details.", "error")
            return redirect(url_for("events.create"))

        image_file = request.files.get("image_file")
        image_url = ""
        if image_file and image_file.filename:
            try:
                image_url = service.save_event_image(image_file)
            except ValueError as err:
                flash(str(err), "error")
                return redirect(url_for("events.create"))

        service.create_event(
            title=title,
            category=category,
            event_date=event_date,
            event_time=event_time,
            venue=venue,
            description=description,
            image_url=image_url,
            registration_url=registration_url,
            organizer=organizer,
            club_id=club_id,
            created_by="admin" if is_admin else (student_id or ""),
        )

        flash("Event published successfully!", "success")
        return redirect(url_for("events.index", category=category))

    return render_template(
        "events/create.html",
        categories=categories,
        eligible_clubs=eligible_clubs,
        venue_choices=campus_map_service.get_venue_choices(),
        is_admin=is_admin,
        active_module="events",
    )


@events_bp.route("/<int:event_id>/delete", methods=["POST"])
def delete(event_id):
    """Allow admins to remove a posted event."""
    if not session.get("admin_logged_in"):
        flash("Only administrators can delete events.", "error")
        return redirect(url_for("events.index"))

    service.delete_event(event_id)
    flash("Event removed.", "success")
    return redirect(url_for("events.index"))
