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


def version(level):
    """Changes whenever the level's file is refreshed."""
    return (DATA / LEVELS[level]).stat().st_mtime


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
