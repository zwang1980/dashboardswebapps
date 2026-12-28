"""Load a level's data file and work out changes. Nothing in here is specific to one level.

Every level uses the same columns: area, measure, group, item, adjusted, month, value.
"""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"

# Add a level by writing its file. Levels without a file are not offered in the app.
LEVELS = {
    "National": "national.parquet",
    "State": "state.parquet",
    "Metro area": "metro.parquet",
    "County": "county.parquet",
}


def available_levels():
    return [name for name, file in LEVELS.items() if (DATA / file).exists()]


def load(level):
    return pd.read_parquet(DATA / LEVELS[level])


def refresh_note(level, newest, today):
    """When the data was last refreshed and when the next refresh is due, or None for a level that does not say.

    The refresh waits for every release, so it is due on the latest date in that month's row of the release calendar.
    """
    file = DATA / LEVELS[level]
    refreshed, calendar = file.with_suffix(".json"), file.with_name(file.stem + "_releases.csv")
    if not refreshed.exists():
        return None
    last = pd.Timestamp(json.loads(refreshed.read_text())["refreshed"])
    dates = pd.read_csv(calendar, index_col="month", parse_dates=["jobs", "prices", "openings"]) if calendar.exists() else pd.DataFrame()
    month = f"{newest + pd.DateOffset(months=1):%Y-%m}"
    if month not in dates.index:  # BLS has not announced the dates yet, or they still need adding to the calendar
        due = f"mid-{newest + pd.DateOffset(months=2):%B %Y}"
    else:
        day = dates.loc[month].max()
        due = f"{day:%b} {day.day}, {day.year}" if today <= day else "as soon as all the new data is out"
    return f"Data is refreshed once a month. Last refresh: {last:%b} {last.day}, {last.year}. Next refresh: {due}."


class Area:
    """One area's data, seen through the seasonal adjustment choice."""

    def __init__(self, table, name, adjusted=True):
        self.name, self.adjusted = name, adjusted
        self.table = table[table["area"] == name]
        self._used = {}

    def has(self, measure, group=None):
        t = self.table
        found = t["measure"] == measure
        return bool((found & (t["group"] == group)).any() if group else found.any())

    def groups(self, measure):
        return list(self.table.loc[self.table["measure"] == measure, "group"].unique())

    def get(self, measure, group):
        """Months down, items across. Falls back to the other kind when only one is published."""
        t = self.table[(self.table["measure"] == measure) & (self.table["group"] == group)]
        kinds = set(t["adjusted"])
        used = self.adjusted if self.adjusted in kinds else not self.adjusted
        wide = t[t["adjusted"] == used].pivot(index="month", columns="item", values="value")
        wide = wide.asfreq("MS")  # missing months stay as gaps instead of being bridged
        wide.attrs["adjusted"] = used
        return wide


def change(wide, months):
    return wide - wide.shift(months)


def percent_change(wide, months):
    return (wide / wide.shift(months) - 1) * 100


def window(wide, start, end):
    return wide.loc[start:end]


def last_value(series):
    """(month, value) of the last published figure, or (None, None)."""
    series = series.dropna()
    return (series.index[-1], series.iloc[-1]) if len(series) else (None, None)


RANKINGS = {
    "Most jobs added": (False, "gain"),
    "Most jobs lost": (True, "loss"),
    "Fastest growing (%)": (False, "gain_pct"),
    "Fastest shrinking (%)": (True, "loss_pct"),
    "Largest employers": (False, "level"),
}


def top10(jobs, ranking, months, end):
    """Top 10 industries at the last month up to `end`. Returns (month, values), biggest first."""
    ascending, kind = RANKINGS[ranking]
    month = jobs.loc[:end].dropna(how="all").index[-1]
    if kind == "level":
        values = jobs.loc[month]
    else:
        values = (percent_change if kind.endswith("pct") else change)(jobs, months).loc[month]
        values = values[values < 0] if ascending else values[values > 0]
    return month, values.dropna().sort_values(ascending=ascending, kind="stable").head(10)
