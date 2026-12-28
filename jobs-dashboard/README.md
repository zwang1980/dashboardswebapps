# Labor Market Tracker (Streamlit)

National jobs, unemployment, prices and pay from the Bureau of Labor Statistics, set up so state, metro area and
county pages can reuse the same app.

## Run it on your computer

You need Python 3.11 or newer. From the repository's main folder:

    pip install -r jobs-dashboard/requirements.txt
    streamlit run jobs-dashboard/streamlit_app.py

It opens at http://localhost:8501. The data is included. To download the latest figures first:

    cd jobs-dashboard
    python -m refresh.national

## What is where

| File | What it does |
|---|---|
| `streamlit_app.py` | The page: filters, key figures and sections |
| `dashboard/charts.py` | The chart rules: `count_bars`, `rate_lines`, `top10_bars` |
| `dashboard/data.py` | Loads a level's data; changes, rates and top 10 rankings |
| `dashboard/theme.py`, `../.streamlit/config.toml` | Colors |
| `refresh/national.py` | Downloads and checks the national data |
| `data/national.parquet` | The data the app reads |
| `data/national.json` | The date of the last refresh, written by the refresh |
| `data/national_releases.csv` | BLS release dates by data month, for the "Next refresh" date on the page. Add a year when [BLS](https://www.bls.gov/schedule/) announces it. Job openings run a month behind, so each row has the date of the month before. |
| `tests/` | `python -m unittest` checks the calculations and every filter |
| `../.github/workflows/refresh.yml` | Refreshes the data once a month, when jobs, prices and job openings are all out |

If a download looks wrong, the refresh stops with an error and the last good data stays in place.

## Add a level (state, metro area, county)

1. Copy `refresh/national.py` to, say, `refresh/state.py` and list that level's series.
2. Save the result as `data/state.parquet` with the same columns: `area`, `measure`, `group`, `item`, `adjusted`,
   `month`, `value`. Counts of jobs and people are in thousands. Put one row per area, series and month.
3. Add `python -m refresh.state` to `refresh.yml`.

The app then offers a Level filter and an Area filter. Sections with no data for that level are left out, and the
seasonal adjustment filter is hidden when an area has only one kind of figure.

Everything in a public repository is public. Keep paid data and passwords out of it.
