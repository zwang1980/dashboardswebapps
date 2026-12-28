"""Load a level's data file and work out changes.

Every level uses the same columns: area, measure, group, item, adjusted, month, value.
"""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
LEVELS = {"State": "state.parquet", "MSA": "metro.parquet", "County": "county.parquet"}
QUARTERLY = {"house_prices"}


def load(level):
    return pd.read_parquet(DATA / LEVELS[level])


def load_industries():
    """Jobs by industry from the quarterly count, for every level. Hidden figures are empty."""
    return pd.read_parquet(DATA / "industries.parquet")


def load_map():
    """The outline of every county and city, and a table with each one's code, name and metro area."""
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
    """One area's data, seen through the seasonal adjustment choice."""

    def __init__(self, table, name, adjusted=False):
        self.name, self.adjusted = name, adjusted
        self.table = table[table["area"] == name]

    def has(self, measure):
        return bool((self.table["measure"] == measure).any())

    def get(self, measure, group="Total"):
        """Months down, items across. Falls back to the other kind when only one is published."""
        t = self.table[(self.table["measure"] == measure) & (self.table["group"] == group)]
        kinds = set(t["adjusted"])
        used = self.adjusted if self.adjusted in kinds else not self.adjusted
        wide = t[t["adjusted"] == used].pivot(index="month", columns="item", values="value")
        wide = wide.asfreq("QS" if measure in QUARTERLY else "MS")  # missing months stay as gaps instead of being bridged
        wide.attrs["adjusted"] = used
        return wide

    def one(self, measure):
        """A measure with a single item, as one column."""
        return self.get(measure)["Total"].rename(self.name)


class Jobs:
    """An area's jobs by industry, from the best source there is.

    The monthly survey covers the state and the larger metro areas and is current. Everything else comes from the
    quarterly count, which is about five months behind: all counties, the smaller metro areas, and detailed industries.
    """

    def __init__(self, area, level, industries):
        self.area = area
        self.count = industries[(industries["area"] == area.name) & (industries["level"] == {"MSA": "metro"}.get(level, level.lower()))]
        self.surveyed = bool(((area.table["measure"] == "jobs") & (area.table["group"] == "Sector")).any())

    def get(self, group):
        """Months down, industries across. `attrs` says whether it is adjusted and whether it is the quarterly count."""
        table = self.area.table
        if self.surveyed and bool(((table["measure"] == "jobs") & (table["group"] == group)).any()):
            wide = self.area.get("jobs", group)
            wide.attrs["quarterly"] = False
            return wide
        t = self.count[self.count["group"] == group]
        wide = t.pivot(index="month", columns="item", values="value").astype(float).asfreq("MS")
        wide.attrs.update(adjusted=False, quarterly=True)
        return wide

    def groups(self):
        """The levels of detail there are, most detailed first."""
        there = set(self.count["group"]) | set(self.area.table.loc[self.area.table["measure"] == "jobs", "group"])
        return [g for g in ("Detailed industry", "Sector") if g in there]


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
