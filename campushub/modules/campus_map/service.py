"""Data and query service for the Campus Map module."""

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
    },
    {
        "id": "oat",
        "name": "Open Air Theatre (OAT)",
        "x": 49.0,
        "y": 59.0,
        "status": "Event Venue",
        "title": "Cultural & fest venue",
        "description": "Main outdoor amphitheatre for Confluence, Techspardha, performances, and student gatherings.",
        "time": "Events as scheduled",
        "kind": "event",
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
    },
    {
        "id": "exam-hall",
        "name": "Examination Hall",
        "x": 63.5,
        "y": 64.0,
        "status": "Academic Venue",
        "title": "Institute examination centre",
        "description": "Dedicated venue for mid-semester and end-semester institute examinations.",
        "time": "Exam schedule hours",
        "kind": "academic",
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
    },
]


def get_locations(kind=None):
    """Return all campus locations, optionally filtered by kind."""
    if not kind or kind == "all":
        return list(CAMPUS_LOCATIONS)
    return [loc for loc in CAMPUS_LOCATIONS if loc["kind"] == kind]


def get_featured_locations(limit=4):
    """Return a subset of key campus locations for the Dashboard overview."""
    return list(CAMPUS_LOCATIONS[:limit])


def get_location_kinds():
    """Return unique location categories for map filters."""
    return ["all", "academic", "event", "sports", "facility"]
