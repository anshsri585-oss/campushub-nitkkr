"""Flask routes for the Campus Map module."""

from flask import Blueprint, jsonify, render_template, request

from . import service

campus_map_bp = Blueprint(
    "campus_map",
    __name__,
    url_prefix="/campus-map",
    template_folder="templates",
)


@campus_map_bp.route("/")
def index():
    """Render the interactive campus map with pins, live location events, and directory cards."""
    selected_kind = request.args.get("kind", "all").strip().lower()
    locations = service.get_locations_with_events(selected_kind)
    return render_template(
        "campus_map/index.html",
        campus_activities=locations,
        selected_kind=selected_kind,
        kinds=service.get_location_kinds(),
        active_module="campus_map",
    )


@campus_map_bp.route("/api/locations")
def api_locations():
    """JSON endpoint returning campus locations (with matched events)."""
    kind = request.args.get("kind")
    return jsonify(service.get_locations_with_events(kind))
