# CampusHub — NIT Kurukshetra Student Portal

**Your Complete Campus Companion** — a unified web portal built for **NIT Kurukshetra** students, clubs, and campus communities to stay informed, explore events, navigate the campus, and manage student societies from one place.

### Live Portal
**[Open CampusHub Portal →](https://campushub-nitkkr.onrender.com)**  
*(Replace the URL above with your exact Render link if different.)*

---

## Key Features

### For Students
- **Verified Student Access:** Sign up with an official `@nitkkr.ac.in` email address verified via 6-digit OTP.
- **Central Dashboard:** Live counts of upcoming events, latest official notifications, and your active clubs, plus quick links to the NIT Kurukshetra Academic Calendar and official website.
- **Live College Notifications:** Automatically aggregates official notices from `nitkkr.ac.in` across **6 categories**:
  - Academic Notifications
  - Results
  - Exam Notifications
  - Exam Datesheets
  - Academic Timetable
  - Others (Attendance, Calendar, Ordinances)
- **Interactive Campus Map:** Search, filter, zoom, and pan across departments, hostels, halls, labs, and campus landmarks.
- **Campus Events Hub:** Browse upcoming **Cultural Clubs**, **Technical Societies**, and **Other Events** with search and registration links.
- **Clubs & Societies:**
  - Explore Cultural Clubs & Technical Societies and view **Public Announcements**.
  - Verified members get direct access to their **Club Dashboard** (Resources, Members, Private Latest Messages, and scheduled **Club Meets** with one-click **Add to Google Calendar**).
- **Header Notification Bell:** Quick dialog showing your latest club updates, scheduled meets, and announcements.
- **Student Profile:** Customize your bio, interests, GitHub, and LinkedIn links.
- **Mobile-First Design:** Responsive layout with a dedicated mobile bottom navigation bar.

### For Club Presidents & Secretaries
- **Manage Club Interface:**
  - Add/manage verified club members and assign **Secretary** permissions (*Schedule a Meet*, *Post Events*, *Announce to Members*).
  - Send **Private Messages (Club Members Only)** or **Public Announcements (Whole Audience)**.
  - Schedule & manage **Club Meets** (automatically displayed with Google Calendar sync for members).
  - Publish, edit, and delete club **Events** with optional banner images and registration links.
  - Share curated **Club Resources** with members.

### For Portal Admins
- **Admin Dashboard:** View registered users, manage portal accounts, and assign or update **Club Presidents**.

---

## Tech Stack

- **Backend:** Python 3, Flask (Modular Blueprint Architecture), Gunicorn
- **Database:** PostgreSQL ([Neon](https://neon.tech)) in production · SQLite (`students.db`) for local development
- **Frontend:** Jinja2 Templates, Responsive Vanilla CSS & JavaScript
- **Email Verification:** Brevo HTTPS Email API (production) · Gmail SMTP fallback (local)
- **Hosting:** [Render](https://render.com)

---

## Running Locally

1. **Clone the repository:**
   ```bash
   git clone https://github.com/anshsri585-oss/campushub-nitkkr.git
   cd campushub-nitkkr
   ```

2. **Create a virtual environment & install dependencies:**
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

3. **Configure environment variables:**  
   Create a `.env` file in the project root:
   ```env
   FLASK_SECRET_KEY=your_random_secret_key
   SMTP_EMAIL=your_email@gmail.com
   SMTP_PASSWORD=your_app_password
   BREVO_API_KEY=optional_brevo_v3_api_key
   ADMIN_USERNAME=admin@example.com
   ADMIN_PASSWORD_HASH=your_werkzeug_password_hash
   ```
   *(Leave `DATABASE_URL` unset locally to automatically use `students.db`.)*

4. **Start the server:**
   ```bash
   python app.py
   ```
   Open **http://127.0.0.1:5000** in your browser.

---

## Contact & Support

- **Portal:** NIT Kurukshetra, Haryana – 136119
- **Support Email:** campushub@nitkkr.ac.in
