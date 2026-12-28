"""House price index from the Federal Housing Finance Agency. Quarterly, not seasonally adjusted, all transactions:
the version that covers every part of the Washington metro area."""
import csv
import io

from refresh.web import fetch

URL = "https://www.fhfa.gov/hpi/download/monthly/hpi_master.csv"


def parse(text, places):
    """{place: {"2026-07": index}}, with each quarter filed under its first month."""
    data = {}
    for row in csv.DictReader(io.StringIO(text)):
        if (row["place_id"] in places and row["hpi_type"] == "traditional" and row["hpi_flavor"] == "all-transactions"
                and row["frequency"] == "quarterly" and row["index_nsa"]):
            data.setdefault(row["place_id"], {})[f"{row['yr']}-{int(row['period']) * 3 - 2:02d}"] = float(row["index_nsa"])
    missing = set(places) - set(data)
    if missing:
        raise ValueError("FHFA has no index for: " + ", ".join(sorted(missing)))
    return data


def fetch_all(places):
    return parse(fetch(URL).decode("utf-8"), places)
