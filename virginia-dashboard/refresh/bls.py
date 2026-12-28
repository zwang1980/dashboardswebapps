"""Download series from the BLS public data API. The free key comes from the BLS_API_KEY environment variable."""
import json
import os
from concurrent.futures import ThreadPoolExecutor

from refresh.web import fetch as download

URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
BATCH, YEARS = 50, 20  # the most series and years BLS allows in one request


def parse(answer):
    """API answer -> {series: {"2026-10": 3.6}}. Months BLS marks as unavailable ("-") become None."""
    if answer["status"] != "REQUEST_SUCCEEDED":
        raise ValueError("BLS refused the request: " + "; ".join(answer.get("message", [])))
    return {s["seriesID"]: {f"{d['year']}-{d['period'][1:]}": None if d["value"] in ("-", "") else float(d["value"].replace(",", ""))
                            for d in s["data"] if "M01" <= d["period"] <= "M12"}
            for s in answer["Results"]["series"]}


def fetch(ids, first, last, may_be_missing=False):
    ids, key = list(dict.fromkeys(ids)), os.environ["BLS_API_KEY"]
    requests = [(ids[i:i + BATCH], year) for i in range(0, len(ids), BATCH) for year in range(first, last + 1, YEARS)]

    def one(request):
        batch, year = request
        body = {"seriesid": batch, "startyear": str(year), "endyear": str(min(year + YEARS - 1, last)), "registrationkey": key}
        return parse(json.loads(download(URL, json.dumps(body).encode())))

    data = {i: {} for i in ids}
    with ThreadPoolExecutor(4) as pool:
        for answer in pool.map(one, requests):
            for series, months in answer.items():
                data[series].update(months)
    missing = [i for i in ids if not data[i]]
    if missing and not may_be_missing:
        raise ValueError("BLS did not return: " + ", ".join(missing))
    return data
