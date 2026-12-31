"""Download degree counts from IPEDS and rewrite data/.  Run from this folder:

    python -m refresh.ipeds [folder that keeps the downloads]

Each fall NCES publishes one more school year. The script tries the year after the newest one saved, and also replaces
the older years, because the newest year is provisional and gets revised. The downloads are about 150 MB.
"""
import datetime
import json
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from dashboard.data import DATA, FIELD_CODES, FIRST_YEAR, STATES

SITE = "https://nces.ed.gov/ipeds/datacenter/data/"
LEVELS = {3: "Associate", 5: "Bachelor's", 7: "Master's", 17: "Doctorate", 18: "Doctorate", 19: "Doctorate"}


def download(folder, name):
    path = folder / f"{name}.zip"
    if not path.exists():
        with urllib.request.urlopen(SITE + path.name, timeout=300) as response:
            path.write_bytes(response.read())
    return path


def read(path, columns):
    """The csv file in a download. When there are two, the one ending in _rv has the revised figures."""
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        with archive.open(max(names, key=lambda n: "_rv" in n.lower())) as raw:
            table = pd.read_csv(raw, encoding="latin-1", dtype=str)
    table.columns = [c.removeprefix("ï»¿").strip(' "').upper() for c in table.columns]
    return table[columns]


def field_of(code):
    return next((name for name, starts in FIELD_CODES.items() if code.startswith(starts)), None)


def degrees(table):
    """Degrees by college, field and level, counting each graduate's first major only. "All" is every field there is."""
    table = table[(table["MAJORNUM"].str.strip() == "1") & table["AWLEVEL"].astype(int).isin(list(LEVELS))]
    codes = table["CIPCODE"].str.strip()
    fields = codes.map({c: "All" if c == "99" else field_of(c) for c in codes.unique()})
    table = table.assign(field=fields, level=table["AWLEVEL"].astype(int).map(LEVELS), degrees=table["CTOTALT"].fillna("0").astype(int))
    return table.dropna(subset="field").groupby(["UNITID", "field", "level"], as_index=False)["degrees"].sum()


def one_year(folder, year):
    """The year's degrees with each college's name and state, or None when the year is not out yet."""
    try:
        paths = download(folder, f"C{year}_A"), download(folder, f"HD{year}")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    counts = degrees(read(paths[0], ["UNITID", "CIPCODE", "MAJORNUM", "AWLEVEL", "CTOTALT"]))
    colleges = read(paths[1], ["UNITID", "INSTNM", "STABBR"]).rename(columns={"INSTNM": "college", "STABBR": "state"})
    joined = counts.merge(colleges, on="UNITID", how="left", validate="many_to_one")
    if joined["state"].isna().any():
        raise ValueError(f"{year}: some colleges are missing from the directory")
    return joined[joined["state"].isin(list(STATES))].assign(year=year)


def check(states, colleges):
    """Stop before saving when a download looks incomplete."""
    everything = states[states["field"] == "All"].groupby(["year", "state"])["degrees"].sum().unstack()
    if everything.isna().any(axis=None) or (everything <= 0).any(axis=None):
        raise ValueError("A state has no degrees in some year")
    total = everything.sum(axis=1)
    if (total.pct_change().abs() > 0.1).any():
        raise ValueError("The number of degrees changed by more than 10% in a year")
    if sorted(total.index) != list(range(FIRST_YEAR, total.index.max() + 1)):
        raise ValueError("A year is missing")
    listed = states[states["field"] != "All"].groupby(["year", "field"])["degrees"].sum()
    if not listed.equals(colleges.groupby(["year", "field"])["degrees"].sum()):
        raise ValueError("The colleges do not add up to the states")


def main(folder):
    newest = pd.read_parquet(DATA / "states.parquet")["year"].max() if (DATA / "states.parquet").exists() else 2024
    with ThreadPoolExecutor(3) as pool:
        years = [t for t in pool.map(lambda y: one_year(folder, y), range(FIRST_YEAR, newest + 2)) if t is not None]
    table = pd.concat(years)
    states = table.groupby(["year", "state", "field", "level"], as_index=False)["degrees"].sum()
    listed = table[(table["field"] != "All") & (table["degrees"] > 0)]
    names = table.sort_values("year").drop_duplicates("UNITID", keep="last").set_index("UNITID")["college"]
    colleges = listed.groupby(["year", "UNITID", "state", "field"], as_index=False)["degrees"].sum()
    colleges.insert(2, "college", colleges["UNITID"].map(names))
    colleges = colleges.rename(columns={"UNITID": "id"})
    check(states, colleges)
    states.to_parquet(DATA / "states.parquet", index=False)
    colleges.to_parquet(DATA / "colleges.parquet", index=False)
    (DATA / "refreshed.json").write_text(json.dumps({"refreshed": datetime.date.today().isoformat()}))
    print(f"Saved {states['year'].min()} to {states['year'].max()}: {colleges['id'].nunique()} colleges")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp()))
