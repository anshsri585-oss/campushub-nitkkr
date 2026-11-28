CampusHub project layout
------------------------
app.py                 entry point (run via START_CAMPUSHUB.bat)
campushub/             Flask app (config, core, modules, templates, static)
scraper.py             NIT KKR notice scraper
requirements.txt       Flask, requests, beautifulsoup4, python-dotenv
.env                   private settings (see READ_ME_FIRST.txt)
students.db            SQLite database
Run: double-click START_CAMPUSHUB.bat  |  Manual: py app.py  ->  http://127.0.0.1:5000
