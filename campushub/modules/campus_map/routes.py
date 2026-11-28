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
    """Render the interactive campus map with pins and location cards."""
    selected_kind = request.args.get("kind", "all").strip().lower()
    locations = service.get_locations(selected_kind)
    return render_template(
        "campus_map/index.html",
        campus_activities=locations,
        selected_kind=selected_kind,
        kinds=service.get_location_kinds(),
        active_module="campus_map",
    )


@campus_map_bp.route("/api/locations")
def api_locations():
    """JSON endpoint returning campus locations for client-side tools or other modules."""
    kind = request.args.get("kind")
    return jsonify(service.get_locations(kind))
