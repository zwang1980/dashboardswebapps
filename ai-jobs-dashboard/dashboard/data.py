"""Load the data files and work out shares, averages and rankings."""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
LEVELS = ["Low", "Moderate", "High", "Very high"]  # numbered 0 to 3 in the data
GROUPS = {"Very high": [3], "High or very high": [2, 3]}
WELL_COVERED = 0.85  # share of an area's jobs that BLS publishes by occupation
FILES = ["areas.parquet", "jobs.parquet", "occupations.parquet", "about.json"]


def ready():
    return all((DATA / f).exists() for f in FILES)


def version():
    """Changes whenever the data is refreshed."""
    return max((DATA / f).stat().st_mtime_ns for f in FILES)


def load():
    """(about, areas, jobs, occupations). `jobs` has a row for each area and occupation, with its exposure level."""
    areas = pd.read_parquet(DATA / "areas.parquet").set_index("area")
    occupations = pd.read_parquet(DATA / "occupations.parquet")
    jobs = pd.read_parquet(DATA / "jobs.parquet").merge(occupations[["code", "title", "level"]], on="code")
    return json.loads((DATA / "about.json").read_text()), areas, jobs, occupations


def load_map():
    """{state code: outline}, each a list of rings of (x, y) points."""
    shapes = json.loads((DATA / "states_map.json").read_text())
    return {code: [[tuple(map(float, point.split())) for point in ring.rstrip("Z").split("L")]
                   for ring in path.split("M") if ring] for code, path in shapes.items() if code != "US"}


def average_pay(rows):
    """Average yearly pay weighted by jobs. Occupations without a yearly figure are left out."""
    paid = rows.dropna(subset="pay")
    return (paid["pay"] * paid["jobs"]).sum() / paid["jobs"].sum() if len(paid) else None


def by_level(rows):
    """Jobs, share of jobs (%) and average pay at each exposure level of one area."""
    table = pd.DataFrame({"jobs": rows.groupby("level")["jobs"].sum().reindex(range(4), fill_value=0),
                          "pay": [average_pay(rows[rows["level"] == n]) for n in range(4)]})
    table["share"] = table["jobs"] / table["jobs"].sum() * 100
    return table.set_axis(LEVELS)


def compare(jobs, areas, group):
    """Every area's jobs in a group of exposure levels, and their share (%) of its rated jobs."""
    exposed = jobs[jobs["level"].isin(GROUPS[group])].groupby("area")["jobs"].sum()
    table = areas.assign(jobs=exposed.reindex(areas.index).fillna(0))
    table["share"] = table["jobs"] / table["rated"] * 100
    return table


def states_of(metro_name):
    """The states in a metro area's name: DC, VA, MD and WV for "Washington-Arlington-Alexandria, DC-VA-MD-WV"."""
    return metro_name.rsplit(", ", 1)[-1].split("-")


def rank(values, name):
    """(place, tied) of `name`, highest first. Areas that show the same rounded figure share a place."""
    shown = values.round(1)
    return int((shown > shown[name]).sum()) + 1, bool((shown == shown[name]).sum() > 1)


RANKINGS = ["Most jobs", "Highest average pay", "More common than in US"]
ENOUGH = 0.0005  # of an area's jobs, so that a tiny occupation does not top the last two rankings


def top_occupations(rows, us_rows, ranking):
    """Top 10 occupations of an area. `us_rows` are the same occupations nationally, and both have a `share` of all jobs."""
    rows = rows.set_index("title")
    if ranking == "Most jobs":
        values = rows["jobs"]
    else:
        rows = rows[rows["share"] >= ENOUGH * 100]
        values = rows["pay"] if ranking == "Highest average pay" else rows["share"] / us_rows.set_index("title")["share"].reindex(rows.index)
        values = values[values > 1]
    return values.dropna().sort_values(ascending=False, kind="stable").head(10)


OUTLOOKS = ["Most jobs added", "Most jobs lost", "Fastest growing (%)", "Fastest shrinking (%)"]


def outlook(occupations):
    """Projected US change (%) at each exposure level, and for every occupation together."""
    totals = occupations.groupby("level")[["jobs", "future"]].sum()
    everyone = totals.sum()
    return ((totals["future"] / totals["jobs"] - 1) * 100).reindex(range(4)).set_axis(LEVELS), (everyone["future"] / everyone["jobs"] - 1) * 100


def top_outlook(occupations, ranking):
    t = occupations.dropna(subset=["jobs", "future"]).set_index("title")
    values = t["change"] if ranking.endswith("(%)") else t["future"] - t["jobs"]
    losses = ranking in ("Most jobs lost", "Fastest shrinking (%)")
    values = values[values < 0] if losses else values[values > 0]
    return values.sort_values(ascending=losses, kind="stable").head(10)


def shade_groups(values, count=5):
    """Sort places into groups of about the same size, lowest first. Equal figures always share a group."""
    edges = sorted(set(values.quantile([i / count for i in range(1, count)], interpolation="higher")))
    return values.map(lambda v: sum(v >= e for e in edges))
