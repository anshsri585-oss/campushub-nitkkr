"""Data and query service for the Campus Map module."""

from campushub.modules.events import service as events_service

CAMPUS_LOCATIONS = [
    {
        "id": "library",
        "name": "Central Library",
        "x": 43.5,
        "y": 34.0,
        "status": "Open",
        "title": "Study & reading area",
        "description": "Central academic library with reading halls, digital archives, and reference sections.",
        "time": "8:00 AM – 10:00 PM",
        "kind": "academic",
        "aliases": ["library", "central library"],
    },
    {
        "id": "computer-dept",
        "name": "Computer Engineering Dept.",
        "x": 53.0,
        "y": 34.0,
        "status": "Academic Block",
        "title": "Department & labs",
        "description": "Computer Engineering classrooms, faculty offices, and computing labs.",
        "time": "9:00 AM – 5:30 PM",
        "kind": "academic",
        "aliases": ["computer", "cse", "cs dept", "computer eng"],
    },
    {
        "id": "l-block",
        "name": "L Block",
        "x": 62.0,
        "y": 34.0,
        "status": "Lecture Complex",
        "title": "Lecture halls & classes",
        "description": "Primary lecture hall complex for undergraduate and postgraduate classes.",
        "time": "8:30 AM – 5:30 PM",
        "kind": "academic",
        "aliases": ["l block", "l-block", "lh-1", "lh-2", "lh-3", "lh-4"],
    },
    {
        "id": "ccn",
        "name": "CCN (Centre of Computing & Networking)",
        "x": 68.5,
        "y": 34.0,
        "status": "Computing Centre",
        "title": "Campus network & lab hub",
        "description": "Central computing facility, high-speed internet hub, and campus IT services.",
        "time": "9:00 AM – 8:00 PM",
        "kind": "academic",
        "aliases": ["ccn", "computing", "ccn lab", "ccn seminar"],
    },
    {
        "id": "mba",
        "name": "MBA Department",
        "x": 34.0,
        "y": 46.5,
        "status": "Academic Block",
        "title": "Department of Business Administration",
        "description": "MBA lecture rooms, seminar spaces, and management department offices.",
        "time": "9:00 AM – 5:30 PM",
        "kind": "academic",
        "aliases": ["mba", "business administration", "management"],
    },
    {
        "id": "applied",
        "name": "Applied Sciences Dept.",
        "x": 40.0,
        "y": 46.5,
        "status": "Academic Block",
        "title": "Physics, Chemistry & Mathematics",
        "description": "Applied sciences classrooms, laboratories, and first-year academic labs.",
        "time": "9:00 AM – 5:30 PM",
        "kind": "academic",
        "aliases": ["applied", "applied sciences", "physics", "chemistry"],
    },
    {
        "id": "civil",
        "name": "Civil Engineering Dept.",
        "x": 45.5,
        "y": 46.5,
        "status": "Academic Block",
        "title": "Civil engineering & labs",
        "description": "Civil Engineering lecture halls, structural & geotechnical labs, and faculty rooms.",
        "time": "9:00 AM – 5:30 PM",
        "kind": "academic",
        "aliases": ["civil", "civil eng", "civil dept"],
    },
    {
        "id": "mech",
        "name": "Mechanical Engineering Dept.",
        "x": 51.0,
        "y": 46.5,
        "status": "Academic Block",
        "title": "Mechanical & workshop block",
        "description": "Mechanical Engineering classrooms, CAD/CAM labs, and department offices.",
        "time": "9:00 AM – 5:30 PM",
        "kind": "academic",
        "aliases": ["mech", "mechanical", "mechanical eng"],
    },
    {
        "id": "elect",
        "name": "Electrical Engineering Dept.",
        "x": 56.5,
        "y": 46.5,
        "status": "Academic Block",
        "title": "Electrical & power systems block",
        "description": "Electrical Engineering classrooms, machines & power labs, and faculty wing.",
        "time": "9:00 AM – 5:30 PM",
        "kind": "academic",
        "aliases": ["elect", "electrical", "ee dept", "electrical eng"],
    },
    {
        "id": "lhc",
        "name": "Lecture Hall Complex (LHC)",
        "x": 39.5,
        "y": 55.5,
        "status": "Academic Block",
        "title": "Main lecture theatres",
        "description": "Large amphitheatre-style lecture halls for common courses, talks, and workshops.",
        "time": "8:30 AM – 6:30 PM",
        "kind": "academic",
        "aliases": ["lhc", "lecture hall complex", "lecture hall"],
    },
    {
        "id": "exam-hall",
        "name": "Examination Hall",
        "x": 62.0,
        "y": 64.0,
        "status": "Academic Venue",
        "title": "Institute examination centre",
        "description": "Dedicated venue for mid-semester and end-semester institute examinations.",
        "time": "Exam schedule hours",
        "kind": "academic",
        "aliases": ["exam hall", "examination hall"],
    },
    {
        "id": "oat",
        "name": "Open Air Theatre (OAT)",
        "x": 49.0,
        "y": 60.0,
        "status": "Event Venue",
        "title": "Cultural & fest venue",
        "description": "Main outdoor amphitheatre for Confluence, Techspardha, performances, and student gatherings.",
        "time": "Events as scheduled",
        "kind": "event",
        "aliases": ["oat", "open air theatre", "amphitheatre"],
    },
    {
        "id": "jubilee-hall",
        "name": "Jubilee Hall",
        "x": 35.5,
        "y": 34.0,
        "status": "Event Venue",
        "title": "Main campus auditorium",
        "description": "Primary indoor auditorium for cultural shows, orientations, talks, and institute ceremonies.",
        "time": "Events as scheduled",
        "kind": "event",
        "aliases": ["jubilee", "jubilee hall", "auditorium"],
    },
    {
        "id": "senate-hall",
        "name": "Senate Hall",
        "x": 68.0,
        "y": 64.0,
        "status": "Event Venue",
        "title": "Seminar & conference hall",
        "description": "Official hall for guest lectures, club seminars, symposiums, and formal meetings.",
        "time": "Events as scheduled",
        "kind": "event",
        "aliases": ["senate", "senate hall", "seminar hall"],
    },
    {
        "id": "sports-ground",
        "name": "NIT Sports Ground",
        "x": 87.0,
        "y": 48.0,
        "status": "Sports Complex",
        "title": "Athletics & outdoor sports",
        "description": "Main campus sports ground for cricket, football, athletics, and inter-NIT practice.",
        "time": "5:30 AM – 8:00 PM",
        "kind": "sports",
        "aliases": ["sports", "sports ground", "main ground", "ground", "stadium"],
    },
    {
        "id": "nit-market",
        "name": "NIT Market",
        "x": 82.0,
        "y": 63.0,
        "status": "Campus Hub",
        "title": "Shops, cafes & student hangout",
        "description": "Campus market area with food stalls, stationery shops, cafes, and student gathering spots.",
        "time": "8:00 AM – 10:00 PM",
        "kind": "facility",
        "aliases": ["nit market", "market", "campus market"],
    },
    {
        "id": "guest-house",
        "name": "NIT Guest House",
        "x": 80.0,
        "y": 20.0,
        "status": "Facility",
        "title": "Institute guest accommodation",
        "description": "Accommodation and hospitality facility for visiting faculty, speakers, and guests.",
        "time": "24/7 Reception",
        "kind": "facility",
        "aliases": ["guest house", "nit guest house"],
    },
]


def _event_matches_location(event, location):
    """Check if an event's venue string matches a campus map location."""
    venue = (event.get("venue") or "").strip().lower()
    if not venue:
        return False
    if location["name"].lower() in venue or venue in location["name"].lower():
        return True
    for alias in location.get("aliases", ()):
        if alias and alias.lower() in venue:
            return True
    return False


def get_locations(kind=None):
    """Return all campus locations, optionally filtered by kind."""
    if not kind or kind == "all":
        return [dict(loc) for loc in CAMPUS_LOCATIONS]
    return [dict(loc) for loc in CAMPUS_LOCATIONS if loc["kind"] == kind]


def get_locations_with_events(kind=None):
    """Return campus locations enriched with all uploaded events happening at each location."""
    locations = get_locations(kind)
    all_events = events_service.get_public_events()
    for loc in locations:
        matched = [
            {
                "id": ev["id"],
                "title": ev["title"],
                "category": ev.get("category") or "other",
                "event_date": ev.get("event_date") or "",
                "event_time": ev.get("event_time") or "",
                "venue": ev.get("venue") or loc["name"],
                "organizer": ev.get("organizer") or "Campus Event",
                "registration_url": ev.get("registration_url") or "",
            }
            for ev in all_events
            if _event_matches_location(ev, loc)
        ]
        loc["events"] = matched
        loc["event_count"] = len(matched)
    return locations


def get_featured_locations(limit=4):
    """Return a subset of key campus locations for the Dashboard overview."""
    return [dict(loc) for loc in CAMPUS_LOCATIONS[:limit]]


def get_location_kinds():
    """Return unique location categories for map filters."""
    return ["all", "academic", "event", "sports", "facility"]


def get_venue_choices():
    """Return ordered list of Campus Map location names eligible for event scheduling."""
    excluded = {"library", "guest-house"}
    return [loc["name"] for loc in CAMPUS_LOCATIONS if loc["id"] not in excluded]


def resolve_venue_from_form(venue_location, venue_details="", custom_venue=""):
    """Combine dropdown location + optional details (or custom Other Location) into a clean venue string."""
    selected = (venue_location or "").strip()
    details = (venue_details or "").strip()
    custom = (custom_venue or "").strip()

    if selected == "__other__":
        base = custom
    else:
        base = selected

    if not base:
        return ""
    return f"{base} – {details}" if details else base


def split_venue_for_form(venue_str):
    """Split a saved venue string back into (venue_location, venue_details, custom_venue) for edit forms."""
    raw = (venue_str or "").strip()
    if not raw:
        return "", "", ""

    choices = get_venue_choices()
    for choice in choices:
        if raw.lower() == choice.lower():
            return choice, "", ""
        for sep in (" – ", " - ", ", "):
            if raw.lower().startswith(choice.lower() + sep):
                return choice, raw[len(choice) + len(sep):].strip(), ""

    return "__other__", "", raw
