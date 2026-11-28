"""CampusHub entrypoint.

Run directly with `py app.py` or via START_CAMPUSHUB.bat.
"""

from campushub import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
