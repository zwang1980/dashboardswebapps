"""Rebuild the data files from the yearly BLS downloads. Run from this folder:

    python -m refresh.occupations FOLDER

FOLDER holds these files, downloaded in a browser because BLS blocks scripts:
    https://www.bls.gov/emp/ind-occ-matrix/ai-exposure-categories.xlsx
    https://www.bls.gov/oes/special-requests/oesm25nat.zip
    https://www.bls.gov/oes/special-requests/oesm25st.zip
    https://www.bls.gov/oes/special-requests/oesm25ma.zip
The "25" is the year. The script reads whichever year it finds, and needs openpyxl.
"""
import io
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

OUT = Path(__file__).resolve().parent.parent / "data"
LEVELS = ["Low", "Moderate", "High", "Very high"]
LEAST = {"us": 0.95, "state": 0.7}  # share of an area's jobs that must have a rating, or the refresh stops
SOC = re.compile(r"\d\d-\d{4}")


def find(folder, pattern):
    found = [p for p in folder.rglob("*") if re.search(pattern, p.name.lower())]
    if len(found) != 1:
        raise SystemExit(f"Expected one file matching {pattern!r} in {folder}, found {[p.name for p in found]}")
    return found[0]


def number(value):
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        return None


def read_exposure(path):
    """{code: {title, level, jobs, future, change, pay}}. Jobs are in thousands."""
    rows = load_workbook(path, read_only=True, data_only=True).worksheets[0].values
    head = None
    out = {}
    for row in rows:
        cells = ["" if c is None else str(c).strip() for c in row]
        if head is None:
            low = [c.lower() for c in cells]
            if any("exposure" in c for c in low) and any(re.match(r"employment, 20\d\d", c) for c in low):
                jobs = [i for i, c in enumerate(low) if re.match(r"employment, 20\d\d", c)]
                head = {
                    "code": next(i for i, c in enumerate(low) if "code" in c),
                    "title": next(i for i, c in enumerate(low) if "title" in c),
                    "jobs": jobs[0], "future": jobs[1],
                    "change": next(i for i, c in enumerate(low) if "change" in c and "percent" in c),
                    "pay": next(i for i, c in enumerate(low) if "median" in c and "wage" in c),
                    "level": next(i for i, c in enumerate(low) if "exposure" in c),
                }
                years = [re.search(r"20\d\d", low[i]).group() for i in jobs]
                print("Exposure file columns:", {k: cells[i] for k, i in head.items()})
            continue
        if not SOC.fullmatch(cells[head["code"]]) or cells[head["level"]] not in LEVELS:
            continue
        code = cells[head["code"]]
        if code in out:
            raise SystemExit(f"{code} is listed twice in the exposure file")
        out[code] = {k: number(row[head[k]]) for k in ("jobs", "future", "change", "pay")} | {
            "title": re.sub(r"\[\d+\]|\s+$", "", cells[head["title"]]), "level": LEVELS.index(cells[head["level"]]),
            # the best paid occupations read ">=239,200", the most BLS reports
            "pay": number(re.sub(r"[^\d.]", "", cells[head["pay"]])), "top": bool(re.match("[>≥]", cells[head["pay"]]))}
    return out, years


def read_wages(path):
    """Rows of an OEWS workbook as dictionaries with lower-case column names."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".xlsx") and not re.search(r"field|desc|bos_|~\$", n.lower())]
        for name in names:
            rows = load_workbook(io.BytesIO(z.read(name)), read_only=True, data_only=True).worksheets[0].values
            head = [str(c).strip().lower() for c in next(rows)]
            if "occ_code" not in head:
                continue
            for row in rows:
                yield dict(zip(head, row))


def rate(code, exposure):
    """Exposure level for an OEWS code. OEWS reports some occupations only as a group ending in 0; use the group's
    level when every member has the same one. Returns None when there is no single answer."""
    if code in exposure:
        return exposure[code]["level"]
    stem = code[:6] if code.endswith("0") else None
    levels = {v["level"] for k, v in exposure.items() if stem and k.startswith(stem)}
    if not levels:  # a detailed OEWS code whose projection covers the whole group
        parent = code[:6] + "0"
        return exposure[parent]["level"] if parent in exposure else None
    return levels.pop() if len(levels) == 1 else None


def main(folder, out=OUT, least=LEAST):
    exposure, years = read_exposure(find(folder, r"exposure.*\.xlsx$"))
    print(f"{len(exposure)} rated occupations:", Counter(LEVELS[v["level"]] for v in exposure.values()))
    titles = {code: (v["title"], v["level"]) for code, v in exposure.items()}
    unrated, areas, jobs, periods = Counter(), {}, [], set()
    for kind, pattern in (("us", "nat"), ("state", "st"), ("metro", "ma")):
        path = find(folder, rf"oesm\d\d{pattern}.*\.zip$")
        periods.add("20" + re.search(r"oesm(\d\d)", path.name.lower()).group(1))
        for row in read_wages(path):
            if str(row.get("i_group") or "cross-industry").strip() != "cross-industry":
                continue
            if kind != "us" and str(row["area_type"]).strip() != {"state": "2", "metro": "4"}[kind]:
                continue  # territories and areas outside metro areas
            state = str(row.get("prim_state") or "").strip()
            area = {"us": "US", "state": state}.get(kind) or str(row["area"]).strip()
            group, count = str(row["o_group"]).strip().lower(), number(row["tot_emp"])
            if group == "total":
                areas[area] = {"area": area, "kind": kind, "name": "United States" if kind == "us" else str(row["area_title"]).strip(),
                               "total": count}
            elif group == "detailed":
                code, level = str(row["occ_code"]).strip(), rate(str(row["occ_code"]).strip(), exposure)
                if level is None:
                    if kind == "us":
                        unrated[f"{code} {row['occ_title']}"] += count or 0
                    continue
                titles.setdefault(code, (str(row["occ_title"]).strip(), level))
                if count:
                    jobs.append((area, code, count, number(row["a_mean"])))
    if len(periods) != 1:
        raise SystemExit(f"The jobs and pay files are for different years: {sorted(periods)}")
    print("US occupations with no single exposure level:", dict(unrated))
    jobs = pd.DataFrame(jobs, columns=["area", "code", "jobs", "pay"])
    if jobs.duplicated(["area", "code"]).any():
        raise SystemExit("An occupation is listed twice in the same area")
    areas = pd.DataFrame(areas.values())
    areas["rated"] = areas["area"].map(jobs.groupby("area")["jobs"].sum()).fillna(0)
    for kind, table in areas.groupby("kind"):
        part = (table["rated"] / table["total"]).set_axis(table["name"])
        print(f"{kind}: {len(part)} areas, rated jobs from {part.min():.1%} ({part.idxmin()}) to {part.max():.1%}, middle {part.median():.1%}")
        if part.min() < least.get(kind, 0) or part.max() > 1.02:
            raise SystemExit(f"Too few or too many rated jobs in a {kind}. Check the files before using them.")
    if (areas["kind"] == "state").sum() != 51:
        raise SystemExit("Expected 50 states and Washington, DC")
    occupations = pd.DataFrame([{"code": c, "title": t, "level": level} | {
        k: exposure.get(c, {}).get(k) for k in ("jobs", "future", "change", "pay", "top")} for c, (t, level) in titles.items()])
    occupations["top"] = occupations["top"].eq(True)
    occupations[["jobs", "future"]] *= 1000  # BLS lists them in thousands
    out.mkdir(exist_ok=True)
    areas.to_parquet(out / "areas.parquet", index=False)
    jobs.to_parquet(out / "jobs.parquet", index=False)
    occupations.to_parquet(out / "occupations.parquet", index=False)
    (out / "about.json").write_text(json.dumps({"period": f"May {periods.pop()}", "years": [int(y) for y in years]}) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
