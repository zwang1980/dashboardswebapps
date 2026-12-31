# AI and jobs dashboard

Which occupations are most exposed to AI, what they pay, how they are projected to grow, and where those jobs are, for the US, every state
and every metro area. It has the same look as the labor market dashboards.

    pip install -r requirements.txt
    streamlit run streamlit_app.py

## Refresh the data (once a year)

BLS doesn't let scripts download these files, so this can't run on a schedule. Download the four files listed at the top of
`refresh/occupations.py` in a browser, put them in one folder outside the repository, then run from this folder:

    pip install openpyxl
    python -m refresh.occupations FOLDER

It prints how many jobs could be rated in each kind of area, and stops if too few could.

## How it works

- BLS rates each occupation in its employment projections as low, moderate, high or very high AI exposure, compared with other occupations.
- Jobs and pay by area come from the BLS Occupational Employment and Wage Statistics, matched by occupation code. Where that survey reports
  only a group of occupations, the group gets a rating when all of its members have the same one.
- BLS hides some occupations in smaller areas. They are left out, never estimated, and the page says how many jobs are covered.
- Average pay is weighted by jobs. Occupations with no yearly pay figure are left out of it.
- `data/states_map.json` holds state outlines from the us-atlas package, which is built from US Census Bureau files.

Run the tests, which use made-up figures, with `python -m unittest` (needs openpyxl).
