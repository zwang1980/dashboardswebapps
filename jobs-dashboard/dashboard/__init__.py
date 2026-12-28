"""The dashboard's own modules."""
from pathlib import Path


def newest_change():
    return max(f.stat().st_mtime_ns for f in Path(__file__).parent.glob("*.py"))


LOADED = newest_change()  # streamlit_app.py compares this with the files to see whether an update has arrived
