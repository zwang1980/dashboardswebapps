"""Refresh data/national.parquet. Run from the project folder:  python -m refresh.national

Add --when-complete to stop unless jobs, prices and job openings all have a new month. GitHub does this every
weekday, so the data is refreshed once a month, and a late release or a failed run is picked up the next weekday.

A new level (states, metro areas, counties) gets its own script like this one that writes
the same columns; see README.md.
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from refresh.fred import fetch

OUT = Path(__file__).resolve().parent.parent / "data" / "national.parquet"
REFRESHED = OUT.with_suffix(".json")  # the date of the last refresh, shown on the page
AREA = "United States"
START = "2006-01"  # one year before the first month shown, for 12-month changes

SERIES = [
    ("unemployment_rate", "Everyone", "Everyone", "UNRATE", "UNRATENSA"),
    ("unemployment_rate", "Sex", "Men", "LNS14000001", "LNU04000001"),
    ("unemployment_rate", "Sex", "Women", "LNS14000002", "LNU04000002"),
    ("unemployment_rate", "Age", "16 to 19", "LNS14000012", "LNU04000012"),
    ("unemployment_rate", "Age", "20 to 24", "LNS14000036", "LNU04000036"),
    ("unemployment_rate", "Age", "25 to 54", "LNS14000060", "LNU04000060"),
    ("unemployment_rate", "Age", "55 and over", "LNS14024230", "LNU04024230"),
    ("unemployment_rate", "Race or ethnicity", "White", "LNS14000003", "LNU04000003"),
    ("unemployment_rate", "Race or ethnicity", "Black", "LNS14000006", "LNU04000006"),
    ("unemployment_rate", "Race or ethnicity", "Asian", "LNS14032183", "LNU04032183"),
    ("unemployment_rate", "Race or ethnicity", "Hispanic", "LNS14000009", "LNU04000009"),
    ("unemployment_rate", "Education (age 25+)", "No diploma", "LNS14027659", "LNU04027659"),
    ("unemployment_rate", "Education (age 25+)", "High school", "LNS14027660", "LNU04027660"),
    ("unemployment_rate", "Education (age 25+)", "Some college", "LNS14027689", "LNU04027689"),
    ("unemployment_rate", "Education (age 25+)", "Bachelor's or higher", "LNS14027662", "LNU04027662"),
    ("participation_rate", "Everyone", "Everyone", "CIVPART", "LNU01300000"),
    ("employment_rate", "Everyone", "Everyone", "EMRATIO", "LNU02300000"),
    ("unemployed", "Everyone", "Everyone", "UNEMPLOY", "LNU03000000"),
    ("openings", "Total", "Total", "JTSJOL", "JTUJOL"),
    ("pay", "Total", "Total", "CES0500000003", "CEU0500000003"),
    # BLS quotes 12-month inflation from the unadjusted index only.
    ("cpi", "Total", "All prices", None, "CPIAUCNS"),
    ("cpi", "Total", "Without food and energy", None, "CPILFENS"),
    ("jobs", "Total", "All industries", "PAYEMS", "PAYNSA"),
]

# These 14 sectors add up to total jobs, and so do the detailed industries. check() relies on both.
SECTORS = {
    "Mining and logging": ("USMINE", "CEU1000000001"),
    "Construction": ("USCONS", "CEU2000000001"),
    "Manufacturing": ("MANEMP", "CEU3000000001"),
    "Wholesale trade": ("USWTRADE", "CEU4142000001"),
    "Retail trade": ("USTRADE", "CEU4200000001"),
    "Transportation and warehousing": ("CES4300000001", "CEU4300000001"),
    "Utilities": ("CES4422000001", "CEU4422000001"),
    "Information": ("USINFO", "CEU5000000001"),
    "Financial activities": ("USFIRE", "CEU5500000001"),
    "Professional and business services": ("USPBS", "CEU6000000001"),
    "Private education and health services": ("USEHS", "CEU6500000001"),
    "Leisure and hospitality": ("USLAH", "CEU7000000001"),
    "Other services": ("USSERV", "CEU8000000001"),
    "Government": ("USGOVT", "CEU9000000001"),
}
INDUSTRIES = {
    "10113300": "Logging", "10211000": "Oil and gas extraction", "10212000": "Mining, except oil and gas",
    "10213000": "Support activities for mining", "20236000": "Construction of buildings",
    "20237000": "Heavy and civil engineering construction", "20238000": "Specialty trade contractors",
    "31321000": "Wood products", "31327000": "Nonmetallic mineral products", "31331000": "Primary metals",
    "31332000": "Fabricated metal products", "31333000": "Machinery",
    "31334000": "Computer and electronic products", "31335000": "Electrical equipment and appliances",
    "31336000": "Transportation equipment", "31337000": "Furniture manufacturing",
    "31339000": "Miscellaneous manufacturing", "32311000": "Food manufacturing", "32313000": "Textile mills",
    "32314000": "Textile product mills", "32315000": "Apparel manufacturing", "32322000": "Paper products",
    "32323000": "Printing", "32324000": "Petroleum and coal products", "32325000": "Chemicals",
    "32326000": "Plastics and rubber products", "32329000": "Beverage, tobacco and leather products",
    "41423000": "Durable goods wholesalers", "41424000": "Nondurable goods wholesalers",
    "41425000": "Wholesale agents and brokers", "42441000": "Motor vehicle and parts dealers",
    "42442000": "Furniture stores", "42443000": "Electronics and appliance stores",
    "42444000": "Building material and garden stores", "42445000": "Food and beverage stores",
    "42446000": "Health and personal care stores", "42447000": "Gas stations and fuel dealers",
    "42448000": "Clothing, shoe and jewelry stores", "42451000": "Sporting goods, hobby, book and other stores",
    "42452000": "General merchandise stores", "43481000": "Air transportation", "43482000": "Rail transportation",
    "43483000": "Water transportation", "43484000": "Truck transportation",
    "43485000": "Transit and ground passenger transportation", "43486000": "Pipeline transportation",
    "43487000": "Scenic and sightseeing transportation", "43488000": "Support activities for transportation",
    "43492000": "Couriers and messengers", "43493000": "Warehousing and storage", "44220000": "Utilities",
    "50511000": "Publishing", "50512000": "Motion pictures and sound recording",
    "50515000": "Broadcasting and content providers", "50517000": "Telecommunications",
    "50518000": "Data processing and web hosting", "50519000": "Web search, libraries and archives",
    "55521000": "Central bank", "55522000": "Banks and other lenders",
    "55523000": "Securities, funds and investments", "55524000": "Insurance", "55531000": "Real estate",
    "55532000": "Rental and leasing", "55533000": "Lessors of intangible assets",
    "60540000": "Professional, scientific and technical services", "60550000": "Company management",
    "60561000": "Administrative and support services", "60562000": "Waste management",
    "65610000": "Private education", "65621000": "Doctors, clinics and home health care", "65622000": "Private hospitals",
    "65623000": "Nursing and residential care", "65624000": "Social assistance",
    "70711000": "Performing arts and spectator sports", "70712000": "Museums and historical sites",
    "70713000": "Amusement, gambling and recreation", "70721000": "Hotels and accommodation",
    "70722000": "Restaurants and bars", "80811000": "Repair and maintenance",
    "80812000": "Personal and laundry services", "80813000": "Religious, civic and professional groups",
    "90910000": "Federal government", "90920000": "State government", "90930000": "Local government",
}


def series_list():
    rows = list(SERIES)
    rows += [("jobs", "Sector", name, sa, nsa) for name, (sa, nsa) in SECTORS.items()]
    rows += [("jobs", "Detailed industry", name, f"CES{code}01", f"CEU{code}01") for code, name in INDUSTRIES.items()]
    return rows


def build(data):
    rows = [(AREA, measure, group, item, adjusted, month, value)
            for measure, group, item, *ids in series_list()
            for adjusted, series_id in zip((True, False), ids) if series_id
            for month, value in data[series_id].items() if month >= START]
    table = pd.DataFrame(rows, columns=["area", "measure", "group", "item", "adjusted", "month", "value"])
    table["month"] = pd.to_datetime(table["month"], format="%Y-%m")
    table["value"] = table["value"].astype(float)
    return table.sort_values(["measure", "group", "item", "adjusted", "month"], ignore_index=True)


def check(table):
    """Raise, leaving the old file in place, if a download looks wrong."""
    limits = {"unemployment_rate": (0, 50), "participation_rate": (50, 75), "employment_rate": (45, 70),
              "unemployed": (3_000, 30_000), "openings": (1_000, 20_000), "pay": (15, 150), "cpi": (150, 800),
              "jobs": (0, 250_000)}
    for measure, (low, high) in limits.items():
        values = table.loc[table.measure == measure, "value"].dropna()
        if values.empty or values.min() < low or values.max() > high:
            raise ValueError(f"{measure}: empty, or a value outside {low} to {high}")
    series = table.dropna(subset="value").groupby(["measure", "group", "item", "adjusted"])["month"]
    # FRED fills in a release over a few minutes. Until it is done, some series of a measure end a month early.
    partial = [m for m, months in series.max().groupby("measure") if months.nunique() > 1]
    if partial:
        raise ValueError("Only part of the newest month has arrived for: " + ", ".join(partial))
    counts = series.size()
    if counts.min() < 200:
        raise ValueError(f"Too few months: {counts[counts < 200].to_dict()}")
    jobs = table[table.measure == "jobs"].pivot_table(index=["adjusted", "month"], columns="group", values="value", aggfunc="sum")
    for group in ("Sector", "Detailed industry"):
        for adjusted in (True, False):
            last = jobs.loc[adjusted].iloc[-1]
            if abs(last[group] - last["Total"]) > 15:
                raise ValueError(f"{group} jobs (adjusted={adjusted}) add up to {last[group]}, total is {last['Total']}")


# One series from each BLS release: the household and employer halves of the jobs report, prices and job openings.
FIRST_LOOK = {"unemployment_rate": "UNRATENSA", "jobs": "PAYNSA", "cpi": "CPIAUCNS", "openings": "JTUJOL"}


def latest_months(table):
    return table.dropna(subset="value").groupby("measure")["month"].max()


def still_waiting_for(table, data):
    """The measures with no newer month in this download than in the saved table."""
    saved = latest_months(table)
    newest = {m: pd.Timestamp(max(month for month, value in data[i].items() if value is not None)) for m, i in FIRST_LOOK.items()}
    return [m for m, month in newest.items() if month <= saved[m]]


def main(when_complete=False):
    if when_complete and OUT.exists():
        waiting = still_waiting_for(pd.read_parquet(OUT), fetch(FIRST_LOOK.values()))
        if waiting:
            print("No refresh yet. Waiting for a new month of: " + ", ".join(waiting))
            return
    table = build(fetch(i for row in series_list() for i in row[3:] if i))
    check(table)
    if OUT.exists() and pd.read_parquet(OUT).equals(table):
        print("No new data.")
        return
    OUT.parent.mkdir(exist_ok=True)
    table.to_parquet(OUT, index=False)
    REFRESHED.write_text(json.dumps({"refreshed": f"{datetime.now(ZoneInfo('America/New_York')):%Y-%m-%d}"}) + "\n")
    print(f"Updated {OUT.name}: {len(table):,} rows, latest month {table.month.max():%B %Y}")


if __name__ == "__main__":
    main(when_complete="--when-complete" in sys.argv[1:])
