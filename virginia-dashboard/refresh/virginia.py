"""Refresh data/state.parquet, metro.parquet and county.parquet. Run from this folder:  python -m refresh.virginia

Needs a free BLS key in the BLS_API_KEY environment variable. Add --when-complete to stop unless the state, metro and
county figures and sales tax all have a new month. GitHub does this every weekday, so the data is refreshed once a month.
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from refresh import bls, house_prices, sales_tax

DATA = Path(__file__).resolve().parent.parent / "data"
REFRESHED = DATA / "refreshed.json"  # the date of the last refresh, shown on the page
FIRST_YEAR = 2006  # one year before the first month shown, for 12-month changes
STATE = "Virginia"

METROS = {
    "13980": "Blacksburg-Christiansburg-Radford, VA", "16820": "Charlottesville, VA", "25500": "Harrisonburg, VA",
    "31340": "Lynchburg, VA", "11694": "Northern Virginia (Arlington-Alexandria-Reston, VA-WV)", "40060": "Richmond, VA",
    "40220": "Roanoke, VA", "44420": "Staunton-Stuarts Draft, VA", "47260": "Virginia Beach-Chesapeake-Norfolk, VA-NC",
    "49020": "Winchester, VA-WV",
}
DIVISIONS = {"11694"}  # the Virginia side of the Washington metro area, which BLS codes differently

LABOR_FORCE = {"unemployment_rate": "03", "unemployed": "04", "employed": "05", "labor_force": "06"}

# These add up to all jobs. BLS publishes them for the six larger metro areas.
SECTORS = {
    "15": "Mining, logging and construction", "30": "Manufacturing", "41": "Wholesale trade", "42": "Retail trade",
    "43": "Transportation, warehousing and utilities", "50": "Information", "55": "Financial activities",
    "60": "Professional and business services", "65": "Private education and health services",
    "70": "Leisure and hospitality", "80": "Other services", "90": "Government",
}
# These add up to all jobs too, and are all there is for the four smaller ones.
BROAD_SECTORS = {"06": "Goods-producing industries", "08": "Private service industries", "90": "Government"}
SMALL_METROS = {"13980", "25500", "44420", "49020"}


def sectors(metro):
    return BROAD_SECTORS if metro in SMALL_METROS else SECTORS


def localities():
    return pd.read_csv(DATA / "localities.csv", dtype=str)


def bls_series():
    """[(level, area, measure, group, item, adjusted, scale, series id)]"""
    rows = []
    for measure, code in LABOR_FORCE.items():
        def add(level, area, prefix, place, adjusted=False):
            rows.append((level, area, measure, "Total", "Total", adjusted, 1, f"{prefix}{place}{code}"))
        add("state", STATE, "LASST", "5100000000000", True)
        add("state", STATE, "LAUST", "5100000000000")
        for metro, name in METROS.items():
            add("metro", name, "LAUDV" if metro in DIVISIONS else "LAUMT", f"51{metro}000000")
        for place in localities().itertuples():
            add("county", place.name, "LAUCN", f"51{place.fips}00000000")
    for metro, name in METROS.items():
        rows.append(("metro", name, "hours", "Total", "Total", False, 1, f"SMU51{metro}0500000002"))
        rows.append(("metro", name, "jobs", "Total", "All industries", False, 1000, f"SMU51{metro}0000000001"))
        rows += [("metro", name, "jobs", "Sector", item, False, 1000, f"SMU51{metro}{code}00000001")
                 for code, item in sectors(metro).items()]
    return rows


def build(series, tax, prices):
    """{level: table}"""
    rows = [(level, area, measure, group, item, adjusted, month, None if value is None else round(value * scale, 1))
            for level, area, measure, group, item, adjusted, scale, i in bls_series() for month, value in series[i].items()]
    places = localities()
    taxes = pd.DataFrame([(fips, month, value) for fips, months in tax.items() for month, value in months.items()],
                         columns=["fips", "month", "value"]).merge(places, on="fips", validate="many_to_one")
    taxes["metro"] = taxes["metro"].map(METROS)
    for level, area in {"state": lambda t: STATE, "metro": lambda t: t["metro"], "county": lambda t: t["name"]}.items():
        # A month where any place is missing would make the total too low, so it stays out.
        named = taxes.assign(area=area).dropna(subset="area")
        total = named.groupby(["area", "month"])["value"].agg(["sum", "size"]).reset_index()
        total = total[total["size"] == total.groupby("area")["size"].transform("max")]
        rows += [(level, a, "sales_tax", "Total", "Total", False, month, round(value, 2))
                 for a, month, value in zip(total["area"], total["month"], total["sum"])]
    for metro, name in METROS.items():
        for item, place in (("Metro", metro), ("United States", "USA")):
            rows += [("metro", name, "house_prices", "Total", item, False, m, v) for m, v in prices[place].items()]
    table = pd.DataFrame(rows, columns=["level", "area", "measure", "group", "item", "adjusted", "month", "value"])
    table = table[table["month"] >= f"{FIRST_YEAR}-01"]
    table["month"] = pd.to_datetime(table["month"], format="%Y-%m")
    table["value"] = table["value"].astype(float)
    table = table.sort_values(["level", "area", "measure", "group", "item", "adjusted", "month"])
    return {level: t.drop(columns="level").reset_index(drop=True) for level, t in table.groupby("level")}


LIMITS = {"unemployment_rate": (0, 40), "unemployed": (0, 1e6), "employed": (500, 6e6), "labor_force": (500, 6e6),
          "sales_tax": (0, 5e8), "hours": (20, 50), "jobs": (0, 3e6), "house_prices": (50, 1500)}


def check(tables):
    """Raise, leaving the old files in place, if a download looks wrong."""
    areas = {"state": 1, "metro": len(METROS), "county": len(localities())}
    for level, table in tables.items():
        there = table.dropna(subset="value")
        for measure, t in there.groupby("measure"):
            low, high = LIMITS[measure]
            if t["value"].min() < low or t["value"].max() > high:
                raise ValueError(f"{level} {measure}: a value outside {low} to {high}")
            if t["area"].nunique() != areas[level]:
                raise ValueError(f"{level} {measure}: {t['area'].nunique()} areas, expected {areas[level]}")
            newest = t.groupby(["area", "group", "item", "adjusted"])["month"].max()
            if newest.nunique() > 1:
                raise ValueError(f"{level} {measure}: only part of the newest month has arrived")
        # The labor force is everyone employed plus everyone unemployed
        parts = there[there["measure"].isin(LABOR_FORCE)].pivot_table(index=["area", "adjusted", "month"], columns="measure", values="value")
        gap = (parts["employed"] + parts["unemployed"] - parts["labor_force"]).abs().max()
        if gap > 2:
            raise ValueError(f"{level}: employment and unemployment miss the labor force by {gap:,.0f}")
    jobs = tables["metro"].query("measure == 'jobs'").pivot_table(index=["area", "month"], columns="group", values="value", aggfunc="sum")
    last = jobs.groupby("area").tail(1)
    if (last["Sector"] - last["Total"]).abs().max() > 1000:
        raise ValueError("Jobs by industry do not add up to all jobs")


# What has to have a new month before a refresh. House prices are quarterly, so they come along when they are ready.
FIRST_LOOK = {"state": "LASST510000000000003", "metro": "LAUMT514006000000003", "county": "LAUCN510010000000003"}


def waiting_for(saved, series, tax):
    """What has no newer month than the saved tables."""
    def newest(level, measure):
        t = saved[level]
        return f"{t[t['measure'] == measure].dropna(subset='value')['month'].max():%Y-%m}"
    out = [level for level, i in FIRST_LOOK.items()
           if max(m for m, v in series[i].items() if v is not None) <= newest(level, "unemployment_rate")]
    if max(m for months in tax.values() for m in months) <= newest("state", "sales_tax"):
        out.append("sales tax")
    return out


def main(when_complete=False):
    today = datetime.now(ZoneInfo("America/New_York"))
    files = {level: DATA / f"{level}.parquet" for level in ("state", "metro", "county")}
    saved = {level: pd.read_parquet(f) for level, f in files.items()} if all(f.exists() for f in files.values()) else None
    fips = dict(zip(localities()["name"].str.lower(), localities()["fips"]))
    if when_complete and saved:
        waiting = waiting_for(saved, bls.fetch(FIRST_LOOK.values(), today.year - 1, today.year),
                              sales_tax.fetch_all(today.year - 1, fips))
        if waiting:
            print("No refresh yet. Waiting for a new month of: " + ", ".join(waiting))
            return
    tables = build(bls.fetch([row[-1] for row in bls_series()], FIRST_YEAR, today.year),
                   sales_tax.fetch_all(FIRST_YEAR, fips), house_prices.fetch_all([*METROS, "USA"]))
    check(tables)
    if saved and all(saved[level].equals(tables[level]) for level in files):
        print("No new data.")
        return
    for level, file in files.items():
        tables[level].to_parquet(file, index=False)
        print(f"Updated {file.name}: {len(tables[level]):,} rows, latest month {tables[level]['month'].max():%B %Y}")
    REFRESHED.write_text(json.dumps({"refreshed": f"{today:%Y-%m-%d}"}) + "\n")


if __name__ == "__main__":
    main(when_complete="--when-complete" in sys.argv[1:])
