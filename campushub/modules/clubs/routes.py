"""Flask routes for the Clubs directory, public club profiles, RBAC dashboards, and Manage Club."""

import json

from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from campushub.modules.campus_map import service as campus_map_service
from campushub.modules.events import service as events_service
from . import service

clubs_bp = Blueprint(
    "clubs",
    __name__,
    url_prefix="/clubs",
    template_folder="templates",
)

DASHBOARD_SECTIONS = ("overview", "resources", "members", "about")
MANAGE_PANELS = ("members", "announcements", "events", "meetings")


def _get_club_and_perms(slug):
    """Fetch club and current user's granular permission flags."""
    club = service.get_club_by_slug(slug)
    if not club:
        abort(404)
    student_id = session.get("student_id")
    is_admin = bool(session.get("admin_logged_in"))
    perms = service.get_club_permissions(student_id, club["id"], is_admin=is_admin)
    return club, perms


@clubs_bp.route("/")
def index():
    """Render the 3-tab Student Clubs & Societies directory."""
    student_id = session.get("student_id")
    is_admin = bool(session.get("admin_logged_in"))

    default_tab = "my" if (student_id or is_admin) else "cultural"
    selected_tab = request.args.get("tab", default_tab).strip().lower()
    if selected_tab not in service.CLUB_TABS:
        selected_tab = default_tab

    query = request.args.get("q", "").strip()
    clubs = service.get_clubs_for_tab(
        tab=selected_tab,
        student_id=student_id,
        is_admin=is_admin,
        query=query,
    )

    return render_template(
        "clubs/index.html",
        clubs=clubs,
        tabs=service.CLUB_TABS,
        selected_tab=selected_tab,
        section_label=service.CLUB_TABS[selected_tab]["label"],
        search_query=query,
        active_module="clubs",
    )


@clubs_bp.route("/<slug>")
def detail(slug):
    """Render public club profile; automatically redirect verified club members to My Club dashboard."""
    club = service.get_club_by_slug(slug)
    if not club:
        abort(404)

    student_id = session.get("student_id")
    is_admin = bool(session.get("admin_logged_in"))

    # If the logged-in student is a registered member of this club, always open My Club interface
    if student_id and service.is_verified_member(student_id, club["id"], is_admin=False):
        return redirect(url_for("clubs.dashboard", slug=slug))

    section = request.args.get("section", "overview").strip().lower()
    if section not in ("overview", "about"):
        section = "overview"

    can_access_dashboard = service.is_verified_member(student_id, club["id"], is_admin=is_admin)

    data = service.get_club_dashboard_data(club)
    category_tab = "technical" if "technical" in (club.get("category") or "").lower() else "cultural"
    category_label = "Technical Societies" if category_tab == "technical" else "Cultural Clubs"

    return render_template(
        "clubs/detail.html",
        club=club,
        section=section,
        category_tab=category_tab,
        category_label=category_label,
        can_access_dashboard=can_access_dashboard,
        public_announcements=data["public_announcements"][:5],
        upcoming_events=data["upcoming_events"][:3],
        about=data["about"],
        active_module="clubs",
    )


@clubs_bp.route("/<slug>/dashboard")
def dashboard(slug):
    """Render the 4-tab private member-only club dashboard (enforces RBAC on backend)."""
    club, perms = _get_club_and_perms(slug)
    student_id = session.get("student_id")
    is_admin = bool(session.get("admin_logged_in"))

    if not service.is_verified_member(student_id, club["id"], is_admin=is_admin):
        flash("Access restricted: Only verified members of this club can open its private dashboard.", "error")
        return redirect(url_for("clubs.detail", slug=slug))

    section = request.args.get("section", "overview").strip().lower()
    if section not in DASHBOARD_SECTIONS:
        section = "overview"

    data = service.get_club_dashboard_data(club)

    return render_template(
        "clubs/dashboard.html",
        club=club,
        section=section,
        can_manage=perms["has_any_manage_access"],
        perms=perms,
        **data,
        active_module="clubs",
    )


@clubs_bp.route("/<slug>/meet.ics")
def download_meet_ics(slug):
    """Download an iCalendar (.ics) invite for the club's next scheduled meet."""
    club = service.get_club_by_slug(slug)
    if not club:
        abort(404)

    student_id = session.get("student_id")
    is_admin = bool(session.get("admin_logged_in"))
    if not service.is_verified_member(student_id, club["id"], is_admin=is_admin):
        abort(403)

    data = service.get_club_dashboard_data(club)
    meet = data["next_meeting"]
    if not meet:
        abort(404)

    summary = f"{club['name']} - {meet['title']}"
    location = meet.get("venue") or club.get("meeting_venue") or "NIT Kurukshetra"
    description = f"Scheduled: {meet['meeting_date']} at {meet['meeting_time']}. {meet.get('agenda', '')}"

    ics = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//CampusHub//NIT Kurukshetra//EN\r\n"
        "BEGIN:VEVENT\r\n"
        f"SUMMARY:{summary}\r\n"
        f"LOCATION:{location}\r\n"
        f"DESCRIPTION:{description}\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    return Response(
        ics,
        mimetype="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="{slug}-meet.ics"'},
    )


@clubs_bp.route("/<slug>/announcements", methods=["POST"])
def create_announcement(slug):
    """Allow authorized presidents, admins, or permitted secretaries to post announcements."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_announce_members"]:
        abort(403)

    title = request.form.get("title", "").strip()
    body = request.form.get("body", "").strip()
    is_urgent = request.form.get("is_urgent") == "on"
    audience = request.form.get("audience", "members").strip().lower()
    if audience == "public" and not perms["can_announce_public"]:
        audience = "members"

    if not title or not body:
        flash("Please provide both a title and message for the announcement.", "error")
        return redirect(url_for("clubs.dashboard", slug=slug, section="overview"))

    service.add_announcement(
        club["id"],
        title=title,
        body=body,
        is_urgent=is_urgent,
        audience=audience,
        created_by="Admin" if session.get("admin_logged_in") else (session.get("student_id") or ""),
    )
    label = "Public announcement" if audience == "public" else "Club member message"
    flash(f"{label} posted.", "success")
    return redirect(url_for("clubs.dashboard", slug=slug, section="overview"))


@clubs_bp.route("/<slug>/meetings", methods=["POST"])
def create_meeting(slug):
    """Allow presidents, admins, or permitted secretaries to schedule a club meeting."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_schedule_meet"]:
        abort(403)

    title = request.form.get("title", "").strip() or "Club Meet"
    meeting_date = request.form.get("meeting_date", "").strip()
    meeting_time = request.form.get("meeting_time", "").strip()
    venue = request.form.get("venue", "").strip()
    agenda = request.form.get("agenda", "").strip()

    if not all([meeting_date, meeting_time, venue]):
        flash("Please fill in meeting date, time, and venue.", "error")
        return redirect(url_for("clubs.dashboard", slug=slug, section="overview"))

    service.add_meeting(club["id"], title, meeting_date, meeting_time, venue, agenda)
    flash("Club Meet schedule updated.", "success")
    return redirect(url_for("clubs.dashboard", slug=slug, section="overview"))


@clubs_bp.route("/<slug>/resources", methods=["POST"])
def create_resource(slug):
    """Allow presidents or admins to add a shared resource link."""
    club, perms = _get_club_and_perms(slug)
    if not perms["is_president"]:
        abort(403)

    title = request.form.get("title", "").strip()
    category = request.form.get("category", "Guide").strip() or "Guide"
    description = request.form.get("description", "").strip()
    resource_url = request.form.get("resource_url", "").strip()

    if not title or not resource_url:
        flash("Please provide both a resource title and link.", "error")
        return redirect(url_for("clubs.dashboard", slug=slug, section="resources"))

    service.add_resource(
        club["id"],
        title=title,
        resource_url=resource_url,
        category=category,
        description=description,
        created_by="Admin" if session.get("admin_logged_in") else (session.get("student_id") or ""),
    )
    flash("Resource added for club members.", "success")
    return redirect(url_for("clubs.dashboard", slug=slug, section="resources"))


@clubs_bp.route("/<slug>/members", methods=["POST"])
def verify_member(slug):
    """Allow presidents or portal admins to add/verify a student member."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_manage_members"]:
        abort(403)

    member_identifier = (
        request.form.get("roll_number") or request.form.get("student_email") or ""
    ).strip()
    role = request.form.get("role", "member").strip().lower()
    if role not in ("member", "secretary"):
        role = "member"

    ok, message = service.add_verified_member(club["id"], member_identifier, role=role)
    flash(message, "success" if ok else "error")
    return redirect(url_for("clubs.dashboard", slug=slug, section="members"))


# ---------- Dedicated "Manage Club" Interface (President & Permitted Secretaries) ----------

def _allowed_panels(perms):
    """Return ordered list of Manage Club panels accessible to the current user."""
    panels = []
    if perms["can_manage_members"]:
        panels.append("members")
    if perms["can_announce_members"]:
        panels.append("announcements")
    if perms["can_post_events"]:
        panels.append("events")
    if perms["can_schedule_meet"]:
        panels.append("meetings")
    if perms["can_manage_members"]:
        panels.append("resources")
    return panels


@clubs_bp.route("/<slug>/manage")
def manage(slug):
    """Render the 2-pane Manage Club workspace for Presidents, Admins, and permitted Secretaries."""
    club, perms = _get_club_and_perms(slug)
    allowed = _allowed_panels(perms)
    if not allowed:
        flash("Access restricted: Only the Club President or an authorized Secretary can manage this club.", "error")
        return redirect(url_for("clubs.detail", slug=slug))

    panel = request.args.get("panel", allowed[0]).strip().lower()
    if panel not in allowed:
        panel = allowed[0]

    data = service.get_club_dashboard_data(club)
    club_events = service.get_club_public_events(club["id"], club["name"])
    event_categories = events_service.get_event_categories()

    editing_event = None
    edit_event_raw = request.args.get("edit_event", "").strip()
    if panel == "events" and edit_event_raw.isdigit():
        candidate = events_service.get_event_by_id(int(edit_event_raw))
        if candidate and (
            candidate.get("club_id") == club["id"]
            or (candidate.get("organizer") or "").lower() == club["name"].lower()
        ):
            editing_event = dict(candidate)
            editing_event["event_date_iso"] = events_service.event_date_to_iso(
                editing_event.get("event_date")
            )
            v_loc, v_det, v_cust = campus_map_service.split_venue_for_form(
                editing_event.get("venue")
            )
            editing_event["venue_location"] = v_loc
            editing_event["venue_details"] = v_det
            editing_event["custom_venue"] = v_cust

    student_id = session.get("student_id")
    is_admin = bool(session.get("admin_logged_in"))
    switchable_clubs = (
        service.get_all_clubs()
        if is_admin
        else service.get_managed_clubs_for_student(student_id)
    )

    return render_template(
        "clubs/manage.html",
        club=club,
        panel=panel,
        perms=perms,
        allowed_panels=allowed,
        switchable_clubs=switchable_clubs,
        club_events=club_events,
        editing_event=editing_event,
        event_categories=event_categories,
        venue_choices=campus_map_service.get_venue_choices(),
        **data,
        active_module="manage_club",
    )


@clubs_bp.route("/<slug>/update-info", methods=["POST"])
def update_club_info(slug):
    """Allow Club President or Admin to edit all club page text & office bearers (visible to everyone)."""
    club, perms = _get_club_and_perms(slug)
    if not (perms["is_president"] or perms["can_manage_members"]):
        abort(403)

    # Parse Club Office Bearers (President & Secretary) if submitted
    office_bearers_json = None
    if "president_name" in request.form or "secretary_name" in request.form:
        bearers = []
        p_name = request.form.get("president_name", "").strip()
        p_phone = request.form.get("president_phone", "").strip()
        p_email = request.form.get("president_email", "").strip()
        if p_name:
            bearers.append({"role": "President", "name": p_name, "phone": p_phone, "email": p_email})

        s_name = request.form.get("secretary_name", "").strip()
        s_phone = request.form.get("secretary_phone", "").strip()
        s_email = request.form.get("secretary_email", "").strip()
        if s_name:
            bearers.append({"role": "Secretary", "name": s_name, "phone": s_phone, "email": s_email})

        if bearers:
            office_bearers_json = json.dumps(bearers)

    # Parse Joint Secretaries from structured form rows (joint_name[]) OR fallback pipe-text
    joint_secretaries_json = None
    joint_names = request.form.getlist("joint_name[]")
    if joint_names:
        joint_phones = request.form.getlist("joint_phone[]")
        joint_emails = request.form.getlist("joint_email[]")
        joints = []
        for idx, raw_name in enumerate(joint_names):
            name = (raw_name or "").strip()
            if not name:
                continue
            phone = (joint_phones[idx] if idx < len(joint_phones) else "").strip()
            email = (joint_emails[idx] if idx < len(joint_emails) else "").strip()
            joints.append({"name": name, "phone": phone, "email": email})
        joint_secretaries_json = json.dumps(joints)
    elif "joint_secretaries_text" in request.form:
        joints = []
        for raw_line in request.form.get("joint_secretaries_text", "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.split("|")]
            name = parts[0] if len(parts) > 0 else ""
            phone = parts[1] if len(parts) > 1 else ""
            email = parts[2] if len(parts) > 2 else ""
            if name:
                joints.append({"name": name, "phone": phone, "email": email})
        joint_secretaries_json = json.dumps(joints)

    ok, msg = service.update_club_info(
        club["id"],
        description=request.form.get("description", ""),
        about_text=request.form.get("about_text"),
        focus_tags=request.form.get("focus_tags"),
        key_activities=request.form.get("key_activities"),
        contact_email=request.form.get("contact_email"),
        meeting_venue=request.form.get("meeting_venue"),
        office_bearers_json=office_bearers_json,
        joint_secretaries_json=joint_secretaries_json,
    )
    flash(msg, "success" if ok else "error")
    next_section = request.form.get("section", "overview").strip().lower()
    return redirect(url_for("clubs.dashboard", slug=slug, section=next_section))


@clubs_bp.route("/<slug>/manage/resources", methods=["POST"])
def manage_add_resource(slug):
    """Add a club resource from the Manage Club panel (reflects immediately on the club page)."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_manage_members"]:
        abort(403)

    title = request.form.get("title", "").strip()
    resource_url = request.form.get("resource_url", "").strip()
    category = request.form.get("category", "Guide").strip() or "Guide"
    description = request.form.get("description", "").strip()

    if not title or not resource_url:
        flash("Please provide both a resource title and a valid URL.", "error")
        return redirect(url_for("clubs.manage", slug=slug, panel="resources"))

    service.add_resource(
        club["id"],
        title=title,
        resource_url=resource_url,
        category=category,
        description=description,
        created_by=session.get("student_id") or "Admin",
    )
    flash("Club resource added!", "success")
    return redirect(url_for("clubs.manage", slug=slug, panel="resources"))


@clubs_bp.route("/<slug>/manage/resources/delete", methods=["POST"])
def manage_delete_resource(slug):
    """Delete a club resource from the Manage Club panel."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_manage_members"]:
        abort(403)

    try:
        resource_id = int(request.form.get("resource_id", ""))
    except ValueError:
        return redirect(url_for("clubs.manage", slug=slug, panel="resources"))

    service.delete_resource(club["id"], resource_id)
    flash("Resource removed.", "success")
    return redirect(url_for("clubs.manage", slug=slug, panel="resources"))


@clubs_bp.route("/<slug>/manage/members/add", methods=["POST"])
def manage_add_member(slug):
    """Add a student to the club by roll number or college email (President/Admin only)."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_manage_members"]:
        abort(403)

    identifier = request.form.get("identifier", "").strip()
    role = request.form.get("role", "member").strip().lower()
    if role not in ("member", "secretary"):
        role = "member"
    ok, msg = service.add_verified_member(club["id"], identifier, role=role)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("clubs.manage", slug=slug, panel="members"))


@clubs_bp.route("/<slug>/manage/members/role", methods=["POST"])
def manage_member_role(slug):
    """Change a member's role or remove them from the club (President/Admin only)."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_manage_members"]:
        abort(403)

    target_student = request.form.get("student_id", "").strip()
    action = request.form.get("action", "").strip().lower()

    if action == "remove":
        service.remove_member(club["id"], target_student)
        flash("Member removed from club.", "success")
    elif action in ("member", "secretary", "lead"):
        service.update_member_role(club["id"], target_student, action)
        flash(f"Updated member role to {action.title()}.", "success")

    return redirect(url_for("clubs.manage", slug=slug, panel="members"))


@clubs_bp.route("/<slug>/manage/members/permissions", methods=["POST"])
def manage_secretary_permissions(slug):
    """Grant or revoke the 3 Secretary permissions (President/Admin only)."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_manage_members"]:
        abort(403)

    target_student = request.form.get("student_id", "").strip()
    service.update_secretary_permissions(
        club["id"],
        target_student,
        can_schedule_meet=request.form.get("can_schedule_meet") == "on",
        can_post_events=request.form.get("can_post_events") == "on",
        can_announce_members=request.form.get("can_announce_members") == "on",
    )
    flash("Secretary permissions updated.", "success")
    return redirect(url_for("clubs.manage", slug=slug, panel="members"))


@clubs_bp.route("/<slug>/manage/announcements/create", methods=["POST"])
def manage_create_announcement(slug):
    """Post either a club-member-only message or a public announcement (President or permitted Secretary)."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_announce_members"]:
        abort(403)

    title = request.form.get("title", "").strip()
    body = request.form.get("body", "").strip()
    is_urgent = request.form.get("is_urgent") == "on"
    audience = request.form.get("audience", "members").strip().lower()
    if audience == "public" and not perms["can_announce_public"]:
        audience = "members"

    if not title or not body:
        flash("Please provide both title and message.", "error")
        return redirect(url_for("clubs.manage", slug=slug, panel="announcements"))

    created_by = "Admin" if session.get("admin_logged_in") else (session.get("student_id") or club["president_name"])
    service.add_announcement(
        club["id"],
        title,
        body,
        is_urgent=is_urgent,
        audience=audience,
        created_by=created_by,
    )
    if audience == "public":
        flash("Public announcement published for everyone!", "success")
    else:
        flash("Message published to club members only!", "success")
    return redirect(url_for("clubs.manage", slug=slug, panel="announcements"))


@clubs_bp.route("/<slug>/manage/announcements/delete", methods=["POST"])
def manage_delete_announcement(slug):
    club, perms = _get_club_and_perms(slug)
    if not perms["can_announce_members"]:
        abort(403)
    try:
        ann_id = int(request.form.get("announcement_id", ""))
        service.delete_announcement(club["id"], ann_id)
        flash("Announcement deleted.", "success")
    except ValueError:
        pass
    return redirect(url_for("clubs.manage", slug=slug, panel="announcements"))


@clubs_bp.route("/<slug>/manage/events/create", methods=["POST"])
def manage_create_event(slug):
    """Publish a new event for this club (President or permitted Secretary)."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_post_events"]:
        abort(403)

    title = request.form.get("title", "").strip()
    default_cat = "technical" if "technical" in club["category"].lower() else "cultural"
    category = request.form.get("category", default_cat).strip().lower()
    event_date = request.form.get("event_date", "").strip()
    event_time = request.form.get("event_time", "").strip()
    venue = campus_map_service.resolve_venue_from_form(
        request.form.get("venue_location"),
        request.form.get("venue_details"),
        request.form.get("custom_venue"),
    ) or request.form.get("venue", "").strip()
    description = request.form.get("description", "").strip()
    registration_url = request.form.get("registration_url", "").strip()

    if not all([title, event_date, venue, description]):
        flash("Please fill in title, date, venue, and description.", "error")
        return redirect(url_for("clubs.manage", slug=slug, panel="events"))

    image_file = request.files.get("image_file")
    image_url = ""
    if image_file and image_file.filename:
        try:
            image_url = events_service.save_event_image(image_file)
        except ValueError as err:
            flash(str(err), "error")
            return redirect(url_for("clubs.manage", slug=slug, panel="events"))

    events_service.create_event(
        title=title,
        category=category,
        event_date=event_date,
        event_time=event_time,
        venue=venue,
        description=description,
        image_url=image_url,
        registration_url=registration_url,
        organizer=club["name"],
        club_id=club["id"],
        created_by=session.get("student_id") or "admin",
    )
    flash(f"Event '{title}' published!", "success")
    return redirect(url_for("clubs.manage", slug=slug, panel="events"))


@clubs_bp.route("/<slug>/manage/events/<int:event_id>/edit", methods=["POST"])
def manage_edit_event(slug, event_id):
    """Allow the Club President, Admin, or permitted Secretary to edit a club event."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_post_events"]:
        abort(403)

    existing = events_service.get_event_by_id(event_id)
    if not existing or (
        existing.get("club_id") != club["id"]
        and (existing.get("organizer") or "").lower() != club["name"].lower()
    ):
        abort(404)

    title = request.form.get("title", "").strip()
    category = request.form.get("category", existing.get("category") or "other").strip().lower()
    event_date = request.form.get("event_date", "").strip()
    event_time = request.form.get("event_time", "").strip()
    venue = campus_map_service.resolve_venue_from_form(
        request.form.get("venue_location"),
        request.form.get("venue_details"),
        request.form.get("custom_venue"),
    ) or request.form.get("venue", "").strip()
    description = request.form.get("description", "").strip()
    registration_url = request.form.get("registration_url", "").strip()

    if not all([title, event_date, venue, description]):
        flash("Please fill in title, date, venue, and description.", "error")
        return redirect(url_for("clubs.manage", slug=slug, panel="events", edit_event=event_id))

    image_file = request.files.get("image_file")
    new_image_url = None
    if image_file and image_file.filename:
        try:
            new_image_url = events_service.save_event_image(image_file)
        except ValueError as err:
            flash(str(err), "error")
            return redirect(url_for("clubs.manage", slug=slug, panel="events", edit_event=event_id))
    elif request.form.get("remove_image") == "1":
        new_image_url = ""

    events_service.update_event(
        event_id,
        title=title,
        category=category,
        event_date=event_date,
        event_time=event_time,
        venue=venue,
        description=description,
        registration_url=registration_url,
        image_url=new_image_url,
    )
    flash(f"Event '{title}' updated!", "success")
    return redirect(url_for("clubs.manage", slug=slug, panel="events"))


@clubs_bp.route("/<slug>/manage/events/<int:event_id>/delete", methods=["POST"])
def manage_delete_event(slug, event_id):
    """Allow the Club President, Admin, or permitted Secretary to delete a club event."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_post_events"]:
        abort(403)

    existing = events_service.get_event_by_id(event_id)
    if not existing or (
        existing.get("club_id") != club["id"]
        and (existing.get("organizer") or "").lower() != club["name"].lower()
    ):
        abort(404)

    events_service.delete_event(event_id)
    flash(f"Event '{existing['title']}' deleted.", "success")
    return redirect(url_for("clubs.manage", slug=slug, panel="events"))


@clubs_bp.route("/<slug>/manage/meetings/create", methods=["POST"])
def manage_create_meeting(slug):
    """Schedule a new Club Meet (President or permitted Secretary)."""
    club, perms = _get_club_and_perms(slug)
    if not perms["can_schedule_meet"]:
        abort(403)

    title = request.form.get("title", "").strip() or "Club Meet"
    meeting_date = request.form.get("meeting_date", "").strip()
    meeting_time = request.form.get("meeting_time", "").strip()
    venue = request.form.get("venue", "").strip()
    agenda = request.form.get("agenda", "").strip()

    if not all([meeting_date, meeting_time, venue]):
        flash("Please fill in meeting date, time, and venue.", "error")
        return redirect(url_for("clubs.manage", slug=slug, panel="meetings"))

    service.add_meeting(club["id"], title, meeting_date, meeting_time, venue, agenda)
    flash("Club meeting scheduled!", "success")
    return redirect(url_for("clubs.manage", slug=slug, panel="meetings"))


@clubs_bp.route("/<slug>/manage/meetings/delete", methods=["POST"])
def manage_delete_meeting(slug):
    club, perms = _get_club_and_perms(slug)
    if not perms["can_schedule_meet"]:
        abort(403)
    try:
        mid = int(request.form.get("meeting_id", ""))
        service.delete_meeting(club["id"], mid)
        flash("Meeting removed.", "success")
    except ValueError:
        pass
    return redirect(url_for("clubs.manage", slug=slug, panel="meetings"))
