"""Flask routes for the Dashboard module."""

from flask import Blueprint, render_template, session

from campushub.modules.notifications import service as notifications_service

from . import service

dashboard_bp = Blueprint(
    "dashboard",
    __name__,
    template_folder="templates",
)


@dashboard_bp.route("/")
def index():
    """Render the public Landing Page for visitors, or the Dashboard once signed in."""
    if not session.get("student_id") and not session.get("admin_logged_in"):
        notifications_service.start_preload()
        return render_template("dashboard/landing.html")

    overview = service.get_dashboard_overview(
        student_id=session.get("student_id"),
        is_admin=bool(session.get("admin_logged_in")),
    )
    return render_template(
        "dashboard/index.html",
        **overview,
        active_module="dashboard",
    )
