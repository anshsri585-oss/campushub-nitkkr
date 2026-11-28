CAMPUSHUB - UPDATED PROJECT (PERSONAL SETUP)
============================================

START (double-click)
--------------------
Double-click START_CAMPUSHUB.bat. It will:
  1. Use/create the .venv environment and install requirements.txt
  2. Start the Flask server in its own window and open http://127.0.0.1:5000
  3. Find ngrok and start "ngrok http 5000" in a second window
     (copy the https link shown in the ngrok window to share the site)

CONFIGURATION (.env)
--------------------
.env already contains the values from the previous cred.env:
SMTP_EMAIL, SMTP_PASSWORD, FLASK_SECRET_KEY, ADMIN_USERNAME, ADMIN_PASSWORD_HASH.
Admin login: choose the Admin role on the login page and use ADMIN_USERNAME + your admin password.
Never share .env or students.db.

NGROK PATH
----------
The launcher looks for ngrok in this order:
  1. NGROK_PATH=... line in .env (full path to ngrok.exe)
  2. ngrok on the system PATH (same as the old launcher)
  3. This folder, %LOCALAPPDATA%\ngrok, WindowsApps, your user folder, Downloads, Desktop, C:\ngrok
If it is not found, the local site still starts and a message explains what to do.
One-time ngrok login if needed:  ngrok config add-authtoken YOUR_TOKEN

DATA
----
students.db contains the 6 student accounts from the previous database plus the new
clubs/events tables. Old password hashes still work.

TROUBLESHOOTING
---------------
- Port 5000 busy: close old CampusHub/ngrok windows, then start again.
- Notices empty: the scraper needs internet access to nitkkr.ac.in.
