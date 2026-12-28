# Virginia labor market dashboard

State, metro area and county figures, built with Streamlit on the same design as [`jobs-dashboard/`](../jobs-dashboard).

    pip install -r requirements.txt
    streamlit run streamlit_app.py
    python -m unittest

| Figures | Levels | Source |
|---|---|---|
| Unemployment, unemployment rate, labor force, employment | State, metro, county | BLS Local Area Unemployment Statistics |
| Sales tax collections (the local 1% share) | State, metro, county | Virginia Department of Taxation, from data.virginia.gov |
| Average weekly hours, jobs by industry | Metro | BLS Current Employment Statistics |
| House price index (all transactions, quarterly) | Metro and USA | Federal Housing Finance Agency |

`BLS_API_KEY=... python -m refresh.virginia` downloads everything, checks it and rewrites `data/`. The key is free from
[BLS](https://data.bls.gov/registrationEngine/). On GitHub it is the repository secret `BLS_API_KEY`; never put it in a file.

- **Northern Virginia** is the Arlington-Alexandria-Reston division, the Virginia side of the Washington metro area.
- **Kingsport-Bristol** is left out because it is mostly in Tennessee.
- `data/localities.csv` says which metro area each county and city belongs to (Census Bureau, July 2023 definitions).
- Statewide and metro sales tax are sums of the counties and cities, so the state's own share of the sales tax is not included.
- Bedford City became part of Bedford County in 2013, and its sales tax is counted there throughout.
