# Virginia labor market dashboard

State, metro area and county figures, built with Streamlit on the same design as [`jobs-dashboard/`](../jobs-dashboard).

    pip install -r requirements.txt
    streamlit run streamlit_app.py
    python -m unittest

| Figures | Levels | Source |
|---|---|---|
| Unemployment, unemployment rate, labor force, employment | State, metro, county | BLS Local Area Unemployment Statistics |
| Sales tax collections (the local 1% share) | State, metro, county | Virginia Department of Taxation, from data.virginia.gov |
| Average weekly hours | Metro | BLS Current Employment Statistics |
| Jobs by industry | State, six larger metros | BLS Current Employment Statistics, monthly |
| Jobs by industry | Counties, four smaller metros, and the state's detailed industries | BLS Quarterly Census of Employment and Wages, about five months behind |
| Map outlines | Counties and cities | Census Bureau 2023 boundary file, 1:5,000,000 |
| House price index (all transactions, quarterly) | Metro and USA | Federal Housing Finance Agency |

`BLS_API_KEY=... python -m refresh.virginia` downloads everything, checks it and rewrites `data/`. The key is free from
[BLS](https://data.bls.gov/registrationEngine/). On GitHub it is the repository secret `BLS_API_KEY`; never put it in a file.

- **Northern Virginia** is the Arlington-Alexandria-Reston division, the Virginia side of the Washington metro area.
- **Kingsport-Bristol** is left out because it is mostly in Tennessee.
- `data/localities.csv` says which metro area each county and city belongs to (Census Bureau, July 2023 definitions).
- Statewide and metro sales tax are sums of the counties and cities, so the state's own share of the sales tax is not included.
- BLS hides an industry where its figure would reveal one employer. Those stay empty, and a metro area's sum is empty when any of its
  counties is hidden. `industries.parquet` is downloaded only when a new quarter is out.
- Bedford City became part of Bedford County in 2013, and its sales tax is counted there throughout.
