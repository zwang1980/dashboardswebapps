"""Download series from FRED, the St. Louis Fed's free copy of BLS data. No key needed."""
import csv
import io
import time
import urllib.request

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
# Without an Accept header FRED leaves requests hanging.
HEADERS = {"User-Agent": "dashboard-refresh/1.0", "Accept": "*/*"}
BATCH = 12  # FRED silently drops series beyond the 12th in one request.


def fetch_text(url, tries=3):
    for attempt in range(1, tries + 1):
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode("utf-8")
        except OSError:
            if attempt == tries:
                raise
            time.sleep(5 * attempt)


def parse(text):
    """FRED CSV -> {"UNRATE": {"2026-11": 4.0}}. Months with no published value become None."""
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or not rows[0] or rows[0][0] != "observation_date":
        raise ValueError("Not a FRED CSV: " + text[:80])
    return {name: {row[0][:7]: float(row[i]) if row[i] not in ("", ".") else None for row in rows[1:]}
            for i, name in enumerate(rows[0]) if i > 0}


def fetch(ids):
    ids = list(dict.fromkeys(ids))
    data = {}
    for i in range(0, len(ids), BATCH):
        data.update(parse(fetch_text(URL.format(",".join(ids[i:i + BATCH])))))
    missing = [i for i in ids if i not in data]
    if missing:
        raise ValueError("FRED did not return: " + ", ".join(missing))
    return data
