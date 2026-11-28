"""Service layer for the Dashboard module.

Communicates with other modules strictly through their public service interfaces.
"""

from datetime import datetime, timedelta

from campushub.modules.campus_map import service as campus_map_service
from campushub.modules.clubs import service as clubs_service
from campushub.modules.events import service as events_service
from campushub.modules.notifications import service as notifications_service


def _count_latest_notifications(all_notices):
    """Count real latest notifications (within 30 days of recent notice dates)."""
    if not all_notices:
        return 0

    valid_dates = sorted(
        (
            dt
            for dt in (notifications_service.parse_notice_date(n) for n in all_notices)
            if dt != datetime.min
        ),
        reverse=True,
    )
    if not valid_dates:
        return len(all_notices)

    # Use the 3rd newest date as anchor so a single future-year typo on the website
    # cannot skew the recent-notifications window.
    anchor = valid_dates[min(2, len(valid_dates) - 1)]
    cutoff = anchor - timedelta(days=30)
    return sum(1 for dt in valid_dates if dt >= cutoff)


def get_dashboard_overview(student_id=None, is_admin=False):
    """Assemble overview metrics and cards for the main CampusHub dashboard."""
    notifications_service.start_preload()

    # Exact total events visible across all tabs in the Events section
    all_events = []
    for cat_slug in events_service.get_event_categories():
        all_events.extend(events_service.get_public_events(category=cat_slug))

    # Real latest official notifications count from the Notifications module
    cached_notices = notifications_service.get_cached_notices(wait_if_cold=False)
    latest_notices = notifications_service.get_latest_notices(limit=5, wait_if_cold=False)
    latest_notifications_count = _count_latest_notifications(cached_notices)
    categories = notifications_service.get_categories()

    # Real count of clubs the signed-in user is a member of (My Clubs tab)
    my_clubs = clubs_service.get_clubs_for_tab(
        tab="my",
        student_id=student_id,
        is_admin=is_admin,
    )

    return {
        "upcoming_events": all_events[:3],
        "upcoming_events_count": len(all_events),
        "latest_notices": latest_notices,
        "notifications_count": latest_notifications_count,
        "clubs_count": len(my_clubs),
        "featured_locations": campus_map_service.get_featured_locations(limit=4),
        "notice_categories": categories,
    }
