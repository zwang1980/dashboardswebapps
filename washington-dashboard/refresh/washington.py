"""Refresh data/metro.parquet, part.parquet, county.parquet and industries.parquet. Run from this folder:  python -m refresh.washington

Needs a free BLS key in the BLS_API_KEY environment variable. Add --when-complete to stop unless the metro and county
figures and Virginia's sales tax all have a new month. GitHub does this every weekday, so the data is refreshed once a month.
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

METRO = "Washington Metro Area"
DC, MARYLAND, VIRGINIA = PARTS = ("District of Columbia", "Suburban Maryland", "Northern Virginia")

LABOR_FORCE = {"unemployment_rate": "03", "unemployed": "04", "employed": "05", "labor_force": "06"}
# BLS codes. Northern Virginia is the Arlington-Alexandria-Reston division, which includes Jefferson County, West Virginia.
# BLS has no figures for the Maryland side as one place, because it puts Charles and Prince George's counties with DC:
#   labor force   the four Maryland counties added up
#   jobs          the metro area minus the other two parts
#   hours         Montgomery and Frederick counties, which are a division of their own
LAUS = {METRO: "LAUMT1147900000000", DC: "LAUST1100000000000", VIRGINIA: "LAUDV5111694000000"}
CES = {METRO: "SMU1147900", DC: "SMU1100000", VIRGINIA: "SMU5111694"}
HOURS = CES | {MARYLAND: "SMU2423224"}
# The metro area itself has no FHFA index, only its divisions
HOUSE_PRICES = {DC: "DC", MARYLAND: "23224", VIRGINIA: "11694", "United States": "USA"}

# These add up to all jobs
SECTORS = {
    "15": "Mining, logging and construction", "30": "Manufacturing", "41": "Wholesale trade", "42": "Retail trade",
    "43": "Transportation, warehousing and utilities", "50": "Information", "55": "Financial activities",
    "60": "Professional and business services", "65": "Private education and health services",
    "70": "Leisure and hospitality", "80": "Other services", "90": "Government",
}
SPLITS = {
    "60": {"6054": "Professional, scientific and technical services", "6055": "Company management",
           "6056": "Administrative and waste services"},
    "65": {"6561": "Private education", "6562": "Health care and social assistance"},
    "70": {"7071": "Arts, entertainment and recreation", "7072": "Hotels and restaurants"},
    "90": {"9091": "Federal government", "rest": "State and local government"},
}
# Not published, but it is what the rest of the sector leaves. BLS counts most of DC's government as state government in the
# metro area's figures and does not show it for DC, so state and local government only make sense together.
LEFT_OVER = {"rest": ("90", ["9091"])}
DC_LEFT_OVER = LEFT_OVER | {"6055": ("60", ["6054", "6056"])}
# Used for the top 10. Adds up to all jobs too.
DETAILED = {k: v for code, name in SECTORS.items() for k, v in SPLITS.get(code, {code: name}).items()}


def localities():
    return pd.read_csv(DATA / "localities.csv", dtype=str)


def virginia_fips():
    """{name in the sales tax files: three-digit code}"""
    return {p.name.removesuffix(", VA").lower(): p.fips[2:] for p in localities().itertuples() if p.fips.startswith("51")}


def left_over(area):
    return DC_LEFT_OVER if area == DC else LEFT_OVER


def bls_series():
    """[(level, area, measure, group, item, scale, series id)]"""
    rows = []
    for measure, code in LABOR_FORCE.items():
        rows += [("metro" if area == METRO else "part", area, measure, "Total", "Total", 1, i + code) for area, i in LAUS.items()]
        rows += [("county", p.name, measure, "Total", "Total", 1, f"LAUCN{p.fips}00000000{code}") for p in localities().itertuples()]
    rows += [("metro" if area == METRO else "part", area, "hours", "Total", "Total", 1, f"{i}0500000002") for area, i in HOURS.items()]
    for area, i in CES.items():
        level = "metro" if area == METRO else "part"
        rows.append((level, area, "jobs", "Total", "All industries", 1000, f"{i}0000000001"))
        rows += [(level, area, "jobs", group, item, 1000, f"{i}{code:0<8}01")
                 for group, items in (("Sector", SECTORS), ("Detailed industry", DETAILED)) for code, item in items.items()
                 if code not in left_over(area)]
    return rows


def left_over_rows(series):
    """[(level, area, measure, group, item, month, jobs)] for the industries that BLS does not publish"""
    rows = []
    for area, prefix in CES.items():
        level = "metro" if area == METRO else "part"
        for code, (sector, others) in left_over(area).items():
            for month, value in series[f"{prefix}{sector:0<8}01"].items():
                parts = [series[f"{prefix}{other:0<8}01"].get(month) for other in others]
                if value is not None and None not in parts:
                    rows.append((level, area, "jobs", "Detailed industry", DETAILED[code], month, round((value - sum(parts)) * 1000, 1)))
    return rows


def up_to_common_month(table):
    """DC's figures come out with the states', ahead of the other counties'. Stop every place at the newest month they all have."""
    bls_only = table[table["measure"].isin([*LABOR_FORCE, "hours", "jobs"])].dropna(subset="value")
    common = bls_only.groupby(["measure", "area"])["month"].max().groupby("measure").min()
    return table[~(table["month"] > table["measure"].map(common).fillna("9999"))]


KEYS = ["measure", "group", "item", "month"]


def maryland(table):
    """The Maryland side's labor force and jobs, worked out from places that BLS does publish."""
    places = localities()
    counties = table[table["area"].isin(places.loc[places["part"] == MARYLAND, "name"])]
    size = (places["part"] == MARYLAND).sum()
    people = counties[counties["measure"].isin(["unemployed", "employed", "labor_force"])]
    people = people.pivot_table(index="month", columns="measure", values="value", aggfunc=lambda v: v.sum(min_count=size))
    people["unemployment_rate"] = (people["unemployed"] / people["labor_force"] * 100).round(1)
    labor = people.reset_index().melt("month", var_name="measure", value_name="value").assign(group="Total", item="Total")
    jobs = table[table["measure"] == "jobs"].pivot(index=KEYS, columns="area", values="value")
    jobs = (jobs[METRO] - jobs[DC] - jobs[VIRGINIA]).rename("value").round(1).reset_index()
    return pd.concat([labor, jobs]).assign(level="part", area=MARYLAND)


def build(series, tax, prices):
    """{level: table}"""
    rows = [(level, area, measure, group, item, month, None if value is None else round(value * scale, 1))
            for level, area, measure, group, item, scale, i in bls_series() for month, value in series[i].items()]
    rows += left_over_rows(series)
    names = {p.fips[2:]: p.name for p in localities().itertuples() if p.fips.startswith("51")}
    rows += [("county", names[fips], "sales_tax", "Total", "Total", month, round(value, 2))
             for fips, months in tax.items() for month, value in months.items()]
    # A month where any place is missing would make the total too low, so it stays out.
    complete = set.intersection(*(set(tax[fips]) for fips in names))
    rows += [("part", VIRGINIA, "sales_tax", "Total", "Total", month, round(sum(tax[fips][month] for fips in names), 2)) for month in complete]
    for item, place in HOUSE_PRICES.items():
        for m, v in prices[place].items():
            if item != "United States":
                rows += [("metro", METRO, "house_prices", "Total", item, m, v), ("part", item, "house_prices", "Total", "Area", m, v)]
            else:
                rows += [("metro" if area == METRO else "part", area, "house_prices", "Total", item, m, v) for area in (METRO, *PARTS)]
    table = pd.DataFrame(rows, columns=["level", "area", "measure", "group", "item", "month", "value"])
    table["value"] = table["value"].astype(float)
    table = up_to_common_month(table)
    table = pd.concat([table, maryland(table)], ignore_index=True)
    table = table[table["month"] >= f"{FIRST_YEAR}-01"]
    table["month"] = pd.to_datetime(table["month"], format="%Y-%m")
    table = table.sort_values(["level", "area", "measure", "group", "item", "month"])
    return {level: t.drop(columns="level").reset_index(drop=True) for level, t in table.groupby("level")}


def newest_quarter():
    """(year, quarter) of the newest quarterly count of jobs"""
    year = datetime.now().year
    months = bls.fetch(["ENU1100110010"], year - 1, year)["ENU1100110010"]
    newest = max(m for m, v in months.items() if v is not None)
    return int(newest[:4]), int(newest[5:]) // 3


def build_industries(year, quarter):
    """Jobs by industry in each county and city, from the quarterly count."""
    counties = dict(zip(localities()["name"], localities()["fips"]))
    rows = industries.sector_rows(counties, FIRST_YEAR, year) + industries.detail_rows(counties, year, quarter)
    table = pd.DataFrame(rows, columns=["area", "group", "item", "month", "value"])
    table["month"] = pd.to_datetime(table["month"], format="%Y-%m")
    table["value"] = table["value"].astype("float32")
    return table.sort_values(["area", "group", "item", "month"], ignore_index=True)


def check_industries(table):
    newest = table["month"].max()
    now = table[table["month"] == newest]
    total = now[now["group"] == "Total"].set_index("area")["value"]
    if total.isna().any() or len(total) != len(localities()):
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
    expected = {"metro": {METRO}, "part": set(PARTS), "county": set(localities()["name"])}
    with_tax = {"part": {VIRGINIA}, "county": {n for n in expected["county"] if n.endswith(", VA")}}
    for level, table in tables.items():
        there = table.dropna(subset="value")
        measures = set(LABOR_FORCE) | ({"sales_tax"} if level in with_tax else set()) | ({"hours", "jobs", "house_prices"} if level != "county" else set())
        if set(there["measure"]) != measures:
            raise ValueError(f"{level}: has {sorted(set(there['measure']))}, expected {sorted(measures)}")
        for measure, t in there.groupby("measure"):
            low, high = LIMITS[measure]
            if t["value"].min() < low or t["value"].max() > high:
                raise ValueError(f"{level} {measure}: a value outside {low} to {high}")
            if set(t["area"]) != (with_tax if measure == "sales_tax" else expected)[level]:
                raise ValueError(f"{level} {measure}: some areas are missing")
            newest = t.groupby(["area", "group", "item"])["month"].max()
            if newest.nunique() > 1:
                raise ValueError(f"{level} {measure}: only part of the newest month has arrived")
        # The labor force is everyone employed plus everyone unemployed
        parts = there[there["measure"].isin(LABOR_FORCE)].pivot_table(index=["area", "month"], columns="measure", values="value")
        gap = (parts["employed"] + parts["unemployed"] - parts["labor_force"]).abs().max()
        if gap > 5:
            raise ValueError(f"{level}: employment and unemployment miss the labor force by {gap:,.0f}")
    for level in ("metro", "part"):
        jobs = tables[level][tables[level]["measure"] == "jobs"]
        sums = jobs.pivot_table(index=["area", "month"], columns="group", values="value", aggfunc="sum")
        last = sums.groupby("area").tail(1)
        for group in last.columns.drop("Total"):
            if (last[group] - last["Total"]).abs().max() > 2000:  # each published figure is rounded to 100 jobs
                raise ValueError(f"{level}: jobs by {group.lower()} do not add up to all jobs")
    # The newest metro figure can be revised before the counties' are, so allow a little difference
    def people(level):
        t = tables[level]
        return t[t["measure"] == "labor_force"].groupby("month")["value"].sum(min_count=1)
    for level in ("part", "county"):
        gap = ((people(level) / people("metro") - 1).abs() * 100).max()
        if gap > 0.5:
            raise ValueError(f"{level}: the labor force differs from the metro area's by {gap:.1f}%")


# What has to have a new month before a refresh. House prices and county industries are quarterly, so they come along
# when they are ready.
FIRST_LOOK = {"metro": LAUS[METRO] + "03", "Maryland counties": "LAUCN240310000000003", "Virginia counties": "LAUCN510590000000003"}


def waiting_for(saved, series, tax):
    """What has no newer month than the saved tables."""
    def newest(measure):
        t = saved["part"]
        return f"{t[t['measure'] == measure].dropna(subset='value')['month'].max():%Y-%m}"
    out = [name for name, i in FIRST_LOOK.items()
           if max(m for m, v in series[i].items() if v is not None) <= newest("unemployment_rate")]
    if max(m for months in tax.values() for m in months) <= newest("sales_tax"):
        out.append("sales tax")
    return out


def refresh_industries():
    """Only when a new quarter is out. True if there was one."""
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
    files = {level: DATA / f"{level}.parquet" for level in ("metro", "part", "county")}
    saved = {level: pd.read_parquet(f) for level, f in files.items()} if all(f.exists() for f in files.values()) else None
    if when_complete and saved:
        waiting = waiting_for(saved, bls.fetch(FIRST_LOOK.values(), today.year - 1, today.year),
                              sales_tax.fetch_all(today.year - 1, virginia_fips()))
        if waiting:
            print("No refresh yet. Waiting for a new month of: " + ", ".join(waiting))
            return
    tables = build(bls.fetch([row[-1] for row in bls_series()], FIRST_YEAR, today.year),
                   sales_tax.fetch_all(FIRST_YEAR, virginia_fips()), house_prices.fetch_all(HOUSE_PRICES.values()))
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
