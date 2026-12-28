"""Local option sales tax (the 1% share that goes to each county and city) from Virginia's open data portal.

Finished years come as one file: Locality, Month, Year, Tax. The current year has a file per month, laid out as a report.
Both are filed under the month the sales were made, about two months before the money is paid out.
"""
import csv
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from refresh.web import fetch

SEARCH = "https://data.virginia.gov/api/3/action/package_search?q=title:%22Local+Option+Sales+Tax%22&rows=100"
MERGED = {"bedford city": "bedford county"}  # Bedford gave up its city status in July 2013


def amount(text):
    text = text.replace("$", "").replace(",", "").strip()
    return float(text) if text else None


def parse_year(text, fips_by_name):
    """-> [(fips, "2025-01", dollars)]"""
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        name = row["Locality"].strip().lower()
        out.append((fips_by_name[MERGED.get(name, name)], f"{int(row['Year'])}-{int(row['Month']):02d}", amount(row["Tax"])))
    return out


def parse_month(text):
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    sales = next(r[1] for r in rows if r[0].strip() == "SALES OF")
    month = f"{datetime.strptime(sales.strip().removeprefix('MONTH-').title(), '%b %Y'):%Y-%m}"
    out = [(m[1], month, amount(r[1])) for r in rows if (m := re.match(r"(\d{3})\s+\S", r[0]))]
    total = next(amount(r[1]) for r in rows if r[0].strip() == "Total")
    if abs(sum(v or 0 for *_, v in out) - total) > 1:
        raise ValueError(f"Sales tax for {month}: the localities do not add up to the file's total")
    return out


def parse(text, fips_by_name):
    text = text.lstrip("\ufeff")
    return parse_year(text, fips_by_name) if text.startswith("Locality") else parse_month(text)


def fetch_all(first_year, fips_by_name):
    """{fips: {"2026-10": dollars}}"""
    found = json.loads(fetch(SEARCH))["result"]["results"]
    urls = []
    for package in found:
        year = re.fullmatch(r"Local Option Sales Tax for year (\d{4})", package["title"].strip())
        if year and int(year[1]) >= first_year:
            urls += [r["url"] for r in package["resources"] if r["format"] == "CSV"]
    data = {}
    with ThreadPoolExecutor(4) as pool:
        for text in pool.map(lambda url: fetch(url).decode("utf-8"), urls):
            file = {}
            for fips, month, value in parse(text, fips_by_name):  # adds merged places together
                if value is not None:
                    file[fips, month] = file.get((fips, month), 0) + value
            for (fips, month), value in file.items():
                data.setdefault(fips, {})[month] = value
    return data
