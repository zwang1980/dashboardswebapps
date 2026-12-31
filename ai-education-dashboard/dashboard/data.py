"""Load the data files and work out rates and changes. A year is the one its school year ends in: 2024 is 2023–24."""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
FIRST_YEAR = 2010
US = "United States"
# Federal program codes (CIP). The data science and analytics codes were new in 2019–20.
FIELD_CODES = {"Artificial intelligence": ("11.0102",), "Data science and analytics": ("30.70", "30.71"),
               "Computer science": ("11.0101", "11.0701")}
FIELDS = ["All AI-related", *FIELD_CODES]
NEW_IN = {"Data science and analytics": 2020}
LEVELS = ["Associate", "Bachelor's", "Master's", "Doctorate"]
STATES = {code: name.replace("_", " ") for code, name in (pair.split(":") for pair in """
AL:Alabama AK:Alaska AZ:Arizona AR:Arkansas CA:California CO:Colorado CT:Connecticut DE:Delaware DC:District_of_Columbia
FL:Florida GA:Georgia HI:Hawaii ID:Idaho IL:Illinois IN:Indiana IA:Iowa KS:Kansas KY:Kentucky LA:Louisiana ME:Maine
MD:Maryland MA:Massachusetts MI:Michigan MN:Minnesota MS:Mississippi MO:Missouri MT:Montana NE:Nebraska NV:Nevada
NH:New_Hampshire NJ:New_Jersey NM:New_Mexico NY:New_York NC:North_Carolina ND:North_Dakota OH:Ohio OK:Oklahoma OR:Oregon
PA:Pennsylvania RI:Rhode_Island SC:South_Carolina SD:South_Dakota TN:Tennessee TX:Texas UT:Utah VT:Vermont VA:Virginia
WA:Washington WV:West_Virginia WI:Wisconsin WY:Wyoming""".split())}


def version(name):
    """Changes whenever the file is refreshed."""
    return (DATA / name).stat().st_mtime


def load():
    return pd.read_parquet(DATA / "states.parquet"), pd.read_parquet(DATA / "colleges.parquet")


def load_notes():
    """State guidance, high school courses and surveys, copied by hand with their sources."""
    return json.loads((DATA / "notes.json").read_text()), json.loads((DATA / "map.json").read_text())


def refresh_note():
    last = pd.Timestamp(json.loads((DATA / "refreshed.json").read_text())["refreshed"])
    return f"Degree figures come out once a year. Last refresh: {last:%b} {last.day}, {last.year}."


def school_year(year):
    return f"{year - 1}\u2013{year % 100:02d}"


def in_field(table, field):
    return table[table["field"].isin(list(FIELD_CODES) if field == FIELDS[0] else [field])]


def by_state(states, field):
    """Degrees with years down and states across, plus the United States."""
    years, codes = sorted(states["year"].unique()), list(STATES)
    wide = in_field(states, field).pivot_table(index="year", columns="state", values="degrees", aggfunc="sum")
    wide = wide.reindex(index=years, columns=codes).fillna(0).rename(columns=STATES)
    wide[US] = wide.sum(axis=1)
    return wide[wide.index >= NEW_IN.get(field, 0)].reindex(years)  # empty before the field had codes


def rates(states, field):
    """The field's degrees for every 1,000 degrees of any kind."""
    return by_state(states, field) / by_state(states, "All") * 1000


def by_level(states, field, area, year):
    t = in_field(states, field)
    t = t[(t["year"] == year) & (True if area == US else t["state"].map(STATES) == area)]
    return t.groupby("level")["degrees"].sum().reindex(LEVELS, fill_value=0)


def by_college(colleges, field, area):
    """Degrees with years down and colleges across. A college without graduates in a year has 0.

    Colleges in a state with the same name are campuses, or a college before and after a merger, so they are added up."""
    t = in_field(colleges, field)
    if area != US:
        t = t[t["state"].map(STATES) == area]
    label = t["college"].str.replace("-Main Campus", "") + (", " + t["state"] if area == US else "")
    wide = t.assign(label=label).pivot_table(index="year", columns="label", values="degrees", aggfunc="sum")
    wide = wide.reindex(sorted(colleges["year"].unique())).fillna(0)
    return wide[wide.index >= NEW_IN.get(field, 0)]


RANKINGS = ["Most degrees", "Most degrees added"]


def top10(wide, ranking, years, end):
    """Top 10 colleges in the year `end`, biggest first, or None when there is nothing to compare with."""
    if ranking == RANKINGS[0]:
        values = wide.loc[end]
    elif end - years not in wide.index:
        return None
    else:
        values = wide.loc[end] - wide.loc[end - years]
    values = values[values > 0]
    return values.sort_index().sort_values(ascending=False, kind="stable").head(10)


def shade_groups(values, count=5):
    """Sort places into groups of about the same size, lowest first. Equal figures always share a group."""
    edges = sorted(set(values.quantile([i / count for i in range(1, count)], interpolation="higher")) - {values.min()})
    return values.map(lambda v: sum(v >= e for e in edges))
