"""Refresh data/state.parquet, metro.parquet, county.parquet and industries.parquet. Run from this folder:  python -m refresh.virginia

Needs a free BLS key in the BLS_API_KEY environment variable. Add --when-complete to stop unless the state, metro and
county figures and sales tax all have a new month. GitHub does this every weekday, so the data is refreshed once a month.
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from refresh import bls, house_prices, industries, sales_tax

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

# These add up to all jobs. The monthly survey has them for the state and the six larger metro areas. The four smaller
# metro areas get theirs from the quarterly count in industries.py.
SECTORS = {
    "15": "Mining, logging and construction", "30": "Manufacturing", "41": "Wholesale trade", "42": "Retail trade",
    "43": "Transportation, warehousing and utilities", "50": "Information", "55": "Financial activities",
    "60": "Professional and business services", "65": "Private education and health services",
    "70": "Leisure and hospitality", "80": "Other services", "90": "Government",
}
# What each sector splits into. A metro area's top 10 uses every split that BLS publishes for it in full.
SPLITS = {
    "60": {"6054": "Professional, scientific and technical services", "6055": "Company management",
           "6056": "Administrative and waste services"},
    "65": {"6561": "Private education", "6562": "Health care and social assistance"},
    "70": {"7071": "Arts, entertainment and recreation", "7072": "Hotels and restaurants"},
    "90": {"9091": "Federal government", "9092": "State government", "9093": "Local government"},
}
METRO_SPLITS = {"40060": ["60", "90"], "47260": ["60", "65", "90"], "11694": ["60", "65", "70", "90"]}  # others: government
SMALL_METROS = {"13980", "25500", "44420", "49020"}
OUTSIDE_VIRGINIA = {"49020": ["54027"]}  # Hampshire County, West Virginia


def detailed(metro):
    """{code: name}, adding up to all jobs"""
    split = METRO_SPLITS.get(metro, ["90"])
    return {k: v for code, name in SECTORS.items() for k, v in (SPLITS[code] if code in split else {code: name}).items()}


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
        if metro not in SMALL_METROS:
            rows += [("metro", name, "jobs", group, item, False, 1000, f"SMU51{metro}{code:0<8}01")
                     for group, items in (("Sector", SECTORS), ("Detailed industry", detailed(metro))) for code, item in items.items()]
    for adjusted, prefix in ((True, "SMS"), (False, "SMU")):
        rows.append(("state", STATE, "jobs", "Total", "All industries", adjusted, 1000, f"{prefix}51000000000000001"))
        rows += [("state", STATE, "jobs", "Sector", item, adjusted, 1000, f"{prefix}5100000{code:0<8}01") for code, item in SECTORS.items()]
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


def newest_quarter():
    """(year, quarter) of the newest quarterly count of jobs"""
    year = datetime.now().year
    months = bls.fetch(["ENU5100010010"], year - 1, year)["ENU5100010010"]
    newest = max(m for m, v in months.items() if v is not None)
    return int(newest[:4]), int(newest[5:]) // 3


def build_industries(year, quarter):
    """Jobs by industry from the quarterly count, for all three levels in one table."""
    places = localities()
    counties = {name: [f"51{fips}"] for name, fips in zip(places["name"], places["fips"])}
    metros = {METROS[m]: [f"51{fips}" for fips in places.loc[places["metro"] == m, "fips"]] + OUTSIDE_VIRGINIA.get(m, [])
              for m in sorted(SMALL_METROS)}
    rows = [("metro" if r[0] in metros else "county", *r) for r in industries.sector_rows(counties | metros, FIRST_YEAR, year, metros)]
    detail = industries.detail_rows({STATE: "51000"} | {name: codes[0] for name, codes in counties.items()}, year, quarter)
    rows += [("state" if r[0] == STATE else "county", *r) for r in detail]
    table = pd.DataFrame(rows, columns=["level", "area", "group", "item", "month", "value"])
    table["month"] = pd.to_datetime(table["month"], format="%Y-%m")
    table["value"] = table["value"].astype("float32")
    return table.sort_values(["level", "area", "group", "item", "month"], ignore_index=True)


def check_industries(table):
    if table.loc[table["level"] == "county", "area"].nunique() != len(localities()):
        raise ValueError("Industries: some counties are missing")
    newest = table["month"].max()
    now = table[table["month"] == newest]
    total = now[now["group"] == "Total"].set_index("area")["value"]
    if total.isna().any() or len(total) != len(localities()) + len(SMALL_METROS):
        raise ValueError("Industries: some places have no total for the newest month")
    # With hidden industries left out, the parts can only add up to the total or less
    for group in ("Sector", "Detailed industry"):
        parts = now[now["group"] == group].groupby("area")["value"].sum()
        over = (parts - total.reindex(parts.index)).max()
        if over > 5:
            raise ValueError(f"Industries: {group} adds up to {over:,.0f} more jobs than there are")


LIMITS = {"unemployment_rate": (0, 40), "unemployed": (0, 1e6), "employed": (500, 6e6), "labor_force": (500, 6e6),
          "sales_tax": (0, 5e8), "hours": (20, 50), "jobs": (0, 6e6), "house_prices": (50, 1500)}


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
    for level in ("state", "metro"):
        jobs = tables[level][tables[level]["measure"] == "jobs"]
        sums = jobs.pivot_table(index=["area", "adjusted", "month"], columns="group", values="value", aggfunc="sum")
        last = sums.groupby(["area", "adjusted"]).tail(1)
        for group in last.columns.drop("Total"):
            if (last[group] - last["Total"]).abs().max() > 1000:
                raise ValueError(f"{level}: jobs by {group.lower()} do not add up to all jobs")


# What has to have a new month before a refresh. House prices and
# county industries are quarterly, so they come along when they are ready.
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


def refresh_industries():
    """Only when a new quarter is out, because it takes several hundred downloads. True if there was one."""
    file = DATA / "industries.parquet"
    year, quarter = newest_quarter()
    if file.exists() and pd.read_parquet(file, columns=["month"])["month"].max() >= pd.Timestamp(year, quarter * 3, 1):
        print("No new quarter of jobs by industry.")
        return False
    table = build_industries(year, quarter)
    check_industries(table)
    table.to_parquet(file, index=False)
    print(f"Updated {file.name}: {len(table):,} rows, latest month {table['month'].max():%B %Y}")
    return True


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
    if refresh_industries():
        REFRESHED.write_text(json.dumps({"refreshed": f"{today:%Y-%m-%d}"}) + "\n")
    if saved and all(saved[level].equals(tables[level]) for level in files):
        print("No new monthly data.")
        return
    for level, file in files.items():
        tables[level].to_parquet(file, index=False)
        print(f"Updated {file.name}: {len(tables[level]):,} rows, latest month {tables[level]['month'].max():%B %Y}")
    REFRESHED.write_text(json.dumps({"refreshed": f"{today:%Y-%m-%d}"}) + "\n")


if __name__ == "__main__":
    main(when_complete="--when-complete" in sys.argv[1:])
