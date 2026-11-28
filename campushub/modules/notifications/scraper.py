
import re
import time
import threading
import requests

from bs4 import BeautifulSoup
from urllib.parse import urljoin, urldefrag
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/140.0.0.0 Safari/537.36"
    )
}

SECTIONS = {
    "Academic Notifications": "https://nitkkr.ac.in/academic-notifications/",
    "Results": "https://nitkkr.ac.in/resultnotifications/",
    "Exam Notifications": "https://nitkkr.ac.in/exam-notifications/",
    "Exam Datesheets": "https://nitkkr.ac.in/exam-date-sheet/",
    "Academic Timetable": "https://nitkkr.ac.in/institute-time-table/",
}

# Secondary official NIT Kurukshetra notice pages grouped into the "Others" category
OTHERS_SOURCES = {
    "Attendance Notices": "https://nitkkr.ac.in/attendance-notices/",
    "Academic Calendar": "https://nitkkr.ac.in/academic-calender/",
    "Scholarships": "https://nitkkr.ac.in/scholarship-notifications/",
}

ALL_SECTION_ORDER = [
    "Academic Notifications",
    "Results",
    "Exam Notifications",
    "Exam Datesheets",
    "Academic Timetable",
    "Others",
]



# Current end-semester PDFs linked from NITK's official Exam Date Sheet page.
# These are a safety net for themes where nested list anchors are not returned
# inside the normal content wrapper; newly published PDFs are still discovered
# dynamically from the page itself.
KNOWN_CURRENT_ENDSEM_PDFS = [
    (
        "Date Sheet of End Semester Exam Nov. Dec. 2026 PG and PhD Course All Semesters",
        "https://nitkkr.ac.in/wp-content/uploads/2026/11/Date-Sheet-of-End-Semester-Exam-Nov.-Dec.-2026-PG-and-PhD-Course-All-Semesters-1.pdf",
    ),
    (
        "Date Sheet of End Semester Exam Nov. Dec. 2026 All B.Tech. All Semesters",
        "https://nitkkr.ac.in/wp-content/uploads/2026/11/Date-Sheet-of-End-Semester-Exam-Nov.-Dec.-2026-All-B.Tech_.-All-Semesters-1.pdf",
    ),
    (
        "Date Sheet of End Semester Exam Nov. Dec. 2026 B. Arch. 1st, 3rd and 5th Semesters",
        "https://nitkkr.ac.in/wp-content/uploads/2026/11/Date-Sheet-of-End-Semester-Exam-Nov.-Dec.-2026-B.-Arch.-1st-Sem.-3rd-Sem.-and-5th-Sem.-1.pdf",
    ),
]

MAX_WORKERS = 4
POST_WORKERS = 4
TIMEOUT = (5, 15)
MAX_PAGES_PER_SECTION = 10
MAX_ARCHIVE_PAGES = 30
MAX_NOTICE_AGE_DAYS = 365
ACADEMIC_ARCHIVE_URL = "https://nitkkr.ac.in/notifications-archieved/"
DOCUMENT_EXTENSIONS = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".zip")

_thread_local = threading.local()

CONTENT_SELECTORS = [
    ".entry-content",
    ".wp-block-post-content",
    ".elementor-widget-theme-post-content",
    "article .post-content",
    "article .page-content",
    ".content-area article",
    "article",
    "main",
]

REMOVE_SELECTORS = [
    "header",
    "footer",
    "nav",
    "aside",
    ".sidebar",
    "#sidebar",
    ".elementor-location-header",
    ".elementor-location-footer",
    ".elementor-widget-sidebar",
    ".breadcrumb",
    ".breadcrumbs",
    ".pagination",
    ".share-buttons",
    ".menu-item",
    ".sub-menu",
    ".nav-item",
]


def get_session():
    """Create one reusable HTTP session per worker thread."""
    if not hasattr(_thread_local, "session"):
        session = requests.Session()
        session.headers.update(HEADERS)
        _thread_local.session = session

    return _thread_local.session


def clean_text(text):
    text = (text or "").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def fetch_page(url):
    response = get_session().get(url, timeout=TIMEOUT)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def get_content_area(soup):
    """Find a likely main-content container."""
    for selector in CONTENT_SELECTORS:
        for element in soup.select(selector):
            if element.find("a", href=True):
                return element

    return None


def remove_irrelevant_elements(container):
    for element in container.select(", ".join(REMOVE_SELECTORS)):
        element.decompose()

    return container


def normalize_url(url, base_url):
    absolute_url = urljoin(base_url, url.strip())
    absolute_url, _ = urldefrag(absolute_url)
    return absolute_url


def is_document_url(url):
    """Recognize direct files and common WordPress attachment/download URLs."""
    from urllib.parse import urlparse, unquote, parse_qs

    parsed = urlparse(url)
    path = unquote(parsed.path).lower()
    query = {key.lower(): values for key, values in parse_qs(parsed.query).items()}

    if any(path.endswith(ext) for ext in DOCUMENT_EXTENSIONS):
        return True

    # Some WordPress plugins serve files through a download endpoint or
    # attachment query rather than exposing the file extension in the path.
    for key in ("file", "download", "attachment", "media", "document"):
        for value in query.get(key, []):
            value = unquote(value).lower()
            if any(value.split("?", 1)[0].endswith(ext) for ext in DOCUMENT_EXTENSIONS):
                return True

    return False


def is_same_section_page(candidate, base_url):
    """Allow only same-site archive/pagination pages for a section crawl."""
    from urllib.parse import urlparse

    candidate_parts = urlparse(candidate)
    base_parts = urlparse(base_url)
    return (
        candidate_parts.scheme in ("http", "https")
        and candidate_parts.netloc == base_parts.netloc
        and not is_document_url(candidate)
    )


def find_more_section_pages(soup, content, current_url, base_url):
    """Find WordPress pagination and explicit archive links."""
    candidates = []
    selectors = (
        "a[rel~='next']",
        ".nav-links a",
        ".pagination a",
        ".page-numbers",
        "a.next",
        "a.next-page",
    )
    for selector in selectors:
        candidates.extend(soup.select(selector))
        candidates.extend(content.select(selector))

    for link in content.find_all("a", href=True):
        label = clean_text(link.get_text(" ", strip=True)).lower()
        if any(word in label for word in ("archive", "older", "previous", "browse")):
            candidates.append(link)

    pages = []
    for link in candidates:
        href = link.get("href", "").strip()
        if not href:
            continue
        target = normalize_url(href, current_url)
        if target == current_url or not is_same_section_page(target, base_url):
            continue
        pages.append(target)
    return pages

def extract_date(text):
    """Convert recognized dates into DD-MM-YYYY."""
    text = clean_text(text)

    if not text:
        return ""

    patterns = [
        (
            r"\b\d{1,2}[-/]\d{1,2}[-/]\d{4}\b",
            ("%d-%m-%Y", "%d/%m/%Y"),
        ),
        (
            r"\b\d{1,2}\.\d{1,2}\.\d{4}\b",
            ("%d.%m.%Y",),
        ),
        (
            r"\b\d{4}-\d{2}-\d{2}\b",
            ("%Y-%m-%d",),
        ),
        (
            r"\b\d{1,2}\s+"
            r"(?:January|February|March|April|May|June|July|"
            r"August|September|October|November|December|"
            r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
            r",?\s+\d{4}\b",
            ("%d %B %Y", "%d %b %Y"),
        ),
        (
            r"\b(?:January|February|March|April|May|June|July|"
            r"August|September|October|November|December|"
            r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
            r"\s+\d{1,2},?\s+\d{4}\b",
            ("%B %d %Y", "%b %d %Y"),
        ),
    ]

    for pattern, formats in patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            value = match.group(0).replace(",", "")

            for fmt in formats:
                try:
                    return datetime.strptime(
                        value, fmt
                    ).strftime("%d-%m-%Y")
                except ValueError:
                    continue

    return ""


def get_nearby_notice_text(link):
    """
    Look for a date near the PDF link, prioritizing list items
    and table rows over larger page containers.
    """
    for parent in link.parents:
        if parent.name in ("li", "tr"):
            text = clean_text(parent.get_text(" ", strip=True))
            if text and len(text) < 1500:
                return text

        classes = " ".join(parent.get("class", [])).lower()

        if any(
            word in classes
            for word in (
                "notice",
                "announcement",
                "document",
                "list-item",
            )
        ):
            text = clean_text(parent.get_text(" ", strip=True))
            if text and len(text) < 1500:
                return text

        if parent.name in ("body", "html"):
            break

    return clean_text(link.get_text(" ", strip=True))


def classify_notice(title, section):
    if section == "Results":
        return "Results"

    if section in ("Exam Notifications", "Exam Datesheets"):
        return "Examination"

    if section == "Academic Timetable":
        return "Academic Timetable"

    if section == "Others":
        lower = (title or "").lower()
        if "attendance" in lower:
            return "Attendance"
        if "calendar" in lower or "holiday" in lower:
            return "Academic Calendar"
        if "scholar" in lower or "award" in lower:
            return "Scholarships"
        return "Others"

    return "Academic"


def resolve_notice_section(title, document_url="", source_section="Others"):
    """Route a notice into its most relevant category based on title & filename keywords.

    Relevant notices are placed into one of the 5 core categories:
    Exam Datesheets, Results, Academic Timetable, Exam Notifications, Academic Notifications.
    Everything else is routed into Others.
    """
    filename = (document_url or "").rsplit("/", 1)[-1]
    text = clean_text(f"{title or ''} {filename}").lower()

    # 1. Explicit Others-only topics (attendance, academic calendar, ordinances, hostel/general)
    if any(
        kw in text
        for kw in (
            "attendance",
            "academic calendar",
            "academic calender",
            "holiday list",
            "list of holidays",
            "ordinance",
            "hostel",
            "mess ",
            "recruitment",
            "walk-in",
            "walk in",
            "tender",
            "quotation",
            "sports",
        )
    ):
        return "Others"

    # 2. Exam Datesheets (check before general Exam Notifications)
    if any(
        kw in text
        for kw in (
            "date sheet",
            "datesheet",
            "date-sheet",
            "exam schedule",
            "examination schedule",
            "schedule of end sem",
            "schedule of mid sem",
            "reappear schedule",
            "schedule of examination",
        )
    ):
        return "Exam Datesheets"

    # 3. Results
    if any(
        kw in text
        for kw in (
            "result",
            "re-evaluation",
            "reevaluation",
            "re evaluation",
            "merit list",
            "dmc",
            "grade card",
            "sgpa",
            "cgpa",
            "topper",
            "medal",
            "provisional list",
            "pass list",
        )
    ):
        return "Results"

    # 4. Academic Timetable
    if any(
        kw in text
        for kw in (
            "time table",
            "timetable",
            "time-table",
            "class schedule",
            "room allotment",
            "slot allotment",
        )
    ):
        return "Academic Timetable"

    # 5. Exam Notifications
    if any(
        kw in text
        for kw in (
            "exam",
            "examination",
            "reappear",
            "re-appear",
            "mid sem",
            "mid-sem",
            "end sem",
            "end-sem",
            "seating plan",
            "admit card",
            "hall ticket",
            "ufm",
            "scrutiny",
            "cut list",
            "cut-list",
            "supplementary",
            "internal assessment",
            "sessional",
            "viva",
        )
    ):
        return "Exam Notifications"

    # Preserve specialized single-purpose NITK pages when no stronger category matched
    if source_section in ("Results", "Exam Datesheets", "Academic Timetable"):
        return source_section

    # 6. Academic Notifications
    if any(
        kw in text
        for kw in (
            "academic",
            "registration",
            "course",
            "semester",
            "branch change",
            "scholarship",
            "fee",
            "detained",
            "convocation",
            "syllabus",
            "curriculum",
            "orientation",
            "roll list",
            "admission",
            "phd",
            "ph.d",
            "m.tech",
            "b.tech",
            "mba",
            "mca",
            "b.arch",
            "minor degree",
            "honours",
            "internship",
            "thesis",
            "dissertation",
            "credit",
        )
    ):
        return "Academic Notifications"

    return "Others"


def _extract_notice_datetime(notice):
    """Best-effort datetime extraction from notice date text or WordPress upload URL."""
    date_text = (notice.get("date") or "").strip()
    if date_text:
        for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
            try:
                return datetime.strptime(date_text, fmt)
            except ValueError:
                continue

    # Infer year/month from WordPress upload path like /wp-content/uploads/2026/09/...
    pdf_url = notice.get("pdf") or ""
    wp_match = re.search(r"/wp-content/uploads/(20\d{2})/(0[1-9]|1[0-2])/", pdf_url)
    if wp_match:
        return datetime(int(wp_match.group(1)), int(wp_match.group(2)), 1)

    return None


def is_within_past_year(notice, reference_now=None):
    """Return True if the notice falls within the past 1 year (365 days)."""
    now = reference_now or datetime.now()
    cutoff = now - timedelta(days=MAX_NOTICE_AGE_DAYS)
    dt = _extract_notice_datetime(notice)
    if dt is not None:
        return dt >= cutoff

    # If no exact date or WP upload path is present, check explicit 4-digit years in the title
    title = notice.get("title") or ""
    years = [int(y) for y in re.findall(r"\b(20\d{2})\b", title)]
    if years:
        return max(years) >= cutoff.year

    # Undated current-page notice with no old year marker -> keep
    return True


def _academic_list_items(content):
    """Return individual notice rows, excluding nested attachment rows."""
    items = content.find_all("li")
    if items:
        # One top-level list item is one notice. Nested items are usually
        # supplementary forms/attachments belonging to that same notice.
        return [
            item for item in items
            if not any(parent.name == "li" for parent in item.parents)
        ]
    return content.find_all(["p", "tr"])


def scrape_academic_page(url, include_archive=False):
    """Collect notices only from NITK's Academic Notices page/archive."""
    soup = fetch_page(url)
    content = get_content_area(soup)
    if content is None:
        raise RuntimeError(f"Could not locate academic notice content: {url}")
    remove_irrelevant_elements(content)

    notices = []
    seen = set()
    for item in _academic_list_items(content):
        item_text = clean_text(item.get_text(" ", strip=True))
        if len(item_text) < 4:
            continue

        links = item.find_all("a", href=True)
        if not links:
            continue

        # Prefer the actual notice/document link over a Google Form or other
        # supplementary link nested in the same notice row.
        chosen = None
        for link in links:
            target = normalize_url(link["href"], url)
            label = clean_text(link.get_text(" ", strip=True))
            host = target.lower()
            if any(domain in host for domain in ("forms.gle", "docs.google.com/forms")):
                continue
            if label and len(label) >= 3:
                chosen = link
                break
        if chosen is None:
            chosen = links[0]

        target = normalize_url(chosen["href"], url)
        if target in seen:
            continue

        title = clean_text(chosen.get_text(" ", strip=True))
        if not title or len(title) < 3:
            # Remove link labels and dates from the row text only as a fallback.
            title = item_text
        if len(title) > 500:
            title = title[:497].rstrip() + "..."

        row_date = extract_date(item_text)
        if is_document_url(target):
            destinations = [(target, title, row_date)]
        else:
            # Academic listings can link to a post whose actual PDF is nested
            # inside the post body. Collect every attachment, not just the post.
            attachments, post_title, post_date = _post_notice_documents(target)
            effective_title = post_title or title
            effective_date = post_date or row_date
            destinations = [
                (item["url"], effective_title, item["date"] or effective_date)
                for item in attachments
            ] or [(target, effective_title, effective_date)]

        for destination, destination_title, destination_date in destinations:
            if destination in seen:
                continue
            notices.append({
                "title": destination_title,
                "section": "Academic Notifications",
                "category": "Academic",
                "pdf": destination,
                "date": destination_date,
            })
            seen.add(destination)

    print(f"[ACADEMIC SOURCE] {url}: {len(notices)} notices")
    return notices


def scrape_academic_notices():
    """Scrape the active Academic Notifications page (skipping old multi-year archive)."""
    sources = [SECTIONS["Academic Notifications"]]
    collected = []
    seen = set()
    for source_url in sources:
        try:
            for notice in scrape_academic_page(source_url):
                key = notice.get("pdf")
                if key and key not in seen:
                    seen.add(key)
                    collected.append(notice)
        except Exception as error:
            print(f"[ACADEMIC SOURCE ERROR] {source_url}: {error}")
    if not collected:
        raise RuntimeError("No notices were collected from the official Academic Notices sources.")
    print(f"[ACADEMIC DONE] {len(collected)} unique academic notices")
    return collected


def scrape_section(section_name, url):
    """Scrape a subsection listing, its paginated archives, and each notice post."""
    start = time.perf_counter()
    print(f"[START] {section_name}: {url}")
    pending_pages = [url]
    visited_pages = set()
    seen_documents = set()
    seen_posts = set()
    notices = []

    def add_document(title, document_url, date_text):
        if document_url in seen_documents:
            return
        seen_documents.add(document_url)
        notices.append(_notice_from_document(
            section_name, title, document_url, date_text
        ))

    while pending_pages and len(visited_pages) < MAX_PAGES_PER_SECTION:
        page_url = pending_pages.pop(0)
        if page_url in visited_pages:
            continue
        visited_pages.add(page_url)
        try:
            soup = fetch_page(page_url)
        except Exception as error:
            print(f"[PAGE ERROR] {section_name}: {page_url}: {error}")
            continue

        content = get_content_area(soup)
        if content is None:
            print(f"[WARNING] No content area on {page_url}")
            continue

        # Discover pagination and notice post links before cleaning the content.
        for next_page in find_more_section_pages(soup, content, page_url, url):
            if next_page not in visited_pages and next_page not in pending_pages:
                pending_pages.append(next_page)

        post_cards = _section_post_cards(soup, content, page_url)

        # Remove header, footer, navbar, and sidebar menus before collecting document links
        # so global site-menu PDFs (e.g. Health Center, ESS login) never leak into notices.
        remove_irrelevant_elements(soup)
        page_links = soup.find_all("a", href=True)
        for link in page_links:
            target = normalize_url(link["href"], page_url)
            if not is_document_url(target):
                continue
            title = clean_text(link.get_text(" ", strip=True))
            nearby = get_nearby_notice_text(link)
            if not title or len(title) < 3:
                title = nearby[:300]
            add_document(title, target, extract_date(nearby))

        # Fetch notice-post pages concurrently. Each worker has its own reusable
        # requests.Session via get_session(), while executor.map preserves the
        # original post order in the returned results.
        unique_posts = []
        for post in post_cards:
            post_url = post["url"]
            if post_url in seen_posts:
                continue
            seen_posts.add(post_url)
            unique_posts.append(post)

        if unique_posts:
            with ThreadPoolExecutor(max_workers=POST_WORKERS) as post_executor:
                post_results = post_executor.map(
                    _post_notice_documents,
                    (post["url"] for post in unique_posts),
                )

                for post, result in zip(unique_posts, post_results):
                    post_url = post["url"]
                    attachments, page_title, page_date = result
                    post_title = page_title or post["title"]
                    post_date = page_date or post["date"]
                    if attachments:
                        for attachment in attachments:
                            add_document(
                                post_title or attachment["label"],
                                attachment["url"],
                                attachment["date"] or post_date,
                            )
                        print(
                            f"[NOTICE POST] {section_name}: {post_title} "
                            f"({len(attachments)} attachment(s))"
                        )
                    else:
                        # Retain a notice with its official post URL if it has no file.
                        add_document(post_title, post_url, post_date)

    # Safety-net for the three currently published end-semester sheets.
    # Deduplication means these do not create duplicates if dynamic discovery
    # already found them.
    if section_name == "Exam Datesheets":
        for title, document_url in KNOWN_CURRENT_ENDSEM_PDFS:
            add_document(title, document_url, "16-11-2026")

    elapsed = time.perf_counter() - start
    if not notices:
        raise RuntimeError(
            f"No notices found for {section_name} after checking "
            f"{len(visited_pages)} listing page(s)."
        )
    print(
        f"[DONE] {section_name}: {len(notices)} notices, "
        f"{len(seen_posts)} individual posts, {len(visited_pages)} listing page(s) "
        f"in {elapsed:.2f}s"
    )
    if pending_pages:
        print(
            f"[WARNING] {section_name}: stopped at MAX_PAGES_PER_SECTION="
            f"{MAX_PAGES_PER_SECTION}; {len(pending_pages)} page(s) remain."
        )
    return notices


def classify_archive_item(title, archive_kind):
    """Map homepage/archive posts into the Campus Hub's eight sections."""
    value = clean_text(title).lower()
    if any(word in value for word in ("result", "merit list", "cut list", "shortlisted", "selected candidates")):
        return "Results"
    if any(word in value for word in ("datesheet", "date sheet", "date-sheet", "examination schedule", "exam schedule")):
        return "Exam Datesheets"
    if any(word in value for word in ("exam", "examination", "reappear", "mid semester", "end semester", "semester", "internal assessment")):
        return "Exam Notifications"
    if "attendance" in value:
        return "Attendance Notices"
    if "calendar" in value or "holiday list" in value:
        return "Academic Calendar"
    if "ordinance" in value or "ordinances" in value:
        return "Ordinances"
    if "time table" in value or "timetable" in value or "time-table" in value:
        return "Academic Time Table"
    # The announcements archive is primarily academic-facing. The notifications
    # archive contains institute-wide notices; keep unmatched items under Academic.
    return "Academic Notices"


def _archive_post_cards(soup):
    """Extract WordPress post cards without depending on one theme's markup."""
    cards = soup.select("article, .type-post, .post, .elementor-post")
    output = []
    seen = set()
    for card in cards:
        heading_link = card.select_one(
            ".entry-title a[href], h1 a[href], h2 a[href], h3 a[href], .elementor-post__title a[href]"
        )
        if heading_link is None:
            # Fallback: first same-site permalink that is not an attachment.
            for candidate in card.find_all("a", href=True):
                href = normalize_url(candidate["href"], "https://nitkkr.ac.in/")
                if "nitkkr.ac.in" in href and not is_document_url(href):
                    heading_link = candidate
                    break
        if heading_link is None:
            continue
        post_url = normalize_url(heading_link.get("href", ""), "https://nitkkr.ac.in/")
        title = clean_text(heading_link.get_text(" ", strip=True))
        if not title or len(title) < 3 or post_url in seen:
            continue
        seen.add(post_url)
        card_text = clean_text(card.get_text(" ", strip=True))
        date_text = extract_date(card_text)
        output.append({"title": title, "url": post_url, "date": date_text})
    return output


def _post_notice_documents(post_url):
    """Return every document attachment found inside an individual notice post."""
    lower_url = (post_url or "").strip().lower()
    if not lower_url.startswith(("http://", "https://")) or "nitkkr.ac.in" not in lower_url:
        return [], "", ""
    try:
        soup = fetch_page(post_url)
        content = soup.select_one(
            ".entry-content, .wp-block-post-content, "
            ".elementor-widget-theme-post-content, article"
        ) or soup
        remove_irrelevant_elements(content)
        heading = soup.select_one("h1.entry-title, .entry-title, article h1, main h1")
        post_title = clean_text(heading.get_text(" ", strip=True)) if heading else ""
        post_text = clean_text(content.get_text(" ", strip=True))
        post_date = extract_date(post_text)
        documents = []
        seen = set()
        # Search the whole post page as well as its content container. Some
        # NITK pages render downloadable PDFs in Elementor widgets outside
        # .entry-content.
        links = list(content.find_all("a", href=True))
        if content is not soup:
            links.extend(soup.find_all("a", href=True))
        for link in links:
            target = normalize_url(link["href"], post_url)
            if not is_document_url(target) or target in seen:
                continue
            seen.add(target)
            label = clean_text(link.get_text(" ", strip=True))
            documents.append({
                "url": target,
                "label": label,
                "title": post_title,
                "date": extract_date(get_nearby_notice_text(link)) or post_date,
            })
        return documents, post_title, post_date
    except Exception as error:
        print(f"[POST WARNING] Could not inspect {post_url}: {error}")
        return [], "", ""


def _section_post_cards(soup, content, current_url):
    """Find notice/article permalinks inside a subsection listing."""
    cards = content.select("article, .type-post, .post, .notice-item, .elementor-post")
    posts = []
    seen = set()
    for card in cards:
        heading = card.select_one(
            ".entry-title a[href], h1 a[href], h2 a[href], h3 a[href], "
            ".elementor-post__title a[href]"
        )
        if heading is None:
            continue
        target = normalize_url(heading.get("href", ""), current_url)
        title = clean_text(heading.get_text(" ", strip=True))
        if not title or len(title) < 3 or is_document_url(target) or target in seen:
            continue
        if not is_same_section_page(target, current_url):
            continue
        seen.add(target)
        posts.append({
            "url": target,
            "title": title,
            "date": extract_date(clean_text(card.get_text(" ", strip=True))),
        })
    return posts


def _notice_from_document(section_name, title, document_url, date_text):
    return {
        "title": clean_text(title) or document_url.rsplit("/", 1)[-1],
        "section": section_name,
        "category": classify_notice(title, section_name),
        "pdf": document_url,
        "date": date_text or "",
    }


def get_all_notices(previous_notices=None):
    """
    Scrape categories concurrently.

    If a category fails, retain its previous notices when available.
    Other successfully scraped categories are still returned.
    """
    start = time.perf_counter()
    previous_notices = previous_notices or []

    previous_by_section = {}

    for notice in previous_notices:
        section = notice.get("section", "")
        previous_by_section.setdefault(section, []).append(notice)

    results_by_section = {}
    failed_sections = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(scrape_section, name, url): name
            for name, url in SECTIONS.items()
            if name != "Academic Notifications"
        }
        # Also scrape secondary official sources concurrently and merge into "Others"
        others_futures = {
            executor.submit(scrape_section, "Others", url): source_label
            for source_label, url in OTHERS_SOURCES.items()
        }

        for future in as_completed(futures):
            section_name = futures[future]

            try:
                results_by_section[section_name] = future.result()

            except Exception as error:
                failed_sections.append(section_name)
                print(f"[ERROR] {section_name}: {error}")

                # Use previously collected notices for this category.
                results_by_section[section_name] = (
                    previous_by_section.get(section_name, [])
                )

                if not results_by_section[section_name]:
                    print(
                        f"[WARNING] {section_name} has no previous "
                        "data available."
                    )

        others_collected = []
        for future in as_completed(others_futures):
            source_label = others_futures[future]
            try:
                others_collected.extend(future.result())
            except Exception as error:
                print(f"[OTHERS SOURCE ERROR] {source_label}: {error}")

        if others_collected:
            results_by_section["Others"] = others_collected
        else:
            failed_sections.append("Others")
            results_by_section["Others"] = previous_by_section.get("Others", [])

    # Academic Notifications is intentionally sourced ONLY from the official
    # Academic Notifications page and its own archive.
    try:
        results_by_section["Academic Notifications"] = scrape_academic_notices()
    except Exception as error:
        failed_sections.append("Academic Notifications")
        print(f"[ACADEMIC ERROR] {error}")
        results_by_section["Academic Notifications"] = previous_by_section.get("Academic Notifications", [])

    # Keep each NITK source strictly mapped to its own CampusHub section
    # (no cross-section reshuffling), filter to the past 1 year, deduplicate
    # within each section, and sort newest-first by date.
    now = datetime.now()
    all_notices = []
    skipped_old = 0

    for section_name in ALL_SECTION_ORDER:
        section_items = []
        section_seen = set()
        for notice in results_by_section.get(section_name, []):
            key = notice.get("pdf") or (notice.get("title"), notice.get("date"))
            if key in section_seen:
                continue
            section_seen.add(key)

            if not is_within_past_year(notice, reference_now=now):
                skipped_old += 1
                continue

            cleaned_notice = dict(notice)
            cleaned_notice["section"] = section_name
            cleaned_notice["category"] = classify_notice(
                cleaned_notice.get("title", ""),
                section_name,
            )
            # If the page omitted an inline date, infer DD-MM-YYYY from WordPress upload path
            # so chronological sorting and display dates stay accurate.
            if not (cleaned_notice.get("date") or "").strip():
                inferred_dt = _extract_notice_datetime(cleaned_notice)
                if inferred_dt is not None:
                    cleaned_notice["date"] = inferred_dt.strftime("%d-%m-%Y")
            section_items.append(cleaned_notice)

        section_items.sort(
            key=lambda n: _extract_notice_datetime(n) or datetime.min,
            reverse=True,
        )
        all_notices.extend(section_items)

    elapsed = time.perf_counter() - start

    print(
        f"\nTotal notices available (past 1 year): {len(all_notices)} "
        f"(filtered out {skipped_old} older than {MAX_NOTICE_AGE_DAYS} days)"
    )
    print(f"Total scraping time: {elapsed:.2f}s")

    if failed_sections:
        print(
            "Categories using previous data or no data:",
            ", ".join(failed_sections),
        )

    return all_notices


if __name__ == "__main__":
    try:
        notices = get_all_notices()

        for index, notice in enumerate(notices, start=1):
            print(f"\nNotice {index}")
            print("Section:", notice["section"])
            print("Date:", notice["date"] or "Date unavailable")
            print("Title:", notice["title"])
            print("PDF:", notice["pdf"])
            print("-" * 60)

    except Exception as error:
        print(f"Scraper failed: {error}")
