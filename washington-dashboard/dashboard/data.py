"""Load a level's data file and work out changes.

Every level uses the same columns: area, measure, group, item, month, value. Nothing is seasonally adjusted, because BLS
publishes the metro area, its parts and its counties that way.
"""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
LEVELS = {"Metro area": "metro.parquet", "DC, MD and VA": "part.parquet", "County": "county.parquet"}
QUARTERLY = {"house_prices"}


def load(level):
    return pd.read_parquet(DATA / LEVELS[level])


def load_industries():
    """Jobs by industry from the quarterly count, for counties and cities. Hidden figures are empty."""
    return pd.read_parquet(DATA / "industries.parquet")


def load_map():
    """The outline of every county and city, and a table with each one's code, name and part of the metro area."""
    return json.loads((DATA / "map.json").read_text()), pd.read_csv(DATA / "localities.csv", dtype=str)


def version(name):
    """Changes whenever the level's file, or the named file, is refreshed."""
    return (DATA / LEVELS.get(name, name)).stat().st_mtime


def refresh_note():
    last = pd.Timestamp(json.loads((DATA / "refreshed.json").read_text())["refreshed"])
    return f"Data is refreshed once a month, when all the new figures are out. Last refresh: {last:%b} {last.day}, {last.year}."


def largest(table):
    """The area with the most people in the labor force, shown first."""
    t = table[table["measure"] == "labor_force"].dropna(subset="value")
    return t.loc[t["month"] == t["month"].max()].set_index("area")["value"].idxmax()


class Area:
    """One area's data."""

    def __init__(self, table, name):
        self.name = name
        self.table = table[table["area"] == name]

    def has(self, measure):
        return bool((self.table["measure"] == measure).any())

    def get(self, measure, group="Total"):
        """Months down, items across."""
        t = self.table[(self.table["measure"] == measure) & (self.table["group"] == group)]
        wide = t.pivot(index="month", columns="item", values="value")
        return wide.asfreq("QS" if measure in QUARTERLY else "MS")  # missing months stay as gaps instead of being bridged

    def one(self, measure):
        """A measure with a single item, as one column."""
        return self.get(measure)["Total"].rename(self.name)


class Jobs:
    """An area's jobs by industry. The monthly survey covers the metro area and its parts and is current. Counties and
    cities come from the quarterly count, which is about five months behind."""

    def __init__(self, area, industries):
        self.area, self.quarterly = area, not area.has("jobs")
        self.count = industries[industries["area"] == area.name]

    def get(self, group):
        """Months down, industries across. `attrs` says whether it is the quarterly count."""
        if self.quarterly:
            t = self.count[self.count["group"] == group]
            wide = t.pivot(index="month", columns="item", values="value").astype(float).asfreq("MS")
        else:
            wide = self.area.get("jobs", group)
        wide.attrs["quarterly"] = self.quarterly
        return wide


RANKINGS = ["Most jobs", "Most jobs added", "Most jobs lost", "Fastest growing (%)", "Fastest shrinking (%)"]
ENOUGH_JOBS = 50  # for the two rankings in percent, so an industry going from 3 jobs to 6 does not come first


def top10(jobs, ranking, months, end):
    """Top 10 industries at the last month up to `end`. Returns (month, values), biggest first."""
    month = jobs.loc[:end].dropna(how="all").index[-1]
    if ranking == "Most jobs":
        values = jobs.loc[month]
    elif ranking.endswith("(%)"):
        values = percent_change(jobs, months).loc[month].where(jobs.shift(months).loc[month] >= ENOUGH_JOBS)
    else:
        values = change(jobs, months).loc[month]
    losses = ranking in ("Most jobs lost", "Fastest shrinking (%)")
    if ranking != "Most jobs":
        values = values[values < 0] if losses else values[values > 0]
    return month, values.dropna().sort_values(ascending=losses, kind="stable").head(10)


def shade_groups(values, count=5):
    """Sort places into groups of about the same size, lowest first. Equal figures always share a group."""
    edges = sorted(set(values.quantile([i / count for i in range(1, count)], interpolation="higher")))
    return values.map(lambda v: sum(v >= e for e in edges))


def change(wide, periods):
    return wide - wide.shift(periods)


def percent_change(wide, periods):
    return (wide / wide.shift(periods) - 1) * 100


def window(wide, start, end):
    return wide.loc[start:end]


def last_value(series):
    """(month, value) of the last published figure, or (None, None)."""
    series = series.dropna()
    return (series.index[-1], series.iloc[-1]) if len(series) else (None, None)
